"""
Auto-Assign Module: Preprocessing + Hungarian Algorithm
Mengoptimalkan alokasi sumber daya dari Sources ke Sinks berdasarkan jarak.
"""
import numpy as np
from map_env import UKURAN_BANGUNAN, BANGUNAN_INFO, KATEGORI_SOURCES, KATEGORI_SINKS


class AutoAssignPreprocessor:
    """Preprocessing untuk Demand & Supply Mapping + Dimensional Analysis + Node Selection."""

    def __init__(self, game_data):
        self.game_data = game_data

    # === 1. PEMETAAN KEBUTUHAN (Demand & Supply) ===
    def identify_sources(self):
        """
        Identifikasi entitas penghasil (produsen).
        Returns: List of {id, type, name, output, location, size}
        """
        sources = []
        src_id = 0
        for cat in KATEGORI_SOURCES:
            if cat in self.game_data:
                lokasi = self.game_data[cat].get('lokasi', [])
                info = BANGUNAN_INFO.get(cat, {})
                for loc in lokasi:
                    sources.append({
                        'id': f"S{src_id}",
                        'type': cat,
                        'name': info.get('nama', cat),
                        'output': info.get('output', []),
                        'location': tuple(loc),
                        'size': UKURAN_BANGUNAN.get(cat, 3)
                    })
                    src_id += 1
        return sources

    def identify_sinks(self):
        """
        Identifikasi entitas penyerap (konsumen).
        Returns: List of {id, type, name, input, location, size}
        """
        sinks = []
        sink_id = 0
        for cat in KATEGORI_SINKS:
            if cat in self.game_data:
                lokasi = self.game_data[cat].get('lokasi', [])
                info = BANGUNAN_INFO.get(cat, {})
                for loc in lokasi:
                    sinks.append({
                        'id': f"D{sink_id}",
                        'type': cat,
                        'name': info.get('nama', cat),
                        'input': info.get('input', {}),
                        'location': tuple(loc),
                        'size': UKURAN_BANGUNAN.get(cat, 3)
                    })
                    sink_id += 1
        return sinks

    # === 2. PEMETAAN SPASIAL (Lokasi) ===
    def get_all_locations(self):
        """Dapatkan koordinat absolut semua entitas."""
        return {
            'sources': self.identify_sources(),
            'sinks': self.identify_sinks()
        }

    # === 3. ANALISIS DIMENSI (Size/Hitbox) ===
    def get_building_bounds(self, location, size):
        """
        Hitung batas terluar bangunan (bounding box).
        Returns: (x_min, x_max, y_min, y_max)
        """
        cx, cy = location
        half = (size - 1) // 2
        return (cx - half, cx + half, cy - half, cy + half)

    # === 4. OPTIMASI TITIK KONEKSI (Node Selection) ===
    def calculate_connection_nodes(self, location, size):
        """
        Tentukan titik koordinat spesifik di sisi luar bangunan.
        Menghindari collision dengan body bangunan.
        Returns: Dict {direction: (x, y)} - 4 kemungkinan titik koneksi
        """
        cx, cy = location
        half = (size - 1) // 2
        offset = half + 1  # 1 tile di luar bangunan

        return {
            'N': (cx, cy + offset),     # Utara
            'S': (cx, cy - offset),     # Selatan
            'E': (cx + offset, cy),     # Timur
            'W': (cx - offset, cy)      # Barat
        }

    def select_best_node(self, location, size, target_location, grid=None):
        """
        Pilih titik koneksi terbaik menuju target.
        - Prioritaskan node yang menghadap ke arah target
        - Skip node yang berada di wall/building
        - Fallback ke building center jika semua node blocked
        """
        cx, cy = location
        half = (size - 1) // 2

        if target_location is None:
            target_location = (cx, cy)

        tx, ty = target_location

        dx = tx - cx
        dy = ty - cy

        direction_priority = []
        if abs(dx) >= abs(dy):
            if dx > 0:
                direction_priority = ['E', 'W', 'N', 'S']
            else:
                direction_priority = ['W', 'E', 'N', 'S']
        else:
            if dy > 0:
                direction_priority = ['N', 'S', 'E', 'W']
            else:
                direction_priority = ['S', 'N', 'E', 'W']

        nodes = self.calculate_connection_nodes(location, size)

        for direction in direction_priority:
            if direction not in nodes:
                continue
            node = nodes[direction]

            if grid is not None:
                nx, ny = node
                if 0 <= nx < grid.shape[0] and 0 <= ny < grid.shape[1]:
                    if grid[nx, ny] >= 1:
                        continue

            dist = abs(node[0] - tx) + abs(node[1] - ty)
            return node, direction

        for direction, node in nodes.items():
            if grid is not None:
                nx, ny = node
                if 0 <= nx < grid.shape[0] and 0 <= ny < grid.shape[1]:
                    if grid[nx, ny] >= 1:
                        continue
            return node, direction

        fallback = (cx + half + 1, cy)
        if grid is not None:
            fx, fy = fallback
            if 0 <= fx < grid.shape[0] and 0 <= fy < grid.shape[1]:
                if grid[fx, fy] >= 1:
                    for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                        test_pos = (cx + dx, cy + dy)
                        tx, ty = test_pos
                        if 0 <= tx < grid.shape[0] and 0 <= ty < grid.shape[1]:
                            if grid[tx, ty] == 0:
                                return test_pos, 'TEST'
        return fallback, 'FALLBACK'

    def match_material_requirements(self, sources, sinks):
        """
        Cocokkan sources ke sinks berdasarkan material requirements.
        Returns: List of (source_id, sink_id, matched_material, cost)
        """
        matches = []

        for src in sources:
            src_outputs = set(src['output'])
            if not src_outputs:
                continue

            for sink in sinks:
                sink_inputs = set(sink['input'].keys()) if sink['input'] else set()
                common = src_outputs & sink_inputs

                if common:
                    for mat in common:
                        src_loc = src['location']
                        sink_loc = sink['location']
                        cost = abs(src_loc[0] - sink_loc[0]) + abs(src_loc[1] - sink_loc[1])
                        matches.append({
                            'source_id': src['id'],
                            'sink_id': sink['id'],
                            'material': mat,
                            'cost': cost
                        })

        return matches


