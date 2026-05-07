"""
MapEnvironment: Pembungkus map_grid + game_data dengan operasi numpy vectorized.
"""
import math
import numpy as np

COST_EMPTY = 1
COST_SOLID = 20
TURN_PENALTY = 15
MAX_BRIDGE_LEN = 3
BEAM_RANGE = 10

UKURAN_BANGUNAN = {
    "plasma_bore": 2, "large_plasma_bore": 3, "core_bastion": 4,
    "turbine_condenser": 3, "silicon_furnace": 3, "beam_node": 1,
    "cliff_crusher": 2, "electrolyzer": 3, "oxidation_chamber": 3, "surge_crucible": 3
}

WARNA_BANGUNAN = {
    "plasma_bore": [255, 50, 200], "large_plasma_bore": [255, 100, 255],
    "core_bastion": [255, 215, 0], "turbine_condenser": [0, 200, 255],
    "silicon_furnace": [200, 100, 50], "beam_node": [170, 255, 170],
    "cliff_crusher": [170, 136, 68], "electrolyzer": [68, 221, 255],
    "oxidation_chamber": [255, 136, 0], "surge_crucible": [255, 255, 68]
}

def _default_game_data():
    return {
        "pemain": {"x": 0, "y": 0, "hp": 0},
        "plasma_bore": {"jumlah": 0, "lokasi": []},
        "large_plasma_bore": {"jumlah": 0, "lokasi": []},
        "core_bastion": {"jumlah": 0, "lokasi": []},
        "turbine_condenser": {"jumlah": 0, "lokasi": []},
        "silicon_furnace": {"jumlah": 0, "lokasi": []},
        "beam_node": {"jumlah": 0, "lokasi": []},
        "cliff_crusher": {"jumlah": 0, "lokasi": []},
        "electrolyzer": {"jumlah": 0, "lokasi": []},
        "oxidation_chamber": {"jumlah": 0, "lokasi": []},
        "surge_crucible": {"jumlah": 0, "lokasi": []}
    }


