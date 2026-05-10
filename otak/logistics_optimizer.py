"""
LogisticsOptimizer: QThread Anytime Algorithm untuk kalkulasi rute duct.
Phase 1: tcod Dijkstra → solusi kasar instan
Phase 2: Rip-up & Reroute iteratif dengan History Penalty
"""
import copy
import heapq
import numpy as np
from collections import defaultdict

from PyQt5.QtCore import QThread, pyqtSignal

from map_env import COST_EMPTY, COST_SOLID, TURN_PENALTY, MAX_BRIDGE_LEN

COST_NEW_DUCT = 5
COST_EXISTING = 1


class LogisticsOptimizer(QThread):
    """Worker thread: Anytime A* dengan iterative refinement."""

    # --- Signals ---
    initial_solution = pyqtSignal(list, float)       # (instruksi[], skor)
    improved_solution = pyqtSignal(list, int, float)  # (instruksi[], iterasi, skor)
    optimization_done = pyqtSignal(list)              # instruksi[] final
    progress_update = pyqtSignal(str)                 # pesan status

    def __init__(self, map_env, pairs, steiner_topology=None, parent=None):
        super().__init__(parent)
        self.map_env = map_env
        self.pairs = pairs  # list of ((sx,sy), (gx,gy))
        self.steiner_topology = steiner_topology
        self.should_stop = False
        self.max_iterations = 15
        self.stagnation_limit = 4

    def run(self):
        if not self.map_env.is_ready() or not self.pairs:
            self.progress_update.emit("Peta/Pasangan kosong!")
            self.optimization_done.emit([])
            return

        # === STEINER TOPOLOGY (The Architect) ===
        if self.steiner_topology:
            st = self.steiner_topology
            print(f"[Steiner-Worker] Received topology: {len(st.get('steiner_points', []))} Steiner points, {len(st.get('edges', []))} edges")
        else:
            print("[Steiner-Worker] No topology received, using direct routing")

        # === PHASE 1: Baseline dengan tcod Dijkstra ===
        self.progress_update.emit("Phase 1: Menghitung solusi awal (tcod)...")
        baseline = self._compute_baseline_tcod()

        if baseline is None:
            self.progress_update.emit("Phase 1 GAGAL: Tidak ada rute ditemukan.")
            self.optimization_done.emit([])
            return

        self.initial_solution.emit(baseline['instructions'], baseline['score'])
        self.progress_update.emit(
            f"Phase 1 selesai: {len(baseline['instructions'])} duct, skor={baseline['score']:.0f}")

        if self.should_stop:
            self.optimization_done.emit(baseline['instructions'])
            return

        # === PHASE 2: Rip-up & Reroute iteratif ===
        best = baseline
        stagnant = 0

        for iteration in range(1, self.max_iterations + 1):
            if self.should_stop:
                break

            self.progress_update.emit(
                f"Phase 2: Iterasi {iteration}/{self.max_iterations} (skor terbaik={best['score']:.0f})")

            candidate = self._rip_up_and_reroute(best, iteration)

            if candidate is not None and candidate['score'] < best['score']:
                improvement = best['score'] - candidate['score']
                best = candidate
                stagnant = 0
                self.improved_solution.emit(best['instructions'], iteration, best['score'])
                self.progress_update.emit(
                    f"Iterasi {iteration}: Rute lebih baik! Δ={improvement:.0f}, skor={best['score']:.0f}")
            else:
                stagnant += 1

            if stagnant >= self.stagnation_limit:
                self.progress_update.emit(
                    f"Early stopping: Konvergen setelah {iteration} iterasi.")
                break

        self.optimization_done.emit(best['instructions'])

    # ============================================================
    # PHASE 1: TCOD DIJKSTRA BASELINE
    # ============================================================
    def _compute_baseline_tcod(self):
        """Hitung solusi awal menggunakan tcod dijkstra2d + hillclimb2d.
        DIBEKUKAN: tcod dijkstra menghasilkan rute zig-zag (berantakan) karena tidak mendukung turn penalty.
        Kita paksa menggunakan A* manual agar rute selalu lurus dan rapi sejak Phase 1.
        """
        return self._compute_baseline_manual()

        grid = self.map_env.grid
        w, h = grid.shape
        # tcod cost: shape (h, w), cost[y, x]. 0=blocked, >0=cost
        cost = np.where(grid.T == 1, COST_SOLID, COST_EMPTY).astype(np.int32)

        all_instructions = []
        all_paths = []
        total_score = 0.0
        occupied_grid = grid.copy()

        for pair_idx, (start, goal) in enumerate(self.pairs):
            if self.should_stop:
                return None

            goal_center = self.map_env.get_goal_building_center(goal[0], goal[1])

            # Cari edge tiles
            start_edges = self.map_env.get_edge_tiles(start[0], start[1])
            goal_edges = self.map_env.get_edge_tiles(goal_center[0], goal_center[1])

            # Gabungkan path lama ke tujuan yang sama (merging)
            for prev_path in all_paths:
                if prev_path['goal_center'] == goal_center:
                    for px, py in prev_path['coords']:
                        goal_edges[(px, py)] = (0, 0)

            if not start_edges or not goal_edges:
                continue

            # Build cost map segar, tandai rute lama sebagai halangan
            pair_cost = np.where(occupied_grid.T == 1, COST_SOLID, COST_EMPTY).astype(np.int32)

            # tcod dijkstra: set semua goal edges sebagai root
            dist = np.full(pair_cost.shape, 2147483647, dtype=np.int32)
            for (gx, gy) in goal_edges:
                if 0 <= gy < dist.shape[0] and 0 <= gx < dist.shape[1]:
                    dist[gy, gx] = 0

            tcod.path.dijkstra2d(dist, pair_cost, cardinal=1, diagonal=0)

            # Hillclimb dari start terdekat
            best_path = None
            best_cost = float('inf')
            for (sx, sy) in start_edges:
                if 0 <= sy < dist.shape[0] and 0 <= sx < dist.shape[1]:
                    if dist[sy, sx] < best_cost:
                        try:
                            path_yx = tcod.path.hillclimb2d(dist, (sy, sx), cardinal=True, diagonal=False)
                            if len(path_yx) > 0:
                                path_xy = [(int(p[1]), int(p[0])) for p in path_yx]
                                cost_val = float(dist[sy, sx])
                                if cost_val < best_cost:
                                    best_cost = cost_val
                                    best_path = path_xy
                        except Exception:
                            pass

            if best_path is None or len(best_path) == 0:
                # Fallback ke A* manual untuk pasangan ini
                fallback = self._astar_manual(occupied_grid, start_edges, goal_edges)
                if fallback:
                    best_path = fallback
                else:
                    continue

            instructions = self._post_process(grid, best_path)
            total_score += best_cost + len(best_path) * 0.1

            all_instructions.extend(instructions)
            all_paths.append({
                'goal_center': goal_center,
                'coords': set(best_path),
                'cost': best_cost,
                'pair_idx': pair_idx
            })

            # Tandai rute di occupied grid
            for px, py in best_path:
                if 0 <= px < w and 0 <= py < h:
                    occupied_grid[px, py] = 1

        if not all_instructions:
            return None

        return {
            'instructions': all_instructions,
            'score': total_score,
            'paths': all_paths,
            'occupied': occupied_grid
        }

    def _compute_baseline_manual(self):
        """A* manual dengan segment-based routing menggunakan Steiner topology."""
        grid = self.map_env.grid
        w, h = grid.shape
        all_instructions = []
        all_paths = []
        total_score = 0.0
        occupied_grid = grid.copy()

        # Build backbone from Steiner topology
        backbone = set()
        if self.steiner_topology and self.steiner_topology.get('edges'):
            for e in self.steiner_topology['edges']:
                p1, p2 = e
                backbone.add(p1)
                backbone.add(p2)
            print(f"[Segment-AStar] Backbone nodes: {len(backbone)}")

        # History penalty grid untuk Phase 1
        history_cost = np.zeros((w, h), dtype=np.float64)

        for pair_idx, (start, goal) in enumerate(self.pairs):
            if self.should_stop:
                return None

            print(f"[Debug-AStar] Pair {pair_idx+1}: start={start}, goal={goal}")

            # Find path through segments dengan history penalty
            path = self._find_segment_path_with_history(start, goal, backbone, occupied_grid, history_cost)

            if not path:
                print(f"[Debug-AStar] Pair {pair_idx+1}: TIDAK ADA RUTE!")
                continue
            else:
                print(f"[Debug-AStar] Pair {pair_idx+1}: path dari {path[0]} ke {path[-1]}, panjang={len(path)}")

            instructions = self._post_process(grid, path)
            cost = float(len(path))
            total_score += cost

            all_instructions.extend(instructions)
            all_paths.append({
                'goal_center': goal,
                'coords': set(path),
                'cost': cost,
                'pair_idx': pair_idx
            })

            # Update history penalty (semakin banyak route, semakin besar penalti)
            penalti_radius = 2
            for px, py in path:
                for dx in range(-penalti_radius, penalti_radius + 1):
                    for dy in range(-penalti_radius, penalti_radius + 1):
                        nx, ny = px + dx, py + dy
                        if 0 <= nx < w and 0 <= ny < h:
                            dist = abs(dx) + abs(dy)
                            if dist <= penalti_radius:
                                history_cost[nx, ny] += (penalti_radius - dist + 1) * 2

            for px, py in path:
                if 0 <= px < w and 0 <= py < h:
                    occupied_grid[px, py] = 1

        if not all_instructions:
            return None

        print("\n" + "="*60)
        print("📊 VISUALISASI RUTE")
        print("="*60)

        all_coords = []
        for p in all_paths:
            all_coords.extend(p['coords'])

        if all_coords:
            min_x = min(c[0] for c in all_coords)
            max_x = max(c[0] for c in all_coords)
            min_y = min(c[1] for c in all_coords)
            max_y = max(c[1] for c in all_coords)

            pad = 2
            min_x = max(0, min_x - pad)
            max_x = min(w - 1, max_x + pad)
            min_y = max(0, min_y - pad)
            max_y = min(h - 1, max_y + pad)

            print(f"📐 Area: x({min_x}-{max_x}), y({min_y}-{max_y})")
            print(f"🗺️  Legend: S=Start, G=Goal, .=Empty, #=Wall, 1-9=Path")
            print("-"*60)

            for y in range(max_y, min_y - 1, -1):
                row = ""
                for x in range(min_x, max_x + 1):
                    char = "."
                    if grid[x, y] == 1:
                        char = "#"
                    for i, (st, _) in enumerate(self.pairs):
                        if (st[0], st[1]) == (x, y):
                            char = f"S{i+1}"
                            break
                    if self.pairs and (self.pairs[0][1][0], self.pairs[0][1][1]) == (x, y):
                        char = " G "
                    if char == ".":
                        for i, p in enumerate(all_paths):
                            if (x, y) in p['coords']:
                                char = str((i + 1) % 10)
                                break
                    row += f" {char:2s}"
                print(row)

        print("-"*60)
        print(f"✅ Total pairs: {len(self.pairs)}")
        print(f"📍 Total path tiles: {sum(len(p['coords']) for p in all_paths)}")
        print("="*60 + "\n")

        return {
            'instructions': all_instructions,
            'score': total_score,
            'paths': all_paths,
            'occupied': occupied_grid
        }

    # ============================================================
    # PHASE 2: RIP-UP & REROUTE
    # ============================================================
    def _rip_up_and_reroute(self, current, iteration):
        """Cabut rute terburuk, tambah history penalty, cari rute baru."""
        if not current['paths']:
            return None

        # Cari rute dengan skor terburuk
        worst_idx = max(range(len(current['paths'])),
                        key=lambda i: current['paths'][i]['cost'])

        # Deepcopy state
        new_paths = copy.deepcopy(current['paths'])
        ripped = new_paths.pop(worst_idx)

        # Rebuild occupied grid: bersihkan rute yang dicabut
        grid = self.map_env.grid
        w, h = grid.shape
        occupied = grid.copy()
        for p in new_paths:
            for px, py in p['coords']:
                if 0 <= px < w and 0 <= py < h:
                    occupied[px, py] = 1

        # History penalty: tambah biaya di sekitar rute lama
        history_cost = occupied.copy().astype(np.float64)
        penalty_strength = min(3.0, 1.0 + iteration * 0.3)
        for px, py in ripped['coords']:
            for ddx in range(-1, 2):
                for ddy in range(-1, 2):
                    nx, ny = px + ddx, py + ddy
                    if 0 <= nx < w and 0 <= ny < h:
                        history_cost[nx, ny] += penalty_strength

        # Reroute pasangan yang dicabut
        pair = self.pairs[ripped['pair_idx']]
        start, goal = pair
        goal_center = goal
        start_edges = {start: (0, 0)}
        goal_edges = {goal_center: (0, 0)}

        # Build weighted grid (prefer existing buildings/ducts)
        clean_grid = self._create_weighted_grid(grid)

        new_path = self._astar_manual_weighted(clean_grid, start_edges, goal_edges, history_cost)
        if not new_path:
            return None

        instructions_new = self._post_process(grid, new_path)
        new_cost = float(len(new_path))

        # Bangun ulang solusi lengkap
        new_paths.insert(worst_idx, {
            'goal_center': goal_center,
            'coords': set(new_path),
            'cost': new_cost,
            'pair_idx': ripped['pair_idx']
        })

        # Rebuild semua instruksi
        all_instructions = []
        total_score = 0.0
        for p in new_paths:
            pair = self.pairs[p['pair_idx']]
            path_list = sorted(p['coords'])  # Deterministik
            instr = self._post_process(grid, list(p['coords']))
            all_instructions.extend(instr)
            total_score += p['cost']

        return {
            'instructions': all_instructions,
            'score': total_score,
            'paths': new_paths,
            'occupied': occupied
        }

    # ============================================================
    # WEIGHTED COST GRID (Prefer existing infrastructure)
    # ============================================================
    def _create_weighted_grid(self, base_grid):
        """
        Create weighted cost grid:
        - grid==0 (empty): COST_NEW_DUCT (new duct)
        - grid==2 (existing building/duct): COST_EXISTING (prefer existing)
        - grid==1 (wall): blocked
        """
        if base_grid is None:
            return None

        w, h = base_grid.shape
        weighted = np.full((w, h), 999, dtype=np.float64)

        for x in range(w):
            for y in range(h):
                val = base_grid[x, y]
                if val == 1:
                    weighted[x, y] = 999
                elif val == 2:
                    weighted[x, y] = COST_EXISTING
                else:
                    weighted[x, y] = COST_NEW_DUCT

        return weighted

    # ============================================================
    # SEGMENT-BASED ROUTING (The Architect's Plan)
    # ============================================================
    def _find_segment_path_with_history(self, start, goal, backbone, occupied_grid, history_cost):
        """Segment path dengan history penalty dari route sebelumnya."""
        if not backbone:
            return self._find_direct_path_with_history(start, goal, history_cost)

        grid = self.map_env.grid
        clean_grid = self._create_weighted_grid(grid)
        backbone_list = list(backbone)

        def dist(a, b):
            return abs(a[0] - b[0]) + abs(a[1] - b[1])

        start_nn = min(backbone_list, key=lambda n: dist(start, n))
        goal_nn = min(backbone_list, key=lambda n: dist(goal, n))

        print(f"[Segment-AStar] start={start} → nearest backbone={start_nn}, goal={goal} → nearest={goal_nn}")

        full_path = []

        # Segment 1: start → start_nn (dengan history penalty)
        if start != start_nn:
            start_edges = {start: (0, 0)}
            goal_edges = {start_nn: (0, 0)}
            seg1 = self._astar_with_history(clean_grid, start_edges, goal_edges, history_cost)
            if not seg1:
                return self._find_direct_path_with_history(start, goal, history_cost)
            full_path.extend(seg1[:-1])

        # Segment 2: along backbone
        if start_nn != goal_nn:
            backbone_path = self._find_backbone_path(start_nn, goal_nn)
            if backbone_path:
                for i, node in enumerate(backbone_path[:-1]):
                    next_node = backbone_path[i + 1]
                    edges = {node: (0, 0)}
                    seg = self._astar_with_history(clean_grid, edges, {next_node: (0, 0)}, history_cost)
                    if seg:
                        full_path.extend(seg[:-1])
                    else:
                        full_path.append(node)

        # Segment 3: goal_nn → goal
        if goal_nn != goal:
            goal_edges = {goal_nn: (0, 0)}
            goal_pos_edges = {goal: (0, 0)}
            seg3 = self._astar_with_history(clean_grid, goal_edges, goal_pos_edges, history_cost)
            if seg3:
                full_path.extend(seg3)
            else:
                full_path.append(goal)

        return full_path if full_path else None

    def _astar_with_history(self, grid, start_dict, goal_dict, history_cost):
        """A* dengan history penalty dari route sebelumnya."""
        if grid is None or not start_dict or not goal_dict:
            return []

        w, h = grid.shape
        neighbors = [(0, 1), (0, -1), (1, 0), (-1, 0)]

        close_set = set()
        came_from = {}
        gscore = {}
        oheap = []

        for s in start_dict:
            state = (s[0], s[1], 0, 0, 0)
            gscore[state] = 0
            min_h = min(abs(s[0] - g[0]) + abs(s[1] - g[1]) for g in goal_dict)
            heapq.heappush(oheap, (min_h, state))

        while oheap:
            if self.should_stop:
                return []

            _, current_state = heapq.heappop(oheap)
            cx, cy, cdx, cdy, bridge_len = current_state
            current_pos = (cx, cy)

            if current_pos in goal_dict:
                data = []
                state = current_state
                while state in came_from:
                    data.append((state[0], state[1]))
                    state = came_from[state]
                data.append((state[0], state[1]))
                return data[::-1]

            close_set.add(current_state)

            for ndx, ndy in neighbors:
                nx, ny = cx + ndx, cy + ndy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue

                cell_cost = grid[nx, ny]
                if cell_cost >= 999:
                    continue

                is_solid = (cell_cost >= 20)

                if bridge_len > 0 and (ndx, ndy) != (cdx, cdy):
                    continue
                next_bridge = bridge_len + 1 if is_solid else 0
                if next_bridge > MAX_BRIDGE_LEN:
                    continue

                step_cost = cell_cost

                # HISTORY PENALTY dari route sebelumnya
                hist_pen = 0.0
                if history_cost is not None and 0 <= nx < w and 0 <= ny < h:
                    hist_pen = float(history_cost[nx, ny]) * 3.0

                turn_pen = TURN_PENALTY if (cdx, cdy) != (0, 0) and (ndx, ndy) != (cdx, cdy) else 0

                tentative = gscore[current_state] + step_cost + turn_pen + hist_pen
                neighbor_state = (nx, ny, ndx, ndy, next_bridge)

                if neighbor_state in close_set and tentative >= gscore.get(neighbor_state, float('inf')):
                    continue

                if tentative < gscore.get(neighbor_state, float('inf')):
                    came_from[neighbor_state] = current_state
                    gscore[neighbor_state] = tentative
                    min_h = min(abs(nx - g[0]) + abs(ny - g[1]) for g in goal_dict)
                    heapq.heappush(oheap, (tentative + min_h, neighbor_state))

        return []

    def _find_direct_path_with_history(self, start, goal, history_cost):
        """Direct path dengan history penalty."""
        grid = self.map_env.grid
        clean_grid = self._create_weighted_grid(grid)
        start_edges = {start: (0, 0)}
        goal_edges = {goal: (0, 0)}
        return self._astar_with_history(clean_grid, start_edges, goal_edges, history_cost)

    def _find_segment_path(self, start, goal, backbone, occupied_grid):
        """
        Find path using segments instead of direct start→goal.
        1. Start → nearest backbone node
        2. Along backbone edges
        3. Last backbone node → goal
        """
        if not backbone:
            return self._find_direct_path(start, goal)

        grid = self.map_env.grid
        clean_grid = self._create_weighted_grid(grid)

        backbone_list = list(backbone)

        # Find nearest backbone nodes
        def dist(a, b):
            return abs(a[0] - b[0]) + abs(a[1] - b[1])

        start_nn = min(backbone_list, key=lambda n: dist(start, n))
        goal_nn = min(backbone_list, key=lambda n: dist(goal, n))

        print(f"[Segment-AStar] start={start} → nearest backbone={start_nn}, goal={goal} → nearest={goal_nn}")

        full_path = []

        # Segment 1: start → start_nn
        if start != start_nn:
            start_edges = {start: (0, 0)}
            goal_edges = {start_nn: (0, 0)}
            seg1 = self._astar_manual(clean_grid, start_edges, goal_edges)
            if not seg1:
                return self._find_direct_path(start, goal)
            full_path.extend(seg1[:-1])

        # Segment 2: along backbone (MST edges) - BFS through backbone
        if start_nn != goal_nn:
            backbone_path = self._find_backbone_path(start_nn, goal_nn)
            if not backbone_path:
                # Fallback: direct through backbone
                for node in backbone_list:
                    edges = {node: (0, 0)}
                    if node != full_path[-1] if full_path else True:
                        seg = self._astar_manual(clean_grid, edges, {goal_nn: (0, 0)})
                        if seg:
                            full_path.extend(seg[:-1])
            else:
                for i, node in enumerate(backbone_path[:-1]):
                    next_node = backbone_path[i + 1]
                    edges = {node: (0, 0)}
                    seg = self._astar_manual(clean_grid, edges, {next_node: (0, 0)})
                    if seg:
                        full_path.extend(seg[:-1])
                    else:
                        full_path.append(node)

        # Segment 3: goal_nn → goal
        if goal_nn != goal:
            goal_edges = {goal_nn: (0, 0)}
            goal_pos_edges = {goal: (0, 0)}
            seg3 = self._astar_manual(clean_grid, goal_edges, goal_pos_edges)
            if seg3:
                full_path.extend(seg3)
            else:
                full_path.append(goal)

        # Apply smoothing untuk hilangkan zig-zag
        if full_path and len(full_path) > 3:
            grid = self.map_env.grid
            full_path = self._smooth_path(full_path, grid)

        return full_path if full_path else None

    def _find_backbone_path(self, start_node, goal_node):
        """BFS through backbone edges to find path."""
        if not self.steiner_topology:
            return None

        edges = self.steiner_topology.get('edges', [])
        if not edges:
            return None

        adj = defaultdict(list)
        for p1, p2 in edges:
            adj[p1].append(p2)
            adj[p2].append(p1)

        if start_node not in adj:
            return [start_node, goal_node]

        visited = {start_node}
        queue = [[start_node]]

        while queue:
            path = queue.pop(0)
            current = path[-1]

            if current == goal_node:
                return path

            for neighbor in adj[current]:
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(path + [neighbor])

        return [start_node, goal_node]

    def _find_direct_path(self, start, goal):
        """Fallback: direct path without backbone."""
        grid = self.map_env.grid
        clean_grid = self._create_weighted_grid(grid)
        start_edges = {start: (0, 0)}
        goal_edges = {goal: (0, 0)}
        return self._astar_manual(clean_grid, start_edges, goal_edges)

    # ============================================================
    # A* MANUAL (dengan state: direction, bridge length)
    # ============================================================
    def _astar_manual(self, grid, start_dict, goal_dict):
        """A* standar dengan turn penalty dan bridge limit."""
        return self._astar_manual_weighted(grid, start_dict, goal_dict, None)

    def _astar_manual_weighted(self, grid, start_dict, goal_dict, history_cost):
        """A* dengan bobot tambahan dari history penalty map."""
        if grid is None or not start_dict or not goal_dict:
            return []

        w, h = grid.shape
        neighbors = [(0, 1), (0, -1), (1, 0), (-1, 0)]

        close_set = set()
        came_from = {}
        gscore = {}
        oheap = []

        for s in start_dict:
            state = (s[0], s[1], 0, 0, 0)  # x, y, dx, dy, bridge_len
            gscore[state] = 0
            min_h = min(abs(s[0] - g[0]) + abs(s[1] - g[1]) for g in goal_dict)
            heapq.heappush(oheap, (min_h, state))

        while oheap:
            if self.should_stop:
                return []

            _, current_state = heapq.heappop(oheap)
            cx, cy, cdx, cdy, bridge_len = current_state
            current_pos = (cx, cy)

            if current_pos in goal_dict:
                print(f"[Debug-AStar] Goal reached at {current_pos}")
                data = []
                state = current_state
                while state in came_from:
                    data.append((state[0], state[1]))
                    state = came_from[state]
                data.append((state[0], state[1]))
                return data[::-1]

            close_set.add(current_state)

            for ndx, ndy in neighbors:
                nx, ny = cx + ndx, cy + ndy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue

                cell_cost = grid[nx, ny]

                if cell_cost >= 999:
                    continue

                is_solid = (cell_cost >= 20)

                # Bridge constraint: harus lurus dan max 3 tile
                if bridge_len > 0 and (ndx, ndy) != (cdx, cdy):
                    continue
                next_bridge = bridge_len + 1 if is_solid else 0
                if next_bridge > MAX_BRIDGE_LEN:
                    continue

                # Biaya: gunakan weighted cost dari grid
                step_cost = cell_cost
                turn_pen = TURN_PENALTY if (cdx, cdy) != (0, 0) and (ndx, ndy) != (cdx, cdy) else 0

                # Final turn penalty
                final_pen = 0
                req_dir = goal_dict.get((nx, ny))
                if req_dir is not None and req_dir != (0, 0):
                    if (ndx, ndy) != req_dir:
                        final_pen = 30

                # History penalty
                hist_pen = 0.0
                if history_cost is not None:
                    hist_pen = float(history_cost[nx, ny]) * 5.0

                tentative = gscore[current_state] + step_cost + turn_pen + final_pen + hist_pen
                neighbor_state = (nx, ny, ndx, ndy, next_bridge)

                if neighbor_state in close_set and tentative >= gscore.get(neighbor_state, float('inf')):
                    continue

                if tentative < gscore.get(neighbor_state, float('inf')):
                    came_from[neighbor_state] = current_state
                    gscore[neighbor_state] = tentative
                    min_h = min(abs(nx - g[0]) + abs(ny - g[1]) for g in goal_dict)
                    heapq.heappush(oheap, (tentative + min_h, neighbor_state))

        return []

    # ============================================================
    # POST-PROCESSING: Path → Instruksi Build
    # ============================================================
    def _post_process(self, grid, path):
        """Konversi list koordinat ke instruksi build dengan konektivitas-aware."""
        if not path:
            return []

        # Build connectivity graph untuk degree calculation
        path_set = set(path)
        degree = {}
        for node in path:
            neighbors = 0
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                neighbor = (node[0] + dx, node[1] + dy)
                if neighbor in path_set:
                    neighbors += 1
            degree[node] = neighbors

        print(f"[PostProcess] Total nodes: {len(path)}, Degrees: min={min(degree.values())}, max={max(degree.values())}")

        instruksi = []
        w, h = grid.shape

        for i in range(len(path)):
            curr = path[i]
            rot = 0
            if i < len(path) - 1:
                nxt = path[i + 1]
                dx, dy = nxt[0] - curr[0], nxt[1] - curr[1]
                if dx > 0: rot = 0
                elif dy > 0: rot = 1
                elif dx < 0: rot = 2
                elif dy < 0: rot = 3
            elif len(path) > 1:
                prev = path[-2]
                dx, dy = curr[0] - prev[0], curr[1] - prev[1]
                if dx > 0: rot = 0
                elif dy > 0: rot = 1
                elif dx < 0: rot = 2
                elif dy < 0: rot = 3

            cx, cy = curr
            if not (0 <= cx < w and 0 <= cy < h):
                continue

            is_solid = (grid[cx, cy] == 1)
            if is_solid:
                continue

            is_next_solid = False
            if i < len(path) - 1:
                nx, ny = path[i + 1]
                if 0 <= nx < w and 0 <= ny < h:
                    is_next_solid = (grid[nx, ny] == 1)

            is_prev_solid = False
            if i > 0:
                px, py = path[i - 1]
                if 0 <= px < w and 0 <= py < h:
                    is_prev_solid = (grid[px, py] == 1)

            # === DEGREE-BASED BLOCK TYPE ===
            node_degree = degree.get(curr, 2)

            # Degree check untuk building type
            if node_degree >= 3:
                # Intersection/Junction - gunakan Router
                tipe = 'R'
                print(f"[PostProcess] Node {curr} degree={node_degree} -> Router/Junction")
            elif node_degree == 1:
                # Terminal/Entry point ke bangunan
                if is_next_solid or is_prev_solid:
                    tipe = 'B'  # Bridge langsung ke building
                else:
                    tipe = 'T'  # Terminal
            else:
                # Degree 2 - Linear path (regular Duct)
                tipe = 'B' if (is_next_solid or is_prev_solid) else 'D'

            instruksi.append(f"{cx},{cy},{tipe},{rot}")

        return instruksi

    # ============================================================
    # PATH SMOOTHING - Hilangkan zig-zag setelah A*
    # ============================================================
    def _smooth_path(self, path, grid):
        """Ramer-Douglas-Peucker simplification untuk hilangkan zig-zag."""
        if len(path) <= 2:
            return path

        def perpendicular_distance(point, line_start, line_end):
            if line_start == line_end:
                return abs(point[0] - line_start[0]) + abs(point[1] - line_start[1])
            dx = line_end[0] - line_start[0]
            dy = line_end[1] - line_start[1]
            mag = abs(dx) + abs(dy)
            if mag == 0:
                return 0
            u = ((point[0] - line_start[0]) * dx + (point[1] - line_start[1]) * dy) / (mag * mag)
            if u < 0:
                return abs(point[0] - line_start[0]) + abs(point[1] - line_start[1])
            elif u > 1:
                return abs(point[0] - line_end[0]) + abs(point[1] - line_end[1])
            else:
                px = line_start[0] + u * dx
                py = line_start[1] + u * dy
                return abs(point[0] - px) + abs(point[1] - py)

        def rdp_algorithm(points, epsilon):
            if len(points) < 3:
                return points

            max_dist = 0
            max_idx = 0
            for i in range(1, len(points) - 1):
                dist = perpendicular_distance(points[i], points[0], points[-1])
                if dist > max_dist:
                    max_dist = dist
                    max_idx = i

            if max_dist > epsilon:
                left = rdp_algorithm(points[:max_idx + 1], epsilon)
                right = rdp_algorithm(points[max_idx:], epsilon)
                return left[:-1] + right
            else:
                return [points[0], points[-1]]

        # Smooth dengan epsilon=2 (higher = more smoothing)
        smoothed = rdp_algorithm(path, epsilon=2)

        # Validasi: pastikan semua point bisa dilalui
        result = [smoothed[0]]
        for i in range(1, len(smoothed)):
            # Check if straight line is valid (no wall)
            p1 = smoothed[i - 1]
            p2 = smoothed[i]
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            steps = max(abs(dx), abs(dy))
            valid = True
            if steps > 0:
                for s in range(1, steps + 1):
                    x = p1[0] + (dx * s // steps)
                    y = p1[1] + (dy * s // steps)
                    if not (0 <= x < grid.shape[0] and 0 <= y < grid.shape[1]):
                        valid = False
                        break
                    if grid[x, y] == 1:
                        valid = False
                        break
            if valid:
                result.append(p2)
            else:
                result.extend(path[len(result):])

        if len(result) < len(path):
            print(f"[Smoothing] Reduced {len(path)} → {len(result)} tiles")

        return result

    def stop(self):
        self.should_stop = True
        self.wait(5000)
