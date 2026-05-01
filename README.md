# AutoDuct System - Mindustry Mod + PC Brain

## File yang Dibuat

| File | Deskripsi | Lokasi Build |
|------|-----------|-------------|
| `brain.py` | Otak (PC) - Python TCP server + A* pathfinding | Jalankan langsung di PC |
| `AutoDuctMod.java` | Mod (Android) - Java mod Mindustry | `autoduct/src/autoduct/AutoDuctMod.java` |
| `mod.hjson` | Metadata mod Mindustry | `autoduct/mod.hjson` |

---

## CARA BUILD MOD (Android)

### 1. Setup Project Mod

```bash
# Clone template mod Mindustry
git clone https://github.com/Anuken/MindustryJavaModTemplate autoduct
cd autoduct

# Hapus file template
rm -rf src/example mod.hjson

# Buat struktur folder
mkdir -p src/autoduct

# Copy file yang sudah dibuat
cp /path/to/AutoDuctMod.java src/autoduct/AutoDuctMod.java
cp /path/to/mod.hjson mod.hjson
```

### 2. Edit `build.gradle`

Tambahkan di `dependencies`:
```gradle
dependencies {
    compileOnly "com.github.Anuken.Mindustry:core:v157.4"
    compileOnly "com.github.Anuken.Arc:arc-core:v157.4"
}
```

### 3. Build APK

```bash
# Build mod JAR
./gradlew jar

# Atau untuk Android APK dengan mod built-in:
./gradlew android:assembleDebug
```

### 4. Install ke Android

```bash
adb install android/build/outputs/apk/debug/android-debug.apk
```

---

## CARA JALANKAN OTAK (PC)

### 1. Install Python Dependencies

```bash
pip install asyncio
```

### 2. Jalankan Otak

```bash
python brain.py
```

Output:
```
🧠 Otak berjalan di 0.0.0.0:7777
📱 Tunggu koneksi dari Mod Mindustry via ADB...
```

### 3. Setup ADB Reverse

```bash
# Di terminal PC (jalankan sekali sebelum main)
adb reverse tcp:7777 tcp:7777
```

---

## ALUR PENGGUNAAN

1. **Jalankan Otak** di PC: `python brain.py`
2. **Setup ADB**: `adb reverse tcp:7777 tcp:7777`
3. **Buka Mindustry** di Android
4. **Load map** Erekir
5. **Tekan tombol D** → Atur radius scan
6. **Tekan tombol S** → Scan blok dalam radius
7. **Tap blok A** (source) → **Tap blok B** (destination)
8. **Tekan tombol A** → Analisis jalur A*
9. **Tekan tombol R** → Build otomatis
10. **Tekan STOP** kapan saja untuk berhenti

---

## STRUKTUR FOLDER MOD

```
autoduct/
├── mod.hjson              # Metadata mod
├── build.gradle           # Build config
├── gradle.properties      # Gradle properties
├── src/
│   └── autoduct/
│       └── AutoDuctMod.java   # Main mod class
└── assets/
    └── (kosong - tidak perlu asset)
```

---

## CATATAN PENTING

### Mod (Java)
- Target: Mindustry Android Build 157.4
- Menggunakan reflection untuk akses internal game
- Butuh permission `INTERNET` di AndroidManifest.xml
- UI overlay menggunakan Arc scene2d API

### Otak (Python)
- Python 3.8+
- Asyncio untuk concurrent TCP handling
- A* pathfinding dengan Turn Cost + Wall-Hugging
- State machine untuk sequence locking

### Koneksi
- Protocol: JSON over TCP
- Header: 4-byte little-endian length
- Port: 7777 (via ADB reverse)
- Frekuensi: 60 FPS data stream

---

## TROUBLESHOOTING

| Masalah | Solusi |
|---------|--------|
| Mod tidak connect | Cek `adb reverse tcp:7777 tcp:7777` |
| Data tidak masuk | Cek firewall PC, pastikan port 7777 open |
| Build gagal | Cek resource cukup, path tidak terhalang |
| Kamera tidak pan | Cek `build_range` player, otak kirim `pan_camera` |
| Label tidak muncul | Cek `render_label` command dari otak |

---

## FITUR YANG SUDAH DIIMPLEMENTASI

### Mod (Java)
- [x] TCP client ke PC
- [x] Data streaming 60 FPS
- [x] Radius-based tile scanning
- [x] Building detection & classification
- [x] Duct network mapping
- [x] Obstacle detection
- [x] UI overlay buttons (D, S, A, R)
- [x] Label rendering (A, B, C...)
- [x] Ghost block rendering
- [x] Build execution
- [x] Camera panning
- [x] Notification display

### Otak (Python)
- [x] TCP server
- [x] Data parser & World Model
- [x] A* pathfinding dengan Turn Cost
- [x] Wall-Hugging Heuristic
- [x] Bridge auto-detection
- [x] Resource calculator
- [x] Target Mismatch validation
- [x] State machine (locked sequence)
- [x] Ghost path generator
- [x] Auto-movement planner
- [x] Command generator

---

*AutoDuct System v1.0*
*Mindustry Android Build 157.4*