class HungarianOptimizer:
    """Implementasi Hungarian Algorithm untuk optimal assignment."""

    @staticmethod
    def solve(cost_matrix):
        """
        Solve assignment problem menggunakan Hungarian Algorithm.
        Args:
            cost_matrix: numpy array (n_sources x n_sinks)
        Returns:
            assignments: List of (source_idx, sink_idx, cost)
            total_cost: Total cost from optimal assignment
        """
        n, m = cost_matrix.shape
        if n == 0 or m == 0:
            return [], 0

        # Handle inf values - replace with large but finite number
        cost_clean = np.where(np.isinf(cost_matrix), 1e9, cost_matrix)

        # Handle rectangular matrix - pad to square
        max_dim = max(n, m)
        padded = np.full((max_dim, max_dim), 1e9, dtype=np.float64)
        padded[:n, :m] = cost_clean

        # Hungarian Algorithm implementation
        u = np.zeros(max_dim + 1)
        v = np.zeros(max_dim + 1)
        p = np.zeros(max_dim + 1, dtype=int)
        way = np.zeros(max_dim + 1, dtype=int)

        for i in range(1, max_dim + 1):
            p[0] = i
            j0 = 0
            minv = np.full(max_dim + 1, 1e9)
            used = np.zeros(max_dim + 1, dtype=bool)

            while True:
                used[j0] = True
                i0 = p[j0]
                delta = 1e9
                j1 = 0

                for j in range(1, max_dim + 1):
                    if not used[j]:
                        cur = padded[i0 - 1, j - 1] - u[i0] - v[j]
                        if cur < minv[j]:
                            minv[j] = cur
                            way[j] = j0
                        if minv[j] < delta:
                            delta = minv[j]
                            j1 = j

                for j in range(max_dim + 1):
                    if used[j]:
                        u[p[j]] += delta
                        v[j] -= delta
                    else:
                        minv[j] -= delta

                j0 = j1
                if p[j0] == 0:
                    break

            while True:
                j1 = way[j0]
                p[j0] = p[j1]
                j0 = j1
                if j0 == 0:
                    break

        row = [0] * (max_dim + 1)
        for j in range(1, max_dim + 1):
            row[p[j]] = j

        assignments = []
        total_cost = 0

        for i in range(1, n + 1):
            j = row[i]
            if j != 0 and j <= m:
                cost = cost_matrix[i - 1, j - 1]
                if cost < 1e8:  # Valid assignment
                    assignments.append((i - 1, j - 1, cost))
                    total_cost += cost

        return assignments, total_cost