class MapEnvironment:
    """Membungkus state peta dan data bangunan game."""

    def __init__(self):
        self.grid = None          # np.ndarray shape (w, h), dtype int8
        self.game_data = _default_game_data()

    # --- Grid Management ---
    def init_grid(self, w, h):
        self.grid = np.zeros((w, h), dtype=np.int8)

    def set_chunk(self, y, data_str):
        if self.grid is None:
            return
        for x, char in enumerate(data_str):
            if x < self.grid.shape[0]:
                self.grid[x, y] = int(char)

    def is_ready(self):
        return self.grid is not None

    @property
    def width(self):
        return self.grid.shape[0] if self.grid is not None else 0

    @property
    def height(self):
        return self.grid.shape[1] if self.grid is not None else 0

    # --- Smart Snapping (Numpy Vectorized) ---
    def smart_snap(self, cx, cy, max_radius=3):
        """Cari tile kosong terdekat di sekeliling bangunan menggunakan numpy masking."""
        if self.grid is None:
            return None
        w, h = self.grid.shape
        if 0 <= cx < w and 0 <= cy < h and self.grid[cx, cy] == 0:
            return (cx, cy), (0, 0)

        x_lo = max(0, cx - max_radius)
        x_hi = min(w, cx + max_radius + 1)
        y_lo = max(0, cy - max_radius)
        y_hi = min(h, cy + max_radius + 1)

        sub = self.grid[x_lo:x_hi, y_lo:y_hi]
        empty_mask = (sub == 0)
        if not np.any(empty_mask):
            return None

        local = np.argwhere(empty_mask)
        gcoords = local + np.array([x_lo, y_lo])

        # Cari yang bertetangga dengan solid (edge tiles)
        edge_flags = np.zeros(len(gcoords), dtype=bool)
        for i, (gx, gy) in enumerate(gcoords):
            for ddx, ddy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = gx + ddx, gy + ddy
                if 0 <= nx < w and 0 <= ny < h and self.grid[nx, ny] == 1:
                    edge_flags[i] = True
                    break

        dists = (gcoords[:, 0] - cx) ** 2 + (gcoords[:, 1] - cy) ** 2

        if np.any(edge_flags):
            masked = np.where(edge_flags, dists, np.iinfo(np.int64).max)
            idx = int(np.argmin(masked))
        else:
            idx = int(np.argmin(dists))

        gx, gy = int(gcoords[idx, 0]), int(gcoords[idx, 1])
        entry_dir = (0, 0)
        for ddx, ddy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nnx, nny = gx + ddx, gy + ddy
            if 0 <= nnx < w and 0 <= nny < h and self.grid[nnx, nny] == 1:
                entry_dir = (ddx, ddy)
                break
        return (gx, gy), entry_dir

    def get_edge_tiles(self, tx, ty, max_radius=5):
        """Mengembalikan dict {(x,y): (dx,dy)} semua titik tepi di sekitar (tx,ty)."""
        if self.grid is None:
            return {}
        w, h = self.grid.shape
        if 0 <= tx < w and 0 <= ty < h and self.grid[tx, ty] == 0:
            return {(tx, ty): (0, 0)}

        for radius in range(1, max_radius + 1):
            hasil = {}
            x_lo = max(0, tx - radius)
            x_hi = min(w, tx + radius + 1)
            y_lo = max(0, ty - radius)
            y_hi = min(h, ty + radius + 1)

            sub = self.grid[x_lo:x_hi, y_lo:y_hi]
            empty_local = np.argwhere(sub == 0)
            for lx, ly in empty_local:
                gx, gy = lx + x_lo, ly + y_lo
                for ddx, ddy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    nnx, nny = gx + ddx, gy + ddy
                    if 0 <= nnx < w and 0 <= nny < h and self.grid[nnx, nny] == 1:
                        hasil[(gx, gy)] = (ddx, ddy)
                        break
            if hasil:
                return hasil
        return {}

    # --- Cost Map untuk tcod ---
    def build_cost_map(self):
        """Buat cost array untuk tcod: shape (h, w), 0=blocked, >0=cost."""
        if self.grid is None:
            return None
        # tcod: cost[y, x], shape (height, width) → transpose grid
        cost = np.where(self.grid.T == 1, COST_SOLID, COST_EMPTY).astype(np.int32)
        return cost

    # --- Lookup Bangunan ---
    def identify_tile(self, x, y):
        """Identifikasi nama bangunan di tile (x, y)."""
        nama_map = {
            "plasma_bore": "Plasma Bore", "large_plasma_bore": "Lg. Plasma Bore",
            "core_bastion": "Core Bastion", "turbine_condenser": "Turbine Condenser",
            "silicon_furnace": "Si. Furnace", "beam_node": "Beam Node",
            "cliff_crusher": "Cliff Crusher", "electrolyzer": "Electrolyzer",
            "oxidation_chamber": "Oxidation Chamber", "surge_crucible": "Surge Crucible"
        }
        for cat, nama in nama_map.items():
            s = UKURAN_BANGUNAN.get(cat, 3)
            for loc in self.game_data[cat]["lokasi"]:
                if abs(loc[0] - x) <= (s - 1) // 2 and abs(loc[1] - y) <= (s - 1) // 2:
                    return nama
        if self.grid is not None and 0 <= x < self.width and 0 <= y < self.height:
            return "Halangan" if self.grid[x, y] == 1 else "Kosong"
        return "?"

    def get_goal_building_center(self, gx, gy):
        for cat, data in self.game_data.items():
            if cat == 'pemain':
                continue
            if 'lokasi' in data:
                for loc in data['lokasi']:
                    if abs(loc[0] - gx) <= 2 and abs(loc[1] - gy) <= 2:
                        return tuple(loc)
        return (gx, gy)
