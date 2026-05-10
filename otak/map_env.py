"""
MapEnvironment: Pembungkus map_grid + game_data dengan operasi numpy vectorized.
"""
import math
import numpy as np

COST_EMPTY = 1
COST_SOLID = 20
TURN_PENALTY = 40  # Tinggi = lebih suka jalur lurus, kurang belok
MAX_BRIDGE_LEN = 5  # Perpanjang max bridge untuk area terbuka
BEAM_RANGE = 10

# === KAMUS DATA BANGUNAN MINDUSTRY ===

# Detail info setiap bangunan: Input, Output, Production Time
BANGUNAN_INFO = {
    # ============= SOURCES (Drills) =============
    "plasma_bore": {
        "nama": "Plasma Bore",
        "size": 2,
        "kategori": "source",
        "drillables": "Wall Ores (Beryllium, Graphite)",
        "drill_speed": "0.75 items/sec",
        "input": [],
        "output": ["Beryllium", "Graphite"],
        "production_time": "N/A (drill)"
    },
    "large_plasma_bore": {
        "nama": "Advanced Plasma Bore",
        "size": 3,
        "kategori": "source",
        "drillables": "Wall Ores (Tungsten, Thorium)",
        "drill_speed": "1.8 items/sec",
        "input": [],
        "output": ["Tungsten", "Thorium"],
        "production_time": "N/A (drill)"
    },
    "advanced_plasma_bore": {
        "nama": "Advanced Plasma Bore",
        "size": 3,
        "kategori": "source",
        "drillables": "Wall Ores (Tungsten, Thorium)",
        "drill_speed": "1.8 items/sec",
        "input": [],
        "output": ["Tungsten", "Thorium"],
        "production_time": "N/A (drill)"
    },
    "cliff_crusher": {
        "nama": "Cliff Crusher",
        "size": 2,
        "kategori": "source",
        "drillables": "Sand (from walls)",
        "drill_speed": "1.09 items/sec",
        "input": [],
        "output": ["Sand"],
        "production_time": "0.81 sec"
    },
    "large_cliff_crusher": {
        "nama": "Large Cliff Crusher",
        "size": 3,
        "kategori": "source",
        "drillables": "Sand (from walls)",
        "drill_speed": "3.75 items/sec",
        "input": [],
        "output": ["Sand"],
        "production_time": "N/A (drill)"
    },
    "advanced_cliff_crusher": {
        "nama": "Advanced Cliff Crusher",
        "size": 3,
        "kategori": "source",
        "drillables": "Sand (from walls)",
        "drill_speed": "3.75 items/sec",
        "input": [],
        "output": ["Sand"],
        "production_time": "N/A (drill)"
    },
    "vent_condenser": {
        "nama": "Vent Condenser",
        "size": 3,
        "kategori": "source",
        "drillables": "Vent Gases (Water)",
        "drill_speed": "~30 liquid units/sec",
        "input": [],
        "output": ["Water"],
        "production_time": "N/A (drill)"
    },
    "impact_drill": {
        "nama": "Impact Drill",
        "size": 4,
        "kategori": "source",
        "drillables": "Ground Ores (Except Thorium)",
        "drill_speed": "2.66 items/sec",
        "input": [],
        "output": ["Ores"],
        "production_time": "N/A (drill)"
    },
    "eruption_drill": {
        "nama": "Eruption Drill",
        "size": 5,
        "kategori": "source",
        "drillables": "Ground Ores (All, including Thorium)",
        "drill_speed": "~5.32 items/sec",
        "input": [],
        "output": ["Ores"],
        "production_time": "N/A (drill)"
    },

    # ============= SINKS (Crafters) =============
    "silicon_furnace": {
        "nama": "Silicon Arc Furnace",
        "size": 3,
        "kategori": "crafter",
        "input": {"Sand": 4.8, "Graphite": 1.2},
        "output": {"Silicon": 4.8},
        "production_time": "0.83 sec"
    },
    "electrolyzer": {
        "nama": "Electrolyzer",
        "size": 3,
        "kategori": "crafter",
        "input": {"Water": 10},
        "output": {"Ozone": 4, "Hydrogen": 6},
        "production_time": "0.16 sec"
    },
    "oxidation_chamber": {
        "nama": "Oxidation Chamber",
        "size": 3,
        "kategori": "crafter",
        "input": {"Beryllium": 0.5, "Ozone": 2},
        "output": {"Oxide": 0.5, "heat": 5},
        "production_time": "2 sec"
    },
    "carbide_crucible": {
        "nama": "Carbide Crucible",
        "size": 3,
        "kategori": "crafter",
        "input": {"Tungsten": 0.88, "Graphite": 1.33, "heat": 10},
        "output": {"Carbide": 0.44},
        "production_time": "2.25 sec"
    },
    "surge_crucible": {
        "nama": "Surge Crucible",
        "size": 3,
        "kategori": "crafter",
        "input": {"Silicon": 4, "Slag": 160, "heat": 40},
        "output": {"Surge Alloy": 1.33},
        "production_time": "0.75 sec"
    },
    "cyanogen_synthesizer": {
        "nama": "Cyanogen Synthesizer",
        "size": 3,
        "kategori": "crafter",
        "input": {"Graphite": 3, "Arkycite": 160, "heat": 20},
        "output": {"Cyanogen": 12},
        "production_time": "1.33 sec"
    },
    "phase_synthesizer": {
        "nama": "Phase Synthesizer",
        "size": 3,
        "kategori": "crafter",
        "input": {"Sand": 3, "Thorium": 1, "Ozone": 2, "heat": 8},
        "output": {"Phase Fabric": 0.5},
        "production_time": "2 sec"
    },
    "slag_centrifuge": {
        "nama": "Slag Centrifuge",
        "size": 3,
        "kategori": "crafter",
        "input": {"Sand": 0.5, "Slag": 40},
        "output": {"Gallium": 1},
        "production_time": "2 sec"
    },
    "chemical_combustion_chamber": {
        "nama": "Chemical Combustion Chamber",
        "size": 3,
        "kategori": "crafter",
        "input": {"Ozone": 2, "Arkycite": 40},
        "output": {},
        "production_time": "2.36 sec"
    },
    "pyrolysis_generator": {
        "nama": "Pyrolysis Generator",
        "size": 3,
        "kategori": "crafter",
        "input": {"Slag": 20, "Arkycite": 40},
        "output": {"Water": 20},
        "production_time": "5.6 sec"
    },
    "heat_reactor": {
        "nama": "Heat Reactor",
        "size": 3,
        "kategori": "crafter",
        "input": {"Thorium": 0.3, "Nitrogen": 1},
        "output": {"Fissile Matter": 1, "heat": 10},
        "production_time": "10 sec"
    },

    # ============= TURRETS =============
    "breach": {"nama": "Breach", "size": 3, "kategori": "turret", "input": {}, "output": {}, "production_time": "9 sec"},
    "diffuse": {"nama": "Diffuse", "size": 3, "kategori": "turret", "input": {}, "output": {}, "production_time": "10.25 sec"},
    "sublimate": {"nama": "Sublimate", "size": 3, "kategori": "turret", "input": {}, "output": {}, "production_time": "15.21 sec"},
    "titan": {"nama": "Titan", "size": 4, "kategori": "turret", "input": {"Hydrogen": 5}, "output": {}, "production_time": "17.58 sec"},
    "disperse": {"nama": "Disperse", "size": 4, "kategori": "turret", "input": {}, "output": {}, "production_time": "13.58 sec"},
    "afflict": {"nama": "Afflict", "size": 4, "kategori": "turret", "input": {"heat": 20}, "output": {}, "production_time": "15.2 sec"},
    "lustre": {"nama": "Lustre", "size": 4, "kategori": "turret", "input": {"Nitrogen": 6}, "output": {}, "production_time": "9.76 sec"},
    "scathe": {"nama": "Scathe", "size": 4, "kategori": "turret", "input": {}, "output": {}, "production_time": "31.83 sec"},
    "smite": {"nama": "Smite", "size": 5, "kategori": "turret", "input": {}, "output": {}, "production_time": "40.83 sec"},
    "malign": {"nama": "Malign", "size": 5, "kategori": "turret", "input": {"heat": 72}, "output": {}, "production_time": "79.83 sec"},

    # ============= UNIT FABRICATORS =============
    "tank_fabricator": {"nama": "Tank Fabricator", "size": 3, "kategori": "fabricator", "input": {"Beryllium": 1.14, "Silicon": 1.42}, "output": {"Stell"}, "production_time": "35 sec"},
    "ship_fabricator": {"nama": "Ship Fabricator", "size": 3, "kategori": "fabricator", "input": {"Graphite": 1.25, "Silicon": 1.75}, "output": {"Elude"}, "production_time": "40 sec"},
    "mech_fabricator": {"nama": "Mech Fabricator", "size": 3, "kategori": "fabricator", "input": {"Beryllium": 1.25, "Silicon": 1.75}, "output": {"Merui"}, "production_time": "40 sec"},
    "tank_refabricator": {"nama": "Tank Refabricator", "size": 3, "kategori": "fabricator", "input": {"Stell": 1, "Silicon": 1.33, "Tungsten": 1, "Hydrogen": 3}, "output": {"Locus"}, "production_time": "30 sec"},
    "ship_refabricator": {"nama": "Ship Refabricator", "size": 3, "kategori": "fabricator", "input": {"Elude": 1, "Silicon": 1.2, "Tungsten": 0.8, "Hydrogen": 3}, "output": {"Avert"}, "production_time": "50 sec"},
    "mech_refabricator": {"nama": "Mech Refabricator", "size": 3, "kategori": "fabricator", "input": {"Merui": 1, "Silicon": 1.11, "Tungsten": 0.88, "Hydrogen": 3}, "output": {"Cleroi"}, "production_time": "45 sec"},
    "prime_refabricator": {"nama": "Prime Refabricator", "size": 5, "kategori": "fabricator", "input": {"Silicon": 1.33, "Thorium": 1.66, "Nitrogen": 10}, "output": {"Prime Units"}, "production_time": "60 sec"},

    # ============= STORAGE & CORES =============
    "reinforced_container": {"nama": "Reinforced Container", "size": 2, "kategori": "storage", "input": {}, "output": {}, "production_time": "1.41 sec"},
    "reinforced_vault": {"nama": "Reinforced Vault", "size": 3, "kategori": "storage", "input": {}, "output": {}, "production_time": "6.40 sec"},
    "core_bastion": {"nama": "Core: Bastion", "size": 4, "kategori": "core", "input": {}, "output": {}, "production_time": "N/A"},
    "core_citadel": {"nama": "Core: Citadel", "size": 5, "kategori": "core", "input": {}, "output": {}, "production_time": "N/A"},
    "core_acropolis": {"nama": "Core: Acropolis", "size": 6, "kategori": "core", "input": {}, "output": {}, "production_time": "N/A"},

    # ============= OTHER =============
    "turbine_condenser": {"nama": "Turbine Condenser", "size": 3, "kategori": "power", "input": {}, "output": {}, "production_time": "N/A"},
    "beam_node": {"nama": "Beam Node", "size": 1, "kategori": "power", "input": {}, "output": {}, "production_time": "N/A"},
    "reinforced_payload_conveyor": {"nama": "Reinforced Payload Conveyor", "size": 3, "kategori": "other", "input": {}, "output": {}, "production_time": "0.25 sec"},
    "unit_cargo_loader": {"nama": "Unit Cargo Loader", "size": 3, "kategori": "other", "input": {"Nitrogen": 10}, "output": {}, "production_time": "2.46 sec"},
    "interplanetary_accelerator": {"nama": "Interplanetary Accelerator", "size": 7, "kategori": "other", "input": {"Copper": 8000, "Lead": 8000, "Thorium": 4000, "Silicon": 5000}, "output": {}, "production_time": "473.33 sec"},
    "item_void": {"nama": "Item Void", "size": 1, "kategori": "other", "input": {}, "output": {}, "production_time": "N/A"},
    "constructor": {"nama": "Constructor", "size": 3, "kategori": "other", "input": {}, "output": {}, "production_time": "6.33 sec"},
    "large_constructor": {"nama": "Large Constructor", "size": 5, "kategori": "other", "input": {}, "output": {}, "production_time": "10.86 sec"},
}

