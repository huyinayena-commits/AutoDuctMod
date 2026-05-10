# Dokumentasi Sistem Kalkulasi Rute (A* Pathfinding)

## 1. Overview

Sistem kalkulasi rute menggunakan algoritma A* (A-Star) untuk menemukan jalur optimal antara titik awal dan titik akhir dalam game Mindustry. Sistem ini dirancang untuk membuat jalur duct yang efisien dengan mempertimbangkan wall/terrain sebagai obstacles utama, sambil mengabaikan bangunan untuk fleksibilitas routing.

### Tujuan Utama:
- Mencari jalur terpendek dari start ke goal
- Menghindari wall/terrain sebagai obstacles
- Menghasilkan instruksi build (Duct/Bridge) yang bisa langsung dikirim ke game

---

## 2. Arsitektur Sistem

### File Utama dan Fungsinya:

| File | Fungsi |
|------|--------|
| `logistics_optimizer.py` | Core A* algorithm, optimization loop, post-processing |
| `map_env.py` | Environment handling, grid management, edge detection |
| `otak.py` | GUI integration, user interface, socket communication |

### Class Utama:
- `LogisticsOptimizer(QThread)` - Worker thread untuk kalkulasi async
- `MapEnvironment` - Wrapper untuk state peta dan data bangunan
- `DashboardOtak` - Main GUI window

---

## 3. Fase 1: Baseline (Solusi Awal)

### Proses Step-by-Step:

1. **Inisialisasi**
   ```python
   grid = self.map_env.grid
   occupied_grid = grid.copy()
   ```

2. **Loop Setiap Pair**
   - Ambil start dan goal dari pair
   - Buat clean grid (hanya wall, buildings diabaikan)
   - Cari path dengan A*
   - Tandai path ke occupied_grid

3. **Clean Grid Creation**
   ```python
   clean_grid = (grid == 1).astype(np.int32)
   ```
   - grid == 1 → Wall (obstacle)
   - grid == 0 → Empty (bisa dilalui)
   - Buildings diabaikan (tidak dianggap obstacle)

4. **Direct Path (Tanpa Edge Detection)**
   ```python
   goal_center = goal
   start_edges = {start: (0, 0)}
   goal_edges = {goal_center: (0, 0)}
   path = self._astar_manual(clean_grid, start_edges, goal_edges)
   ```

5. **Occupied Grid Update**
   ```python
   for px, py in path:
       if 0 <= px < w and 0 <= py < h:
           occupied_grid[px, py] = 1
   ```
   - Setiap path ditandai di occupied_grid
   - Pair berikutnya tidak akan melewati path yang sudah ada

---

## 4. Fase 2: Rip-up & Reroute (Optimasi)

### Algoritma Iteratif:

```
For iteration = 1 to max_iterations (15):
    1. Cari rute terburuk (cost terbesar)
    2. Cabut rute tersebut dari solusi
    3. Hitung history penalty di sekitar rute yang dicabut
    4. Cari rute baru dengan cost lebih baik
    5. Jika ada improvement → update solusi
    6. Jika stagnation > 4 → early stopping
```

### Detail Step:

1. **Cari Rute Terburuk**
   ```python
   worst_idx = max(range(len(current['paths'])),
                   key=lambda i: current['paths'][i]['cost'])
   ```

2. **Rebuild Occupied Grid**
   ```python
   occupied = grid.copy()
   for p in new_paths:  # Semua path kecuali yang dicabut
       for px, py in p['coords']:
           occupied[px, py] = 1
   ```

3. **History Penalty**
   ```python
   history_cost = occupied.copy().astype(np.float64)
   penalty_strength = min(3.0, 1.0 + iteration * 0.3)
   for px, py in ripped['coords']:
       for ddx in range(-1, 2):
           for ddy in range(-1, 2):
               history_cost[px+ddx, py+ddy] += penalty_strength
   ```
   - Tambah cost di sekitar rute yang dicabut
   - Mendorong rute baru untuk mengambil jalur berbeda

4. **Rute Baru dengan Clean Grid**
   ```python
   clean_grid = (grid == 1).astype(np.int32)
   new_path = self._astar_manual_weighted(clean_grid, start_edges, goal_edges, history_cost)
   ```

---

## 5. Fase 3: Post-Processing

### Konversi Path ke Instruksi:

