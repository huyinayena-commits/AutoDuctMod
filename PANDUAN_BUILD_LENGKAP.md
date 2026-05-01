# PANDUAN BUILD LENGKAP — AutoDuct System

## 📁 STRUKTUR FOLDER PROJECT

```
AutoDuct-Project/                          ← Folder utama (bisa di mana saja)
│
├── 📂 brain/                               ← Folder Otak (PC)
│   ├── brain.py                            ← File utama otak
│   ├── requirements.txt                    ← Dependencies Python
│   └── config.json                         ← Konfigurasi otak
│
├── 📂 autoduct-mod/                        ← Folder Mod Mindustry (Android)
│   ├── mod.hjson                           ← Metadata mod
│   ├── build.gradle                        ← Build config Gradle
│   ├── gradle.properties                   ← Gradle properties
│   ├── settings.gradle                     ← Settings Gradle
│   ├── 📂 src/
│   │   └── 📂 autoduct/
│   │       └── AutoDuctMod.java            ← Main mod class
│   ├── 📂 gradle/
│   │   └── wrapper/
│   │       ├── gradle-wrapper.jar
│   │       └── gradle-wrapper.properties
│   ├── gradlew                             ← Gradle wrapper (Linux/Mac)
│   ├── gradlew.bat                         ← Gradle wrapper (Windows)
│   └── 📂 android/                         ← Android-specific files
│       ├── build.gradle
│       └── 📂 src/
│           └── 📂 main/
│               ├── AndroidManifest.xml     ← TAMBAH PERMISSION INTERNET
│               └── 📂 java/
│
└── 📂 docs/                                ← Dokumentasi tambahan
    └── README.md
```

---

## 🛠️ CARA BUILD OTAK (PC)

### Langkah 1: Install Python

Pastikan Python 3.8+ sudah terinstall:

```bash
python --version
# Output: Python 3.10.12 (atau lebih tinggi)
```

### Langkah 2: Buat Folder Otak

```bash
# Di PC, buka terminal
mkdir ~/AutoDuct-Project
cd ~/AutoDuct-Project
mkdir brain
cd brain
```

### Langkah 3: Copy File

Copy `brain.py` ke folder `brain/`:

```bash
# Windows
copy C:\Users\Nama\Downloads\brain.py .

# Linux/Mac
cp ~/Downloads/brain.py .
```

### Langkah 4: Buat requirements.txt

Buat file baru `requirements.txt`:

```txt
# requirements.txt
# AutoDuct Brain dependencies
# Python 3.8+ required

# No external dependencies needed!
# brain.py only uses Python standard library:
# - asyncio (built-in)
# - json (built-in)
# - struct (built-in)
# - heapq (built-in)
# - math (built-in)
# - dataclasses (built-in)
# - typing (built-in)
# - enum (built-in)
# - collections (built-in)
```

### Langkah 5: Buat config.json (Opsional)

```json
{
  "host": "0.0.0.0",
  "port": 7777,
  "buffer_size": 65536,
  "base_move_cost": 1.0,
  "turn_cost": 2.0,
  "wall_hug_bonus": 0.5,
  "bridge_cost": 5.0
}
```

### Langkah 6: Jalankan Otak

```bash
# Pastikan di folder brain/
cd ~/AutoDuct-Project/brain

# Jalankan
python brain.py
```

Output yang diharapkan:
```
🧠 Otak berjalan di 0.0.0.0:7777
📱 Tunggu koneksi dari Mod Mindustry via ADB...
```

---

## 🛠️ CARA BUILD MOD (Android)

### Langkah 1: Install Prerequisites

#### A. Java JDK 17

```bash
# Windows: Download dari https://adoptium.net/
# Linux:
sudo apt install openjdk-17-jdk

# Mac:
brew install openjdk@17
```

Verifikasi:
```bash
java -version
# Output: openjdk version "17.0.x"
```

#### B. Android SDK (Command Line Tools)

```bash
# 1. Download dari https://developer.android.com/studio#command-tools
# 2. Extract ke folder, misal: C:\Android\Sdk (Windows) atau ~/Android/Sdk (Linux/Mac)

# 3. Set environment variable:
# Windows (PowerShell):
[Environment]::SetEnvironmentVariable("ANDROID_HOME", "C:\Android\Sdk", "User")

# Linux/Mac:
export ANDROID_HOME=$HOME/Android/Sdk
export PATH=$PATH:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools
```

#### C. Install SDK Components

```bash
sdkmanager --licenses
sdkmanager "platforms;android-33"
sdkmanager "build-tools;33.0.0"
sdkmanager "platform-tools"
```

#### D. Install ADB (sudah termasuk di platform-tools)

```bash
adb --version
# Output: Android Debug Bridge version x.x.x
```

---

### Langkah 2: Clone Template Mod

```bash
# Di terminal, pilih folder parent
cd ~/AutoDuct-Project

# Clone template mod Mindustry
git clone https://github.com/Anuken/MindustryJavaModTemplate.git autoduct-mod

cd autoduct-mod

# Hapus file template
rm -rf src/example
rm mod.hjson
```