# Ukuran (Size) setiap bangunan
UKURAN_BANGUNAN = {
    # SOURCES (Pemasok/Drill)
    "plasma_bore": 2,           # 2x2
    "large_plasma_bore": 3,     # 3x3
    "cliff_crusher": 2,         # 2x2
    "large_cliff_crusher": 3,  # 3x3
    "vent_condenser": 3,        # 3x3
    "impact_drill": 4,         # 4x4
    "eruption_drill": 5,        # 5x5

    # SINKS (Pabriks/Crafters)
    "silicon_furnace": 3,
    "electrolyzer": 3,
    "oxidation_chamber": 3,
    "carbide_crucible": 3,
    "surge_crucible": 3,
    "cyanogen_synthesizer": 3,
    "phase_synthesizer": 3,
    "slag_centrifuge": 3,
    "chemical_combustion_chamber": 3,
    "pyrolysis_generator": 3,
    "heat_reactor": 3,

    # TURRETS (Butuh ammo)
    "breach": 3,
    "diffuse": 3,
    "sublimate": 3,
    "titan": 4,
    "disperse": 4,
    "afflict": 4,
    "lustre": 4,
    "scathe": 4,
    "smite": 5,
    "malign": 5,

    # UNIT FABRICATORS
    "tank_fabricator": 3,
    "ship_fabricator": 3,
    "mech_fabricator": 3,
    "tank_refabricator": 3,
    "ship_refabricator": 3,
    "mech_refabricator": 3,
    "prime_refabricator": 5,
    "tank_assembler": 5,
    "ship_assembler": 5,
    "mech_assembler": 5,
    "basic_assembler_module": 5,

    # STORAGE
    "reinforced_container": 2,
    "reinforced_vault": 3,

    # CORES
    "core_bastion": 4,
    "core_citadel": 5,
    "core_acropolis": 6,

    # OTHER
    "turbine_condenser": 3,
    "beam_node": 1,
    "reinforced_payload_conveyor": 3,
    "unit_cargo_loader": 3,
    "interplanetary_accelerator": 7,
    "item_void": 1,
    "constructor": 3,
    "large_constructor": 5,

    # Alias names
    "large_plasma_bore": 3,     # Advanced Plasma Bore
    "advanced_plasma_bore": 3,
    "advanced_cliff_crusher": 3,
}