```python
def _post_process(self, grid, path):
    instruksi = []
    for i in range(len(path)):
        curr = path[i]
        
        # Tentukan rotasi
        if i < len(path) - 1:
            nxt = path[i + 1]
            dx = nxt[0] - curr[0]
            dy = nxt[1] - curr[1]
            if dx > 0: rot = 0      # East
            elif dy > 0: rot = 1    # North
            elif dx < 0: rot = 2    # West
            elif dy < 0: rot = 3    # South
        
        # Tentukan tipe (Duct atau Bridge)
        is_next_solid = grid[next_x, next_y] == 1
        is_prev_solid = grid[prev_x, prev_y] == 1
        tipe = 'B' if (is_next_solid or is_prev_solid) else 'D'
        
        instruksi.append(f"{x},{y},{tipe},{rot}")
```

### Penentuan Tipe:
- **D (Duct)** - Jika tile sebelumnya dan berikutnya bukan wall
- **B (Bridge)** - Jika tile sebelumnya atau berikutnya adalah wall (harus buat bridge untuk melwati)

---

## 6. A* Algorithm Details

### State Representation:

```python
state = (x, y, dx, dy, bridge_len)
```

| Komponen | Tipe | Deskripsi |
|----------|------|-----------|
| x, y | int | Posisi saat ini |
| dx, dy | int | Arah sebelumnya (0,0 jika start) |
| bridge_len | int | Panjang bridge saat ini |

### Heuristic Function:

```python
h = abs(x - goal_x) + abs(y - goal_y)  # Manhattan distance
```

### Cost Function:

```python
total_cost = step_cost + turn_penalty + bridge_penalty + history_penalty
```

| Cost Component | Nilai | Keterangan |
|---------------|-------|------------|
| step_cost | 1 (empty), 10 (wall) | Dasar movement |
| turn_penalty | 5 | Kalau arah berubah |
| bridge_penalty | 0 | Penalty untuk panjang bridge |
| history_penalty | variable | Dari rute sebelumnya |

### Constraints:

1. **Bridge Constraint**:
   ```python
   if bridge_len > 0 and (ndx, ndy) != (cdx, cdy):
       continue  # Tidak bisa belok saat di bridge
   
   next_bridge = bridge_len + 1 if is_solid else 0
   if next_bridge > MAX_BRIDGE_LEN:  # Max 3
       continue
   ```

2. **Occupied Grid**:
   - Path sebelumnya ditandai di occupied_grid
   - A* tidak bisa melewati tile yang sudah terpakai
   - Kecuali menggunakan Bridge (maka tetap bisa)

### Priority Queue (Min-Heap):

```python
heap = []
heapq.heappush(heap, (f_score, state))

while heap:
    f_score, state = heapq.heappop(heap)
    # Process neighbors...
```

---

## 7. Konfigurasi Parameters

```python
# Cost Constants
COST_EMPTY = 1        # Cost untuk tile kosong
COST_SOLID = 10       # Cost untuk wall/terrain
TURN_PENALTY = 5      # Penalty untuk belok
MAX_BRIDGE_LEN = 3    # Maksimal panjang bridge

# Optimization
max_iterations = 15       # Maksimal iterasi Rip-up & Reroute
stagnation_limit = 4      # Stop jika 4x berturut-turut tidak ada improvement

# Grid
MAP_WIDTH = 512           # Default map width
MAP_HEIGHT = 512          # Default map height
```

---

## 8. Debug Features

### Terminal Output:

1. **Pair Info**:
   ```
   [Debug-AStar] Pair 1: start=(251, 91) -> goal=(261, 106)
   [Debug-AStar] Pair 2: start=(252, 96) -> goal=(261, 106)
   ```

2. **Goal Reached**:
   ```
   [Debug-AStar] Goal reached at (261, 106)
   [Debug-AStar] Pair 1: path dari (251, 91) ke (261, 106), panjang=26, reached_goal=True
   ```

3. **Visualisasi ASCII Map**:
   ```
   📊 VISUALISASI RUTE
   ------------------------------------------------------------
    #  .  .  #  #  #  .  .  .  .  .  .  .  .  .  .  .  .  S12 .  # 
    #  #  .  .  .  .  .  .  .  .  .  .  .  .  .  .  2  2  2  2  #  #  . 
   ------------------------------------------------------------
   Legend: S=Start, G=Goal, .=Empty, #=Wall, 1-9=Path
   ```

### GUI Visualization:

