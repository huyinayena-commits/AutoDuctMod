"""
BeamPlanner v3: Arsitektur 4-Fase untuk jaringan daya Beam Node.

Fase 0 — Penyaringan Intelijen (Target Filtering)
Fase 1 — Anchoring (Penanaman Node Induk di Kondensor Turbin)
Fase 2 — Grid Intersection (Pencarian Titik Persilangan Terpadat)
Fase 3 — Manhattan MST (Penyambungan Tulang Punggung ke Sumber Daya)

Aturan Fisika Beam Node:
  • Range: 10 ubin orthogonal (center-to-center)
  • Koneksi: hanya atas/bawah/kiri/kanan, TIDAK diagonal
  • Beam menembus blok non-power, berhenti di blok power
  • Beam Node hanya bisa ditanam di ubin kosong (grid == 0)
"""
import numpy as np
import networkx as nx

BEAM_RANGE = 10

# === KLASIFIKASI BANGUNAN ===
# Daftar Putih: bangunan yang BUTUH daya (Power Sinks)
POWER_SINKS = [
    'plasma_bore', 'large_plasma_bore', 'silicon_furnace',
    'electrolyzer', 'oxidation_chamber', 'surge_crucible', 'cliff_crusher'
]
# Sumber Daya (Power Sources)
POWER_SOURCES = ['turbine_condenser']
# Daftar Hitam: diabaikan sepenuhnya (tembok, duct, router, core, dll.)
# Semua kategori yang TIDAK ada di POWER_SINKS dan POWER_SOURCES = Ghost Entities