# Warna RGB untuk visualisasi di GUI
WARNA_BANGUNAN = {
    # SOURCES - Ungu/Merah muda
    "plasma_bore": [255, 50, 200],
    "large_plasma_bore": [255, 100, 255],
    "advanced_plasma_bore": [255, 100, 255],
    "cliff_crusher": [170, 136, 68],
    "large_cliff_crusher": [140, 100, 50],
    "advanced_cliff_crusher": [140, 100, 50],
    "vent_condenser": [100, 200, 255],
    "impact_drill": [200, 50, 50],
    "eruption_drill": [180, 40, 40],

    # SINKS - Crafters - Orange/Coklat
    "silicon_furnace": [200, 100, 50],
    "electrolyzer": [68, 221, 255],
    "oxidation_chamber": [255, 136, 0],
    "carbide_crucible": [150, 150, 150],
    "surge_crucible": [255, 255, 68],
    "cyanogen_synthesizer": [200, 50, 200],
    "phase_synthesizer": [150, 50, 200],
    "slag_centrifuge": [100, 100, 100],
    "chemical_combustion_chamber": [255, 100, 0],
    "pyrolysis_generator": [200, 150, 0],
    "heat_reactor": [255, 50, 0],

    # TURRETS - Merah tua
    "breach": [200, 0, 0],
    "diffuse": [180, 0, 0],
    "sublimate": [160, 0, 0],
    "titan": [140, 0, 0],
    "disperse": [120, 0, 0],
    "afflict": [200, 50, 50],
    "lustre": [180, 50, 50],
    "scathe": [160, 50, 50],
    "smite": [140, 50, 50],
    "malign": [255, 100, 100],

    # UNIT FABRICATORS - Biru muda
    "tank_fabricator": [100, 150, 255],
    "ship_fabricator": [80, 130, 255],
    "mech_fabricator": [60, 110, 255],
    "tank_refabricator": [100, 180, 255],
    "ship_refabricator": [80, 160, 255],
    "mech_refabricator": [60, 140, 255],
    "prime_refabricator": [120, 200, 255],
    "tank_assembler": [100, 150, 255],
    "ship_assembler": [80, 130, 255],
    "mech_assembler": [60, 110, 255],
    "basic_assembler_module": [150, 150, 200],

    # STORAGE - Kuning
    "reinforced_container": [255, 215, 0],
    "reinforced_vault": [255, 200, 0],

    # CORES - Emas
    "core_bastion": [255, 215, 0],
    "core_citadel": [255, 180, 0],
    "core_acropolis": [255, 150, 0],

    # OTHER
    "turbine_condenser": [0, 200, 255],
    "beam_node": [170, 255, 170],
    "reinforced_payload_conveyor": [150, 150, 50],
    "unit_cargo_loader": [100, 100, 200],
    "interplanetary_accelerator": [255, 255, 255],
    "item_void": [50, 0, 50],
    "constructor": [100, 100, 100],
    "large_constructor": [80, 80, 80],
}