- **Titik Awal**: S1, S2, S3, ... (warna biru)
- **Titik Akhir**: G (warna merah)
- **Rute**: Angka 1-9 (warna hijau)
- **Wall**: # (warna abu-abu)
- **Kalibrasi Marker**: ★ (titik putih)

---

## 9. Format Output

### Instruksi Build:

```
x,y,TIPE,ROTASI
```

| Komponen | Contoh | Keterangan |
|---------|--------|------------|
| x | 252 | Koordinat X |
| y | 91 | Koordinat Y |
| TIPE | D/B | D=Duct, B=Bridge |
| ROTASI | 0-3 | 0=East, 1=North, 2=West, 3=South |

### Contoh Output:
```
252,91,B,0    # Bridge di (252,91) menghadap East
253,91,D,0    # Duct di (253,91) menghadap East
254,91,D,0    # Duct di (254,91) menghadap East
255,91,D,0    # Duct di (255,91) menghadap East
```

### Kirim ke Game:
```python
message = "BUILD_PATH|" + ";".join(instructions)
socket_worker.send_message(message)
```

---

## 10. Perbaikan yang Dilakukan

### 1. Clean Grid (Building Diabaikan)
```python
# Sebelum: grid termasuk semua obstacles
grid = self.map_env.grid

# Sesudah: hanya wall/terrain yang dianggap obstacle
clean_grid = (grid == 1).astype(np.int32)
```
- Buildings tidak lagi dianggap obstacle
- Path bisa melewati area buildings
- Lebih fleksibel dan natural

### 2. Direct Path (Tanpa Edge Detection)
```python
# Sebelum: cari edge tiles di sekitar start/goal
start_edges = self.map_env.get_edge_tiles(start[0], start[1])
goal_edges = self.map_env.get_edge_tiles(goal_center[0], goal_center[1])

# Sesudah: langsung dari koordinat start ke goal
start_edges = {start: (0, 0)}
goal_edges = {goal_center: (0, 0)}
```
- Lebih sederhana dan langsung
- Mengurangi error dari edge detection

### 3. Consistent Phase 1 & 2
```python
# Fase 1 dan 2 sekarang sama-sama gunakan:
clean_grid = (grid == 1).astype(np.int32)
start_edges = {start: (0, 0)}
goal_edges = {goal_center: (0, 0)}
```
- Tidak ada inkonsistensi
- Hasil lebih stabil

### 4. Auto-save Offset Buildings
```python
# Offset disimpan otomatis ke file
with open("otak_offset.json", "w") as f:
    json.dump(self.category_offsets, f)

# Dimuat otomatis saat app start
self.category_offsets = self.load_offsets_auto()
```
- Posisi buildings bisa dikalibrasi
- persistence tanpa manual load

---

## 11. Troubleshooting

### Masalah: Path tidak sampai ke goal
- **Cause**: Goal coordinates salah
- **Solution**: Cek AI output dan `get_goal_building_center`

### Masalah: Path melwati wall
- **Cause**: Grid tidak clean
- **Solution**: Pastikan pakai `clean_grid = (grid == 1).astype(np.int32)`

### Masalah: Phase 2 lebih buruk dari Phase 1
- **Cause**: History penalty terlalu kuat
- **Solution**: Kurangi `penalty_strength` di `_rip_up_and_reroute`

### Masalah: Path tumpang tindih
- **Cause**: Occupied grid tidak diupdate
- **Solution**: Pastikan setiap path ditandai ke `occupied_grid`

---

## 12. Contoh Penggunaan

### Input:
- 12 Plasma Bore (sources)
- 2 Core Bastion (sinks)

### Output:
- 12 instruksi path
- Total ~271 tiles
- Rute optimal tanpa melewati wall

### Visualisasi:
```
#  .  .  #  #  #  .  .  .  .  .  .  .  .  .  .  .  .  .  S12 .  # 
#  #  .  .  .  .  .  .  .  .  .  .  .  .  .  .  2  2  2  2  #  #  . 
#  #  #  .  .  .  .  .  .  .  .  .  .  .  .  .  2  .  .  #  #  . 
#  .  6  6  6  6  6  6  6  3  3  3  3  3  3  3  3  3  3  3  3  #  G  #
```

---

## 13. Referensi

- A* Algorithm: https://en.wikipedia.org/wiki/A*_search_algorithm
- Mindustry Duct System: https://mindustry.fandom.com/wiki/Ducts
- Priority Queue: Python `heapq` module

---

**Last Updated:** 2026-05-10
**Version:** 1.0
**Author:** AutoDuctMod Team