---

### Langkah 3: Copy File Mod

```bash
# Buat folder struktur
mkdir -p src/autoduct

# Copy file yang sudah dibuat
# Windows:
copy C:\Users\Nama\Downloads\AutoDuctMod.java src\autoduct\
copy C:\Users\Nama\Downloads\mod.hjson .

# Linux/Mac:
cp ~/Downloads/AutoDuctMod.java src/autoduct/
cp ~/Downloads/mod.hjson .
```

---

### Langkah 4: Edit Build Configuration

#### A. Edit `build.gradle` (Root)

Buka file `build.gradle` di root folder, ganti isinya:

```gradle
// build.gradle (ROOT)
plugins {
    id "java"
}

// Mindustry version
ext {
    mindustryVersion = "v157.4"
    arcVersion = "v157.4"
}

allprojects {
    repositories {
        mavenCentral()
        maven { url "https://raw.githubusercontent.com/Zelaux/MindustryRepo/master/repository" }
        maven { url "https://jitpack.io" }
    }
}

// Dependencies untuk mod
dependencies {
    compileOnly "com.github.Anuken.Mindustry:core:$mindustryVersion"
    compileOnly "com.github.Anuken.Arc:arc-core:$arcVersion"
}

// JAR output
jar {
    archiveFileName = "autoduct-mod.jar"
    from {
        configurations.runtimeClasspath.collect { it.isDirectory() ? it : zipTree(it) }
    }
}
```

#### B. Edit `gradle.properties`

```properties
# gradle.properties
org.gradle.jvmargs=-Xmx2048m
org.gradle.daemon=true
org.gradle.parallel=true
```

#### C. Edit `settings.gradle`

```gradle
// settings.gradle
rootProject.name = "autoduct-mod"
```

---

### Langkah 5: Edit Android Config (Untuk APK)

#### A. Buat/Edit `android/build.gradle`

```gradle
// android/build.gradle
apply plugin: "com.android.application"

android {
    compileSdkVersion 33
    buildToolsVersion "33.0.0"

    defaultConfig {
        applicationId "io.anuke.mindustry.autoduct"
        minSdkVersion 14
        targetSdkVersion 33
        versionCode 1
        versionName "1.0"
    }

    buildTypes {
        release {
            minifyEnabled false
            proguardFiles getDefaultProguardFile("proguard-android.txt"), "proguard-rules.pro"
        }
        debug {
            debuggable true
        }
    }

    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}

dependencies {
    implementation project(":")
    implementation "com.github.Anuken.Mindustry:core:v157.4"
    implementation "com.github.Anuken.Arc:arc-core:v157.4"
}
```

#### B. Edit `android/src/main/AndroidManifest.xml`

**PENTING: TAMBAH PERMISSION INTERNET!**

```xml
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="io.anuke.mindustry.autoduct">

    <!-- TAMBAH INI -->
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <!-- SAMPAI SINI -->

    <application
        android:allowBackup="true"
        android:label="Mindustry AutoDuct"
        android:theme="@android:style/Theme.NoTitleBar.Fullscreen">

        <activity android:name="mindustry.android.AndroidLauncher"
            android:configChanges="orientation|screenSize|smallestScreenSize"
            android:screenOrientation="landscape"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
```

---

### Langkah 6: Build Mod

#### Opsi A: Build JAR Mod (Untuk desktop testing)

```bash
cd ~/AutoDuct-Project/autoduct-mod

# Build JAR
./gradlew jar

# Output ada di: build/libs/autoduct-mod.jar
```

#### Opsi B: Build APK Android (Untuk Android)

```bash
cd ~/AutoDuct-Project/autoduct-mod

# Build debug APK
./gradlew android:assembleDebug

# Output ada di: android/build/outputs/apk/debug/android-debug.apk
```

#### Opsi C: Install Langsung ke Device

```bash
# Pastikan Android sudah connect via USB
cd ~/AutoDuct-Project/autoduct-mod

# Build + Install + Run
./gradlew android:installDebug android:run
```

---

### Langkah 7: Install APK ke Android

```bash
# Jika sudah build APK tapi belum install:
adb install android/build/outputs/apk/debug/android-debug.apk

# Jika sudah terinstall, update:
adb install -r android/build/outputs/apk/debug/android-debug.apk
```

---

## 🔌 SETUP KONEKSI ADB

### Langkah 1: Enable USB Debugging di Android

1. Buka **Settings** → **About Phone**
2. Tap **Build Number** 7x sampai muncul "Developer mode enabled"
3. Kembali ke **Settings** → **System** → **Developer Options**
4. Aktifkan **USB Debugging**
5. Hubungkan Android ke PC via USB
6. Di PC, jalankan: `adb devices`
7. Di Android, allow USB debugging

### Langkah 2: Setup ADB Reverse