class AutoAssign:
    """Main class untuk auto-assign Sources ke Sinks."""

    def __init__(self, game_data, grid=None, existing_connections=None):
        """
        Args:
            game_data: dict containing building locations
            grid: numpy array for collision checking
            existing_connections: list of (source_id, sink_id) pairs already connected
        """
        self.game_data = game_data
        self.grid = grid
        self.preprocessor = AutoAssignPreprocessor(game_data)
        self.existing_connections = existing_connections or []

    def is_already_linked(self, source, sink):
        """Check if source and sink are already connected (by location)."""
        src_loc = tuple(source['location'])
        sink_loc = tuple(sink['location'])

        for existing in self.existing_connections:
            if isinstance(existing, (tuple, list)):
                if len(existing) >= 2:
                    existing_src = tuple(existing[0])
                    existing_sink = tuple(existing[1])
                    if existing_src == src_loc and existing_sink == sink_loc:
                        return True

        return False

    def run(self):
        """
        Jalankan Auto-Assign penuh.
        Skip pairs yang sudah terhubung (existing_connections).
        Returns: List of {source, sink, material, cost, path}
        """
        sources = self.preprocessor.identify_sources()
        sinks = self.preprocessor.identify_sinks()

        if not sources or not sinks:
            return []

        if self.existing_connections:
            print(f"[AutoAssign] Filtering {len(self.existing_connections)} existing connections...")

        # Build cost matrix
        n_sources = len(sources)
        n_sinks = len(sinks)

        # Hitung connection nodes untuk setiap source
        source_nodes = []
        for src in sources:
            best_node, direction = self.preprocessor.select_best_node(
                src['location'], src['size'], (0, 0), self.grid
            )
            source_nodes.append({
                'source': src,
                'node': best_node,
                'direction': direction
            })

        # Hitung cost matrix
        cost_matrix = np.full((n_sources, n_sinks), np.inf, dtype=np.float64)

        filtered_count = 0
        for i, sn in enumerate(source_nodes):
            src_node = sn['node']
            src = sn['source']
            for j, sink in enumerate(sinks):
                if self.is_already_linked(src, sink):
                    cost_matrix[i, j] = np.inf
                    filtered_count += 1
                    continue

                sink_node, _ = self.preprocessor.select_best_node(
                    sink['location'], sink['size'], src_node, self.grid
                )
                if sink_node:
                    cost = abs(src_node[0] - sink_node[0]) + abs(src_node[1] - sink_node[1])
                    cost_matrix[i, j] = cost

        if filtered_count > 0:
            print(f"[AutoAssign] Skipped {filtered_count} already-linked pairs")

        # Solve Hungarian
        assignments, total_cost = HungarianOptimizer.solve(cost_matrix)

        # Build results
        results = []
        for src_idx, sink_idx, cost in assignments:
            src = sources[src_idx]
            sink = sinks[sink_idx]

            # Cari material match
            src_outputs = set(src['output'])
            sink_inputs = set(sink['input'].keys()) if sink['input'] else set()
            matched_materials = src_outputs & sink_inputs

            results.append({
                'source': src,
                'sink': sink,
                'materials': list(matched_materials),
                'cost': cost,
                'source_node': source_nodes[src_idx]['node'],
                'sink_node': self.preprocessor.select_best_node(
                    sink['location'], sink['size'],
                    source_nodes[src_idx]['node'], self.grid
                )[0]
            })

        return results


def demo():
    """Demo sederhana."""
    # Sample game_data
    game_data = {
        "plasma_bore": {"lokasi": [[10, 10], [20, 20]]},
        "silicon_furnace": {"lokasi": [[15, 15], [25, 25], [30, 10]]},
        "electrolyzer": {"lokasi": [[40, 40]]},
        "cliff_crusher": {"lokasi": [[50, 50]]},
        "oxidation_chamber": {"lokasi": [[45, 45]]},
    }

    preprocessor = AutoAssignPreprocessor(game_data)

    print("=== SOURCES ===")
    for s in preprocessor.identify_sources():
        print(f"  {s['id']}: {s['name']} at {s['location']} (size={s['size']})")
        print(f"    Output: {s['output']}")

    print("\n=== SINKS ===")
    for s in preprocessor.identify_sinks():
        print(f"  {s['id']}: {s['name']} at {s['location']} (size={s['size']})")
        print(f"    Input: {s['input']}")

    print("\n=== CONNECTION NODES (sample) ===")
    for s in preprocessor.identify_sources()[:1]:
        nodes = preprocessor.calculate_connection_nodes(s['location'], s['size'])
        print(f"  Building at {s['location']} (size={s['size']}):")
        for dir, node in nodes.items():
            print(f"    {dir}: {node}")

    print("\n=== AUTO-ASSIGN ===")
    auto = AutoAssign(game_data)
    results = auto.run()

    for r in results:
        print(f"  {r['source']['id']} -> {r['sink']['id']}: {r['materials']} (cost={r['cost']})")
        print(f"    Path: {r['source_node']} -> {r['sink_node']}")


if __name__ == "__main__":
    demo()