# Kategori untuk AI Planner
KATEGORI_SOURCES = [
    "plasma_bore", "large_plasma_bore", "advanced_plasma_bore",
    "cliff_crusher", "large_cliff_crusher", "advanced_cliff_crusher",
    "vent_condenser", "impact_drill", "eruption_drill"
]

KATEGORI_SINKS = [
    # Crafters
    "silicon_furnace", "electrolyzer", "oxidation_chamber",
    "carbide_crucible", "surge_crucible", "cyanogen_synthesizer",
    "phase_synthesizer", "slag_centrifuge", "chemical_combustion_chamber",
    "pyrolysis_generator", "heat_reactor",
    # Turrets
    "breach", "diffuse", "sublimate", "titan", "disperse",
    "afflict", "lustre", "scathe", "smite", "malign",
    # Unit Fabricators
    "tank_fabricator", "ship_fabricator", "mech_fabricator",
    "tank_refabricator", "ship_refabricator", "mech_refabricator",
    "prime_refabricator", "tank_assembler", "ship_assembler",
    "mech_assembler", "basic_assembler_module",
    # Storage
    "reinforced_container", "reinforced_vault",
    # Cores
    "core_bastion", "core_citadel", "core_acropolis",
    # Other
    "reinforced_payload_conveyor", "unit_cargo_loader"
]