```bash
# Jalankan di PC (satu kali sebelum main)
adb reverse tcp:7777 tcp:7777

# Verifikasi
adb reverse --list
# Output: tcp:7777 tcp:7777
```

### Langkah 3: Test Koneksi

```bash
# Di terminal PC, jalankan otak dulu:
cd ~/AutoDuct-Project/brain
python brain.py

# Buka Mindustry di Android
# Mod akan otomatis connect ke otak
# Di terminal PC akan muncul:
# ✅ Mod terhubung dari 127.0.0.1:xxxxx
```

---

## 🎮 CARA MAIN

### Urutan Tombol:

| Tombol | Fungsi | State |
|--------|--------|-------|
| **D** | Atur radius scan (10→15→20→25→30→50→10) | IDLE |
| **S** | Scan blok dalam radius, muncul label A,B,C | DISTANCE_SET |
| **Tap A** | Pilih building sumber (source) | SCANNED |
| **Tap B** | Pilih building tujuan (destination) | SCANNED |
| **A** | Analisis jalur A*, muncul ghost preview | SELECTED |
| **R** | Build otomatis jalur duct | ANALYZED |
| **STOP** | Berhenti build, ambil alih kamera | BUILDING |

### Contoh Alur:

```
1. Buka map Erekir
2. Tekan D → Radius = 25
3. Tekan S → Muncul label: A(Core), B(Furnace), C(Drill)
4. Tap C (Plasma Bore - Beryllium) → Source = C
5. Tap A (Core Bastion) → Destination = A
6. Tekan A → Otak hitung A*, muncul ghost + biaya
7. Tekan R → Build otomatis dari C ke A
8. Jika out of range → Auto pan camera → Resume build
9. Selesai! Jalur duct otomatis terbangun
```

---

## 🔧 TROUBLESHOOTING

### 1. Mod tidak connect ke Otak

```bash
# Cek ADB reverse
adb reverse --list
# Jika kosong, jalankan:
adb reverse tcp:7777 tcp:7777

# Cek port listening di PC
netstat -an | grep 7777
# Harus ada: LISTENING 0.0.0.0:7777

# Cek firewall
# Windows: Allow Python through firewall
# Linux: sudo ufw allow 7777/tcp
```

### 2. Build Gradle gagal

```bash
# Bersihkan cache
./gradlew clean

# Download ulang dependencies
./gradlew --refresh-dependencies

# Cek Java version
java -version  # Harus 17

# Set JAVA_HOME jika perlu
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk
```

### 3. APK crash saat dibuka

```bash
# Cek logcat
adb logcat -s "AutoDuct" *:S

# Pastikan permission INTERNET di AndroidManifest.xml
# Pastikan ADB reverse sudah di-setup
# Pastikan otak sudah berjalan sebelum buka game
```

### 4. Data tidak sampai ke Otak

```bash
# Cek di terminal otak, harus ada:
# ✅ Mod terhubung dari 127.0.0.1:xxxxx

# Jika tidak ada, cek:
# - Apakah mod sudah terinstall?
# - Apakah game sudah di-load?
# - Apakah ADB reverse aktif?
# - Apakah ada error di logcat?
```

### 5. Build tidak jalan

```bash
# Cek resource cukup
# Cek path tidak terhalang bangunan baru
# Cek player dalam build range
# Cek tidak ada enemy attack (tombol STOP aktif)
```

---

## 📋 CHECKLIST BUILD

### Sebelum Build:
- [ ] Java JDK 17 terinstall
- [ ] Android SDK terinstall
- [ ] ADB terinstall & device terdeteksi
- [ ] File `AutoDuctMod.java` sudah di-copy ke `src/autoduct/`
- [ ] File `mod.hjson` sudah di-copy ke root
- [ ] `AndroidManifest.xml` sudah ditambah permission INTERNET
- [ ] `build.gradle` sudah di-edit

### Setelah Build:
- [ ] APK berhasil di-build tanpa error
- [ ] APK berhasil di-install ke Android
- [ ] `adb reverse tcp:7777 tcp:7777` sudah dijalankan
- [ ] Otak (`brain.py`) sudah berjalan di PC
- [ ] Game bisa dibuka & mod aktif
- [ ] Tombol D,S,A,R muncul di HUD
- [ ] Koneksi Mod-Otak berhasil (ada log "Mod terhubung")

---

## 📝 CATATAN TAMBAHAN

### Port yang Digunakan:
| Port | Arah | Fungsi |
|------|------|--------|
| 7777 | PC ← Android | Mod kirim data ke Otak |
| 7777 | PC → Android | Otak kirim command ke Mod |

### Protocol Format:
```
[4 bytes: length (little-endian)] [N bytes: JSON payload]
```

### Frekuensi Data:
- Mod → Otak: 60 FPS (setiap frame)
- Otak → Mod: 30 FPS (setiap 2 frame)

### Memory Usage:
- Otak: ~50-100 MB (tergantung radius)
- Mod: ~5-10 MB overhead

---

*Panduan Build AutoDuct System v1.0*
*Mindustry Android Build 157.4*