class BeamPlanner:
    """Perencana Beam Node 4-fase: Filter → Anchor → Intersection → MST."""

    def __init__(self, map_env):
        self.map_env = map_env

    def calculate(self, mode='tambah', max_nodes=None):
        """
        Jalankan kalkulasi 4 fase.
        mode: 'tambah', 'redesign', atau 'iterasi' (putaran optimasi).
        max_nodes: batas atas jumlah node (hanya untuk mode iterasi).
        Returns: (new_beams, connections, info_text) atau (None, None, error_text)
        """
        gd = self.map_env.game_data
        grid = self.map_env.grid
        if grid is None:
            return None, None, "⚠️ Peta belum di-scan!"
        w, h = grid.shape

        # ══════════════════════════════════════════════
        # FASE 0: PENYARINGAN INTELIJEN (Target Filtering)
        # ══════════════════════════════════════════════
        sources = [tuple(s) for s in gd.get('turbine_condenser', {}).get('lokasi', [])]
        if not sources:
            return None, None, "⚠️ Tidak ada Turbine Condenser (sumber daya)!"

        consumers = []
        for cat in POWER_SINKS:
            for loc in gd.get(cat, {}).get('lokasi', []):
                consumers.append(tuple(loc))
        if not consumers:
            return None, None, "⚠️ Tidak ada bangunan yang membutuhkan daya!"

        existing_beams = []
        if mode in ('tambah', 'iterasi'):
            existing_beams = [tuple(b) for b in gd.get('beam_node', {}).get('lokasi', [])]

        # Set semua entitas power (digunakan nanti untuk MST)
        all_power_entities = set(sources + consumers + existing_beams)

        # ══════════════════════════════════════════════
        # FASE 1: ANCHORING (Node Induk di Kondensor Turbin)
        # ══════════════════════════════════════════════
        anchor_nodes = []
        for sx, sy in sources:
            best_anchor = self._find_best_anchor(sx, sy, consumers, grid, w, h)
            if best_anchor and best_anchor not in all_power_entities:
                anchor_nodes.append(best_anchor)

        # ══════════════════════════════════════════════
        # FASE 2: GRID INTERSECTION (Pencarian Titik Persilangan Terpadat)
        # ══════════════════════════════════════════════
        import random

        loops = 30 if mode == 'iterasi' else 1
        best_result = None

        for loop_i in range(loops):
            # Bangun heatmap sinar imajiner di numpy
            heatmap = np.zeros((w, h), dtype=np.int32)
            unpowered = set(consumers)  # Pabrik yang belum bertenaga
            phase2_nodes = list(anchor_nodes)  # Mulai dari anchor

            # Tandai pabrik yang sudah dijangkau oleh existing beams
            if existing_beams:
                for bx, by in existing_beams:
                    reached = self._get_reachable(bx, by, unpowered, w, h)
                    unpowered -= reached

            # Tandai pabrik yang sudah dijangkau oleh anchor nodes
            for ax, ay in anchor_nodes:
                reached = self._get_reachable(ax, ay, unpowered, w, h)
                unpowered -= reached

            # Iterasi greedy: tembak sinar, cari hotspot, tanam, ulangi
            max_iters = len(consumers) + 20  # Pengaman infinite loop
            iters = 0
            while unpowered and iters < max_iters:
                iters += 1
                heatmap[:] = 0

                # Setiap pabrik yang belum bertenaga memancarkan sinar (+)
                for cx, cy in unpowered:
                    for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                        for step in range(1, BEAM_RANGE + 1):
                            nx_p = cx + dx * step
                            ny_p = cy + dy * step
                            if 0 <= nx_p < w and 0 <= ny_p < h:
                                heatmap[nx_p, ny_p] += 1

                # Mask: hanya ubin kosong yang valid untuk ditanami
                valid_mask = (grid == 0) & (heatmap > 0)
                # Jangan tanam di atas bangunan atau beam yang sudah ada
                for ex, ey in all_power_entities | set(phase2_nodes):
                    if 0 <= ex < w and 0 <= ey < h:
                        valid_mask[ex, ey] = False

                if not np.any(valid_mask):
                    break  # Tidak ada lagi posisi valid

                # Cari hotspot tertinggi
                masked_heat = np.where(valid_mask, heatmap, 0)
                max_score = np.max(masked_heat)
                if max_score <= 0:
                    break

                # Dalam mode iterasi, sedikit randomisasi untuk variasi
                if mode == 'iterasi':
                    candidates = np.argwhere(masked_heat >= max(1, max_score - 1))
                    idx = random.randint(0, len(candidates) - 1)
                    hotspot = (int(candidates[idx][0]), int(candidates[idx][1]))
                else:
                    # Ambil hotspot tertinggi, tie-break: terdekat ke source
                    candidates = np.argwhere(masked_heat == max_score)
                    best_dist = float('inf')
                    hotspot = (int(candidates[0][0]), int(candidates[0][1]))
                    for c in candidates:
                        cx, cy = int(c[0]), int(c[1])
                        for sx, sy in sources:
                            d = abs(cx - sx) + abs(cy - sy)
                            if d < best_dist:
                                best_dist = d
                                hotspot = (cx, cy)

                # Tanam Beam Node virtual di hotspot
                phase2_nodes.append(hotspot)

                # Tandai pabrik yang dijangkau oleh node baru ini
                reached = self._get_reachable(hotspot[0], hotspot[1], unpowered, w, h)
                unpowered -= reached

            # ══════════════════════════════════════════════
            # FASE 3: MANHATTAN MST (Penyambungan Tulang Punggung)
            # ══════════════════════════════════════════════
            # Node MST = semua anchor + phase2 nodes + existing beams + sources
            mst_nodes = list(set(
                list(sources) + anchor_nodes + phase2_nodes + existing_beams
            ))
            if len(mst_nodes) < 2:
                if loops == 1:
                    return None, None, "⚠️ Tidak cukup node untuk membentuk jaringan!"
                continue

            G = nx.Graph()
            for node in mst_nodes:
                G.add_node(node)

            # Hubungkan setiap pasangan node yang bisa dijangkau secara Manhattan
            for i, a in enumerate(mst_nodes):
                for j in range(i + 1, len(mst_nodes)):
                    b = mst_nodes[j]
                    man_dist = abs(a[0] - b[0]) + abs(a[1] - b[1])
                    # Semua pasangan dihubungkan (MST akan memangkas)
                    G.add_edge(a, b, weight=man_dist)

            if not nx.is_connected(G):
                if loops == 1:
                    return None, None, "⚠️ Jaringan tidak terhubung!"
                continue

            mst = nx.minimum_spanning_tree(G, weight='weight')

            # Post-Processing: Siku (Corner) + Estafet (Relay) per edge MST
            new_beams = []
            connections = []

            for u, v in mst.edges():
                segment_beams, segment_conns = self._route_mst_edge(
                    u, v, grid, w, h, all_power_entities
                )
                new_beams.extend(segment_beams)
                connections.extend(segment_conns)

            # Gabungkan phase2_nodes yang bukan entitas asli
            for node in phase2_nodes:
                if node not in all_power_entities:
                    new_beams.append(node)

            new_beams = list(set(new_beams))
            # Buang yang sudah ada sebagai bangunan/beam existing
            new_beams = [b for b in new_beams if b not in all_power_entities]

            # Hitung skor: total Beam Node baru
            score = len(new_beams)

            # Mode iterasi: hanya terima jika lebih sedikit
            if mode == 'iterasi':
                if max_nodes is not None and score < max_nodes:
                    best_result = (new_beams, connections, score)
                    break
                elif best_result is None or score < best_result[2]:
                    best_result = (new_beams, connections, score)
            else:
                best_result = (new_beams, connections, score)
                break

        # === HASIL AKHIR ===
        if best_result is None:
            return None, None, "⚠️ Tidak dapat menemukan solusi!"

        new_beams, connections, score = best_result

        if mode == 'iterasi' and max_nodes is not None and score >= max_nodes:
            return None, None, (
                f"🔒 Mentok! Tidak bisa lebih hemat dari {max_nodes} node.\n"
                f"Hasil terbaik tetap {score} node."
            )

        gagal = len(set(consumers) - self._all_reachable(
            new_beams + anchor_nodes + existing_beams, consumers, w, h
        ))
        gagal_str = f" | ⚠️ {gagal} belum terjangkau" if gagal > 0 else ""

        mode_names = {'tambah': 'Tambah', 'redesign': 'Redesign', 'iterasi': 'Putaran'}
        info = (
            f"✅ Mode: {mode_names.get(mode, mode)}\n"
            f"🟡 {len(new_beams)} Beam Node baru\n"
            f"🔗 {len(connections)} koneksi{gagal_str}"
        )
        return new_beams, connections, info

    # ═══════════════════════════════════════
    # FUNGSI PENDUKUNG
    # ═══════════════════════════════════════

    def _find_best_anchor(self, sx, sy, consumers, grid, w, h):
        """
        Fase 1: Cari posisi Beam Node Induk terbaik di garis ortogonal
        dari Turbine Condenser (sx, sy) yang bisa menjangkau paling banyak konsumen.
        """
        best_pos = None
        best_reach = -1

        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            for step in range(1, BEAM_RANGE + 1):
                ax = sx + dx * step
                ay = sy + dy * step
                if not (0 <= ax < w and 0 <= ay < h):
                    break
                if grid[ax, ay] != 0:
                    continue  # Tidak bisa tanam di sini, tapi beam tembus → lanjut scan

                # Hitung berapa consumer yang dijangkau dari titik ini
                reach = len(self._get_reachable(ax, ay, set(consumers), w, h))
                if reach > best_reach:
                    best_reach = reach
                    best_pos = (ax, ay)

        # Fallback: jika tidak ada yang menjangkau konsumen, ambil yang terdekat valid
        if best_pos is None:
            for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                for step in range(1, BEAM_RANGE + 1):
                    ax = sx + dx * step
                    ay = sy + dy * step
                    if 0 <= ax < w and 0 <= ay < h and grid[ax, ay] == 0:
                        return (ax, ay)
        return best_pos

    def _get_reachable(self, bx, by, targets, w, h):
        """
        Kembalikan set target yang bisa dijangkau oleh Beam Node di (bx, by)
        secara orthogonal dalam jarak BEAM_RANGE (center-to-center).
        """
        reached = set()
        for tx, ty in targets:
            # Harus segaris secara orthogonal
            if tx == bx:
                if abs(ty - by) <= BEAM_RANGE:
                    reached.add((tx, ty))
            elif ty == by:
                if abs(tx - bx) <= BEAM_RANGE:
                    reached.add((tx, ty))
        return reached

    def _all_reachable(self, beam_positions, consumers, w, h):
        """Kembalikan set semua consumer yang terjangkau oleh kumpulan beam."""
        reached = set()
        consumer_set = set(consumers)
        for bx, by in beam_positions:
            reached |= self._get_reachable(bx, by, consumer_set, w, h)
        return reached

    def _route_mst_edge(self, u, v, grid, w, h, existing_entities):
        """
        Post-processing satu edge MST dari u ke v.
        Menghasilkan:
          - Corner relay jika u dan v tidak segaris (siku 90°)
          - Estafet relay setiap 10 blok pada garis lurus
        Returns: (relay_beams, connections)
        """
        ux, uy = u
        vx, vy = v
        beams = []
        conns = []

        if ux == vx or uy == vy:
            # Sudah segaris → langsung estafet
            relay, seg_conns = self._place_relay_chain(u, v, grid, w, h)
            beams.extend(relay)
            conns.extend(seg_conns)
        else:
            # Tidak segaris → butuh Corner Relay (titik siku)
            # Pilih siku yang berada di ubin kosong
            corner1 = (vx, uy)  # Opsi 1: horizontal dulu
            corner2 = (ux, vy)  # Opsi 2: vertikal dulu

            # Pilih corner yang valid (grid kosong) dan lebih pendek totalnya
            c1_ok = (0 <= corner1[0] < w and 0 <= corner1[1] < h and
                     grid[corner1[0], corner1[1]] == 0)
            c2_ok = (0 <= corner2[0] < w and 0 <= corner2[1] < h and
                     grid[corner2[0], corner2[1]] == 0)

            if c1_ok and c2_ok:
                # Pilih yang menghasilkan total jarak terpendek
                d1 = abs(ux - corner1[0]) + abs(uy - corner1[1]) + \
                     abs(corner1[0] - vx) + abs(corner1[1] - vy)
                d2 = abs(ux - corner2[0]) + abs(uy - corner2[1]) + \
                     abs(corner2[0] - vx) + abs(corner2[1] - vy)
                corner = corner1 if d1 <= d2 else corner2
            elif c1_ok:
                corner = corner1
            elif c2_ok:
                corner = corner2
            else:
                # Kedua opsi terblokir, koneksi langsung (best effort)
                conns.append((u, v))
                return beams, conns

            # Corner node itu sendiri adalah relay
            if corner not in existing_entities:
                beams.append(corner)

            # Estafet: u → corner
            relay1, conns1 = self._place_relay_chain(u, corner, grid, w, h)
            beams.extend(relay1)
            conns.extend(conns1)

            # Estafet: corner → v
            relay2, conns2 = self._place_relay_chain(corner, v, grid, w, h)
            beams.extend(relay2)
            conns.extend(conns2)

        return beams, conns

    def _place_relay_chain(self, start, end, grid, w, h):
        """
        Letakkan relay Beam Node setiap maksimal BEAM_RANGE blok
        pada garis lurus orthogonal dari start ke end (center-to-center).
        Returns: (relay_positions, connections)
        """
        sx, sy = start
        ex, ey = end

        dist = abs(ex - sx) + abs(ey - sy)
        if dist <= BEAM_RANGE:
            # Cukup dekat, tidak perlu relay
            return [], [(start, end)]

        # Tentukan arah
        if sx == ex:
            # Vertikal
            direction = 1 if ey > sy else -1
            total_steps = abs(ey - sy)
        elif sy == ey:
            # Horizontal
            direction = 1 if ex > sx else -1
            total_steps = abs(ex - sx)
        else:
            # Bukan garis lurus (seharusnya tidak terjadi setelah corner)
            return [], [(start, end)]

        relays = []
        conns = []
        curr = start

        while True:
            # Jarak dari curr ke end
            remaining = abs(end[0] - curr[0]) + abs(end[1] - curr[1])
            if remaining <= BEAM_RANGE:
                conns.append((curr, end))
                break

            # Cari posisi relay terjauh yang valid (maks 10 blok)
            placed = False
            for step in range(BEAM_RANGE, 0, -1):
                if sx == ex:
                    # Vertikal
                    rx, ry = sx, curr[1] + direction * step
                else:
                    # Horizontal
                    rx, ry = curr[0] + direction * step, sy

                if not (0 <= rx < w and 0 <= ry < h):
                    continue
                if grid[rx, ry] != 0:
                    continue  # Tidak bisa tanam relay di sini

                relay_pos = (rx, ry)
                relays.append(relay_pos)
                conns.append((curr, relay_pos))
                curr = relay_pos
                placed = True
                break

            if not placed:
                # Tidak bisa menemukan posisi relay → sambung langsung (best effort)
                conns.append((curr, end))
                break

        return relays, conns