def _default_game_data():
    return {
        "pemain": {"x": 0, "y": 0, "hp": 0},

        # SOURCES
        "plasma_bore": {"jumlah": 0, "lokasi": []},
        "large_plasma_bore": {"jumlah": 0, "lokasi": []},
        "advanced_plasma_bore": {"jumlah": 0, "lokasi": []},
        "cliff_crusher": {"jumlah": 0, "lokasi": []},
        "large_cliff_crusher": {"jumlah": 0, "lokasi": []},
        "advanced_cliff_crusher": {"jumlah": 0, "lokasi": []},
        "vent_condenser": {"jumlah": 0, "lokasi": []},
        "impact_drill": {"jumlah": 0, "lokasi": []},
        "eruption_drill": {"jumlah": 0, "lokasi": []},

        # SINKS - Crafters
        "silicon_furnace": {"jumlah": 0, "lokasi": []},
        "electrolyzer": {"jumlah": 0, "lokasi": []},
        "oxidation_chamber": {"jumlah": 0, "lokasi": []},
        "carbide_crucible": {"jumlah": 0, "lokasi": []},
        "surge_crucible": {"jumlah": 0, "lokasi": []},
        "cyanogen_synthesizer": {"jumlah": 0, "lokasi": []},
        "phase_synthesizer": {"jumlah": 0, "lokasi": []},
        "slag_centrifuge": {"jumlah": 0, "lokasi": []},
        "chemical_combustion_chamber": {"jumlah": 0, "lokasi": []},
        "pyrolysis_generator": {"jumlah": 0, "lokasi": []},
        "heat_reactor": {"jumlah": 0, "lokasi": []},

        # SINKS - Turrets
        "breach": {"jumlah": 0, "lokasi": []},
        "diffuse": {"jumlah": 0, "lokasi": []},
        "sublimate": {"jumlah": 0, "lokasi": []},
        "titan": {"jumlah": 0, "lokasi": []},
        "disperse": {"jumlah": 0, "lokasi": []},
        "afflict": {"jumlah": 0, "lokasi": []},
        "lustre": {"jumlah": 0, "lokasi": []},
        "scathe": {"jumlah": 0, "lokasi": []},
        "smite": {"jumlah": 0, "lokasi": []},
        "malign": {"jumlah": 0, "lokasi": []},

        # SINKS - Unit Fabricators
        "tank_fabricator": {"jumlah": 0, "lokasi": []},
        "ship_fabricator": {"jumlah": 0, "lokasi": []},
        "mech_fabricator": {"jumlah": 0, "lokasi": []},
        "tank_refabricator": {"jumlah": 0, "lokasi": []},
        "ship_refabricator": {"jumlah": 0, "lokasi": []},
        "mech_refabricator": {"jumlah": 0, "lokasi": []},
        "prime_refabricator": {"jumlah": 0, "lokasi": []},
        "tank_assembler": {"jumlah": 0, "lokasi": []},
        "ship_assembler": {"jumlah": 0, "lokasi": []},
        "mech_assembler": {"jumlah": 0, "lokasi": []},
        "basic_assembler_module": {"jumlah": 0, "lokasi": []},

        # SINKS - Storage & Cores
        "reinforced_container": {"jumlah": 0, "lokasi": []},
        "reinforced_vault": {"jumlah": 0, "lokasi": []},
        "core_bastion": {"jumlah": 0, "lokasi": []},
        "core_citadel": {"jumlah": 0, "lokasi": []},
        "core_acropolis": {"jumlah": 0, "lokasi": []},

        # OTHER
        "turbine_condenser": {"jumlah": 0, "lokasi": []},
        "beam_node": {"jumlah": 0, "lokasi": []},
        "reinforced_payload_conveyor": {"jumlah": 0, "lokasi": []},
        "unit_cargo_loader": {"jumlah": 0, "lokasi": []},
        "interplanetary_accelerator": {"jumlah": 0, "lokasi": []},
        "item_void": {"jumlah": 0, "lokasi": []},
        "constructor": {"jumlah": 0, "lokasi": []},
        "large_constructor": {"jumlah": 0, "lokasi": []},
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
        priority_cats = ['core_bastion', 'silicon_furnace', 'oxidation_chamber', 'surge_crucible', 'electrolyzer']

        for cat in priority_cats:
            if cat in self.game_data and 'lokasi' in self.game_data[cat]:
                for loc in self.game_data[cat]['lokasi']:
                    if abs(loc[0] - gx) <= 2 and abs(loc[1] - gy) <= 2:
                        return tuple(loc)

        for cat, data in self.game_data.items():
            if cat == 'pemain' or cat in priority_cats:
                continue
            if 'lokasi' in data:
                for loc in data['lokasi']:
                    if abs(loc[0] - gx) <= 2 and abs(loc[1] - gy) <= 2:
                        return tuple(loc)
        return (gx, gy)

    # --- Area Scan Decoder ---
    # Kode bangunan: PB=Plasma Bore, LPB=Large Plasma Bore, CB=Core Bastion,
    # TC=Turbine Condenser, SF=Silicon Furnace, BN=Beam Node, CC=Cliff Crusher,
    # EL=Electrolyzer, OC=Oxidation Chamber, SC=Surge Crucible,
    # D=Duct, DB=Duct Bridge, BT=Beam Tower

    @staticmethod
    def decode_rle(rle_str):
        """Decode Run-Length Encoding string kembali ke string asli.
        Format: (count)char untuk run >= 3, karakter langsung untuk 1-2.
        Contoh: '(4)0(3)1(2)2' → '000011122'
                '01(5)0210' → '010000210'  (satu per satu kecuali run dalam kurung)
        """
        return MapEnvironment._decode_rle_robust(rle_str)

    @staticmethod
    def _decode_rle_robust(rle_str):
        """Decode RLE format (count)char.
        Tile values: 0=kosong, 1=solid, 2=bangunan.
        Karakter di luar '(' langsung dijadikan tile.
        '(N)c' = ulangi karakter c sebanyak N kali.
        """
        result = []
        i = 0
        n = len(rle_str)
        while i < n:
            if rle_str[i] == '(':
                # Parse count di dalam kurung
                i += 1  # Lewati '('
                num_str = ""
                while i < n and rle_str[i] != ')':
                    num_str += rle_str[i]
                    i += 1
                if i < n:
                    i += 1  # Lewati ')'
                count = int(num_str) if num_str else 1
                # Karakter berikutnya adalah tile value
                if i < n:
                    result.append(rle_str[i] * count)
                    i += 1
            else:
                # Tile tunggal langsung
                result.append(rle_str[i])
                i += 1
        return "".join(result)

    def decode_area_scan(self, data):
        """Decode data area_scan dari mod menjadi dict terstruktur.
        
        Returns:
            dict dengan keys:
                cx, cy: posisi pusat pemain (koordinat absolut)
                x0, y0: pojok kiri-bawah area (koordinat absolut)
                sw, sh: ukuran area (lebar x tinggi)
                r: radius scan
                grid: numpy array (sw, sh) dtype int8, values 0/1/2
                buildings: list of dict {code, rx, ry, ax, ay, team}
                    code: kode singkat bangunan
                    rx,ry: koordinat relatif ke area
                    ax,ay: koordinat absolut
                    team: 1=milik pemain, 0=musuh
        """
        cx = data['cx']
        cy = data['cy']
        x0 = data['x0']
        y0 = data['y0']
        sw = data['sw']
        sh = data['sh']
        r = data['r']

        # Decode tile RLE
        raw_tiles = self._decode_rle_robust(data.get('rle', ''))
        expected = sw * sh
        # Pad atau trim jika perlu
        if len(raw_tiles) < expected:
            raw_tiles += '0' * (expected - len(raw_tiles))
        elif len(raw_tiles) > expected:
            raw_tiles = raw_tiles[:expected]

        # Buat grid numpy: data diurutkan baris per baris (y lalu x)
        grid = np.zeros((sw, sh), dtype=np.int8)
        for row_y in range(sh):
            offset = row_y * sw
            for col_x in range(sw):
                grid[col_x, row_y] = int(raw_tiles[offset + col_x])

        # Decode bangunan
        buildings = []
        bldg_str = data.get('b', '')
        if bldg_str:
            for entry in bldg_str.split(';'):
                parts = entry.split(',')
                if len(parts) >= 4:
                    code = parts[0]
                    rx, ry = int(parts[1]), int(parts[2])
                    team = int(parts[3])
                    buildings.append({
                        'code': code,
                        'rx': rx, 'ry': ry,           # Relatif ke area
                        'ax': x0 + rx, 'ay': y0 + ry, # Absolut
                        'team': team
                    })

        return {
            'cx': cx, 'cy': cy,
            'x0': x0, 'y0': y0,
            'sw': sw, 'sh': sh,
            'r': r,
            'grid': grid,
            'buildings': buildings
        }

    def format_area_for_ai(self, scan_result):
        """Format hasil decode area scan menjadi string ringkas untuk AI.
        
        Output dirancang seringkas mungkin tanpa mengorbankan informasi penting:
        - Header 1 baris: metadata area
        - Tile grid menggunakan karakter visual: .=kosong █=solid ▓=bangunan
        - Daftar bangunan dalam format tabel ringkas
        
        Returns:
            str: teks ringkas siap dikirim ke AI
        """
        cx, cy = scan_result['cx'], scan_result['cy']
        x0, y0 = scan_result['x0'], scan_result['y0']
        sw, sh = scan_result['sw'], scan_result['sh']
        grid = scan_result['grid']
        buildings = scan_result['buildings']

        lines = []
        
        # Header ringkas
        lines.append(f"AREA r={scan_result['r']} center=({cx},{cy}) origin=({x0},{y0}) size={sw}x{sh}")
        
        # Tile grid visual (render dari atas/y-tertinggi ke bawah/y-terendah)
        # Karakter: .=kosong(0) #=solid(1) @=bangunan(2)
        tile_chars = {0: '.', 1: '#', 2: '@'}
        lines.append("TILES:")
        for row_y in range(sh - 1, -1, -1):  # Y dari atas ke bawah
            row = ""
            for col_x in range(sw):
                val = int(grid[col_x, row_y])
                row += tile_chars.get(val, '?')
            # Tambahkan label Y di kanan setiap 5 baris
            if (row_y - y0) % 5 == 0 or row_y == sh - 1 or row_y == 0:
                lines.append(f"{row} y{y0 + row_y}")
            else:
                lines.append(row)

        # Daftar bangunan ringkas
        if buildings:
            # Kelompokkan berdasarkan kode
            by_code = {}
            for b in buildings:
                code = b['code']
                if code not in by_code:
                    by_code[code] = []
                by_code[code].append(b)
            
            lines.append("BLDG:")
            for code, blist in sorted(by_code.items()):
                team_mark = lambda b: "+" if b['team'] == 1 else "-"
                coords = " ".join(f"({b['ax']},{b['ay']}){team_mark(b)}" for b in blist)
                lines.append(f"  {code}[{len(blist)}]: {coords}")
        else:
            lines.append("BLDG: none")

        return "\n".join(lines)
