const Socket = Packages.java.net.Socket;
const PrintWriter = Packages.java.io.PrintWriter;
const BufferedReader = Packages.java.io.BufferedReader;
const InputStreamReader = Packages.java.io.InputStreamReader;
const Thread = Packages.java.lang.Thread;
const Runnable = Packages.java.lang.Runnable;

let socket = null;
let out = null;
let inReader = null;
let timer = 0;
let reconnectTimer = 0;

let butuhScanData = false;
let isScanningMap = false;
let mapW = 0, mapH = 0, currentMapY = 0;

// Variabel Highlight Visual
let hlStartX = -1, hlStartY = -1;
let hlEndX = -1, hlEndY = -1;
let calibX = -1, calibY = -1; // Variabel Kalibrasi Map


// Variabel Antrean Bangunan & Hapus
let buildQueue = [];
let breakQueue = [];

// Variabel Path Preview (Jalur Kalkulasi Visual)
let pathPreview = [];       // Array {x, y, type, rot} untuk render
let pathFadeAlpha = 0;      // Alpha saat ini (untuk animasi fade-in/out)
let pathFadeTarget = 0;     // Target alpha (1.0 = tampil, 0 = hilang)
let pathBuildProgress = 0;  // Index titik yang sudah dibangun (untuk efek progress)
let pathIsBuilding = false; // Apakah sedang dalam proses build dari preview
let pathFadeDelay = 0;      // Timer delay sebelum highlight hilang setelah build selesai

function buatStringArray(arr) {
    let s = "[";
    for (let i = 0; i < arr.length; i++) {
        s += "[" + arr[i].x + "," + arr[i].y + "]";
        if (i < arr.length - 1) s += ",";
    }
    return s + "]";
}

function connectToPC() {
    if (socket != null && !socket.isClosed()) return;
    try {
        socket = new Socket("127.0.0.1", 5050);
        out = new PrintWriter(socket.getOutputStream(), true);
        inReader = new BufferedReader(new InputStreamReader(socket.getInputStream()));
        Log.info("[AI-Radar] Berhasil terhubung ke PC (Otak) via localhost:5050!");

        new Thread(new Runnable({
            run: function () {
                while (socket != null && !socket.isClosed()) {
                    try {
                        let pesanPC = inReader.readLine();
                        if (pesanPC == null) {
                            Log.info("[AI-Radar] Koneksi terputus dari PC (pesan null).");
                            socket.close();
                            break;
                        }
                        let teks = String(pesanPC);

                        if (teks.equals("SCAN_SEKARANG")) butuhScanData = true;
                        else if (teks.equals("SCAN_MAP")) {
                            mapW = Vars.world.width(); mapH = Vars.world.height();
                            currentMapY = 0; isScanningMap = true;
                            if (out != null) out.println("{\"tipe\": \"map_start\", \"width\": " + mapW + ", \"height\": " + mapH + "}");
                        }
                        // SCAN_AREA: Ambil tile + bangunan dalam radius dari posisi pemain
                        // Format: SCAN_AREA atau SCAN_AREA|radius
                        else if (teks.equals("SCAN_AREA") || teks.startsWith("SCAN_AREA|")) {
                            let scanRadius = 20;
                            if (teks.startsWith("SCAN_AREA|")) {
                                scanRadius = parseInt(teks.substring(10));
                                if (isNaN(scanRadius) || scanRadius < 1) scanRadius = 20;
                            }
                            let unit = Vars.player.unit();
                            if (unit != null && out != null) {
                                let cx = Math.round(unit.x / 8);
                                let cy = Math.round(unit.y / 8);
                                let ww = Vars.world.width();
                                let wh = Vars.world.height();
                                let x0 = Math.max(0, cx - scanRadius);
                                let y0 = Math.max(0, cy - scanRadius);
                                let x1 = Math.min(ww - 1, cx + scanRadius);
                                let y1 = Math.min(wh - 1, cy + scanRadius);
                                let sw = x1 - x0 + 1;
                                let sh = y1 - y0 + 1;

                                // Tile encoding: 0=kosong 1=solid 2=bangunan, RLE compressed
                                // Scan baris per baris (y dari y0 ke y1), tiap baris x dari x0 ke x1
                                let raw = "";
                                for (let yy = y0; yy <= y1; yy++) {
                                    for (let xx = x0; xx <= x1; xx++) {
                                        let tile = Vars.world.tile(xx, yy);
                                        if (tile == null) { raw += "1"; }
                                        else if (tile.build != null) { raw += "2"; }
                                        else if (tile.solid()) { raw += "1"; }
                                        else { raw += "0"; }
                                    }
                                }
                                // RLE: "000011122" -> "(4)0(3)1(2)2"
                                // Format: (count)char untuk run >= 3, karakter langsung untuk 1-2
                                let rle = "";
                                let i = 0;
                                while (i < raw.length) {
                                    let ch = raw.charAt(i);
                                    let count = 1;
                                    while (i + count < raw.length && raw.charAt(i + count) == ch) count++;
                                    if (count >= 3) rle += "(" + count + ")" + ch;
                                    else { for (let j = 0; j < count; j++) rle += ch; }
                                    i += count;
                                }

                                // Bangunan dalam area: kode singkat
                                // PB=plasmaBore LPB=largePlasmaBore CB=coreBastion TC=turbineCondenser
                                // SF=siliconArcFurnace BN=beamNode CC=cliffCrusher EL=electrolyzer
                                // OC=oxidationChamber SC=surgeCrucible D=duct DB=ductBridge
                                // Lainnya=?+nama
                                let bldgList = [];
                                let bldgMap = {};
                                bldgMap[Blocks.plasmaBore] = "PB";
                                bldgMap[Blocks.largePlasmaBore] = "LPB";
                                bldgMap[Blocks.coreBastion] = "CB";
                                bldgMap[Blocks.turbineCondenser] = "TC";
                                bldgMap[Blocks.siliconArcFurnace] = "SF";
                                bldgMap[Blocks.beamNode] = "BN";
                                bldgMap[Blocks.cliffCrusher] = "CC";
                                bldgMap[Blocks.electrolyzer] = "EL";
                                bldgMap[Blocks.oxidationChamber] = "OC";
                                bldgMap[Blocks.surgeCrucible] = "SC";
                                bldgMap[Blocks.duct] = "D";
                                bldgMap[Blocks.ductBridge] = "DB";
                                bldgMap[Blocks.beamTower] = "BT";

                                Groups.build.each(function (b) {
                                    let bx = Math.round(b.x / 8);
                                    let by = Math.round(b.y / 8);
                                    if (bx >= x0 && bx <= x1 && by >= y0 && by <= y1) {
                                        let code = bldgMap[b.block];
                                        if (code == null) code = "?" + b.block.name;
                                        let tm = (b.team == Vars.player.team()) ? 1 : 0;
                                        // Format: "kode,x,y,tim" (koordinat relatif ke x0,y0)
                                        bldgList.push(code + "," + (bx - x0) + "," + (by - y0) + "," + tm);
                                    }
                                });

                                let json = "{\"tipe\":\"area_scan\""
                                    + ",\"cx\":" + cx + ",\"cy\":" + cy + ",\"r\":" + scanRadius
                                    + ",\"x0\":" + x0 + ",\"y0\":" + y0
                                    + ",\"sw\":" + sw + ",\"sh\":" + sh
                                    + ",\"rle\":\"" + rle + "\""
                                    + ",\"b\":\"" + bldgList.join(";") + "\""
                                    + "}";
                                out.println(json);
                                Log.info("[AI-Radar] Area scan selesai: " + sw + "x" + sh + " tiles, " + bldgList.length + " bangunan.");
                            }
                        }
                        // Menerima perintah Highlight Titik Awal/Akhir
                        else if (teks.startsWith("HL|")) {
                            let parts = teks.substring(3).split(",");
                            if (parts[0] == "1") { hlStartX = parseInt(parts[1]); hlStartY = parseInt(parts[2]); }
                            else if (parts[0] == "2") { hlEndX = parseInt(parts[1]); hlEndY = parseInt(parts[2]); }
                        }
                        // Menerima perintah Marker Kalibrasi Map
                        else if (teks.startsWith("CALIB_MARK|")) {
                            let parts = teks.substring(11).split(",");
                            calibX = parseInt(parts[0]);
                            calibY = parseInt(parts[1]);
                        }
                        // Menerima antrean bangun Duct/Bridge (langsung bangun + preview)
                        else if (teks.startsWith("BUILD_PATH|")) {
                            let rawData = teks.substring(11);
                            let points = rawData.split(";");
                            buildQueue = [];
                            pathPreview = [];
                            for (let i = 0; i < points.length; i++) {
                                let c = points[i].split(",");
                                if (c.length == 4) {
                                    let p = { x: parseInt(c[0]), y: parseInt(c[1]), type: c[2], rot: parseInt(c[3]) };
                                    buildQueue.push(p);
                                    pathPreview.push(p);
                                }
                            }
                            pathFadeTarget = 1.0;
                            pathFadeAlpha = 1.0; // Langsung tampil 100% tanpa fade-in jika sedang mode build
                            pathBuildProgress = 0;
                            pathIsBuilding = true;
                            pathFadeDelay = 0;
                            Log.info("[AI-Radar] Path diterima & ditampilkan: " + pathPreview.length + " titik.");
                        }
                        // Menerima preview jalur TANPA membangun (hanya visual)
                        else if (teks.startsWith("PREVIEW_PATH|")) {
                            let rawData = teks.substring(13);
                            let points = rawData.split(";");
                            pathPreview = [];
                            for (let i = 0; i < points.length; i++) {
                                let c = points[i].split(",");
                                if (c.length == 4) {
                                    pathPreview.push({ x: parseInt(c[0]), y: parseInt(c[1]), type: c[2], rot: parseInt(c[3]) });
                                }
                            }
                            pathFadeTarget = 1.0;
                            pathFadeAlpha = 0;
                            pathBuildProgress = -1;
                            pathIsBuilding = false;
                            pathFadeDelay = 0;
                            Log.info("[AI-Radar] Preview jalur ditampilkan: " + pathPreview.length + " titik.");
                        }
                        // Konfirmasi build dari preview yang sudah ditampilkan
                        else if (teks.equals("CONFIRM_BUILD")) {
                            if (pathPreview.length > 0) {
                                buildQueue = [];
                                for (let i = 0; i < pathPreview.length; i++) {
                                    buildQueue.push(pathPreview[i]);
                                }
                                pathBuildProgress = 0;
                                pathIsBuilding = true;
                                pathFadeDelay = 0;
                                Log.info("[AI-Radar] Build dikonfirmasi! Membangun " + buildQueue.length + " titik.");
                            }
                        }
                        // Hapus preview jalur
                        else if (teks.equals("CLEAR_PREVIEW")) {
                            pathPreview = [];
                            pathFadeTarget = 0;
                            pathIsBuilding = false;
                            pathFadeDelay = 0;
                            Log.info("[AI-Radar] Preview jalur dihapus.");
                        }
                        // Menerima antrean bangun Beam Node
                        else if (teks.startsWith("BUILD_BEAM|")) {
                            let rawData = teks.substring(11);
                            let points = rawData.split(";");
                            for (let i = 0; i < points.length; i++) {
                                let c = points[i].split(",");
                                if (c.length >= 2) {
                                    buildQueue.push({ x: parseInt(c[0]), y: parseInt(c[1]), type: "BEAM", rot: 0 });
                                }
                            }
                        }
                        // Menerima antrean hapus bangunan (Undo)
                        else if (teks.startsWith("BREAK_PATH|")) {
                            let rawData = teks.substring(11);
                            let points = rawData.split(";");
                            for (let i = 0; i < points.length; i++) {
                                let c = points[i].split(",");
                                if (c.length >= 2) {
                                    breakQueue.push({ x: parseInt(c[0]), y: parseInt(c[1]) });
                                }
                            }
                            Log.info("[AI-Radar] Perintah hapus (Undo) diterima: " + breakQueue.length + " titik.");
                        }
                    } catch (e) {
                        Log.info("[AI-Radar] Error saat membaca pesan dari PC: " + e);
                        break;
                    }
                }
            }
        })).start();
    } catch (err) {
        // Log.info("[AI-Radar] Gagal terhubung ke PC."); // Sengaja dikomentari agar log tidak spam setiap 2 detik
        socket = null;
        out = null;
        inReader = null;
    }
}

Events.on(ClientLoadEvent, function (e) {
    connectToPC();
});

// --- RENDER VISUAL GLOW (HIGHLIGHT) ---
Events.run(Trigger.draw, function () {
    // Highlight Titik Awal & Akhir (marker asli)
    if (hlStartX != -1) {
        Draw.color(Color.valueOf("d4f0ff"));
        Draw.alpha(0.8 + Math.sin(Time.time / 5) * 0.2);
        Lines.square(hlStartX * 8, hlStartY * 8, 4);
    }
    if (hlEndX != -1) {
        Draw.color(Color.valueOf("d4f0ff"));
        Draw.alpha(0.8 + Math.sin(Time.time / 5) * 0.2);
        Lines.square(hlEndX * 8, hlEndY * 8, 4);
    }
    
    // Highlight Kalibrasi (Kotak Putih Terang)
    if (calibX != -1 && calibY != -1) {
        Draw.color(Color.white);
        Draw.alpha(0.9 + Math.sin(Time.time / 3) * 0.1);
        Lines.square(calibX * 8, calibY * 8, 4.5);
        Fill.square(calibX * 8, calibY * 8, 1.5); // Dot di tengah
    }

    // === RENDER PATH PREVIEW (Jalur Kalkulasi) ===
    // Animasi fade-in/out halus
    if (pathFadeTarget > pathFadeAlpha) {
        pathFadeAlpha = Math.min(pathFadeAlpha + 0.04, pathFadeTarget);
    } else if (pathFadeTarget < pathFadeAlpha) {
        pathFadeAlpha = Math.max(pathFadeAlpha - 0.03, pathFadeTarget);
        if (pathFadeAlpha <= 0.01) { pathPreview = []; pathFadeAlpha = 0; }
    }

    if (pathPreview.length > 0 && pathFadeAlpha > 0) {
        for (let i = 0; i < pathPreview.length; i++) {
            let p = pathPreview[i];
            let px = p.x * 8, py = p.y * 8;
            
            Draw.color(Color.white);
            // Sedikit efek denyut agar tidak terlalu kaku
            let pulse = 0.8 + 0.2 * Math.sin(Time.time / 5);
            let alpha = pathFadeAlpha * pulse;
            
            // Jika titik tersebut sudah selesai dibangun, turunkan intensitas cahayanya
            if (pathBuildProgress >= 0 && i < pathBuildProgress) {
                alpha *= 0.3;
            }
            
            Draw.alpha(alpha);
            // radius 4 = kotak 8x8 pixel, yang persis menutupi 1 ubin
            Fill.square(px, py, 4);
        }
    }

    Draw.reset();
});

Events.run(Trigger.update, function () {
    // Coba koneksi ulang tiap 2 detik (120 frame) jika terputus
    if (socket == null || socket.isClosed()) {
        reconnectTimer++;
        if (reconnectTimer >= 120) {
            reconnectTimer = 0;
            Log.info("[AI-Radar] Mencoba menyambungkan kembali ke PC...");
            connectToPC();
        }
        return;
    }

    if (out == null || !Vars.state.isPlaying() || Vars.player == null) return;

timer++;
if (timer >= 60) {
    timer = 0;
    let unit = Vars.player.unit();
    if (unit != null) {
        let pX = Math.round(unit.x / 8), pY = Math.round(unit.y / 8), pHP = Math.round(unit.health);
        out.println("{\"tipe\": \"status_pemain\", \"x\": " + pX + ", \"y\": " + pY + ", \"hp\": " + pHP + "}");
    }
}

if (butuhScanData) {
    butuhScanData = false;
    // Definisi semua kategori bangunan yang di-track
    let cats = {
        plasma_bore:        { block: Blocks.plasmaBore,         c: 0, l: [] },
        large_plasma_bore:  { block: Blocks.largePlasmaBore,    c: 0, l: [] },
        core_bastion:       { block: Blocks.coreBastion,        c: 0, l: [] },
        turbine_condenser:  { block: Blocks.turbineCondenser,   c: 0, l: [] },
        silicon_furnace:    { block: Blocks.siliconArcFurnace,  c: 0, l: [] },
        beam_node:          { block: Blocks.beamNode,           c: 0, l: [] },
        cliff_crusher:      { block: Blocks.cliffCrusher,       c: 0, l: [] },
        electrolyzer:       { block: Blocks.electrolyzer,       c: 0, l: [] },
        oxidation_chamber:  { block: Blocks.oxidationChamber,   c: 0, l: [] },
        surge_crucible:     { block: Blocks.surgeCrucible,      c: 0, l: [] }
    };
    Groups.build.each(function (b) {
        if (b.team == Vars.player.team()) {
            let bX = Math.round(b.x / 8), bY = Math.round(b.y / 8);
            for (let key in cats) {
                if (b.block == cats[key].block) {
                    cats[key].c++;
                    cats[key].l.push({ x: bX, y: bY });
                    break;
                }
            }
        }
    });
    // Bangun JSON output
    let parts = [];
    for (let key in cats) {
        parts.push("\"" + key + "\": {\"jumlah\": " + cats[key].c + ", \"lokasi\": " + buatStringArray(cats[key].l) + "}");
    }
    out.println("{\"tipe\": \"radar_map\", " + parts.join(", ") + "}");
}

if (isScanningMap) {
    for (let i = 0; i < 10; i++) {
        if (currentMapY >= mapH) { isScanningMap = false; break; }
        let baris = [];
        for (let x = 0; x < mapW; x++) {
            let tile = Vars.world.tile(x, currentMapY);
            // ATURAN BARU: Halangan jika Solid ATAU ada bangunan apa pun (Duct, Node, dll)
            let isObstacle = (tile != null && (tile.solid() || tile.build != null));
            baris.push(isObstacle ? "1" : "0");
        }
        out.println("{\"tipe\": \"map_chunk\", \"y\": " + currentMapY + ", \"data\": \"" + baris.join("") + "\"}");
        currentMapY++;
    }
}

// MEMBANGUN DUCT, BRIDGE & BEAM NODE (ROTASI DAN BLOK DIKENDALIKAN PYTHON)
if (buildQueue.length > 0) {
    let unit = Vars.player.unit();
    if (unit != null && unit.canBuild()) {
        let target = buildQueue.shift();
        if (target == null || target.x == null || target.y == null) {
            continue;
        }
        let tile = Vars.world.tile(target.x, target.y);

        if (tile != null && tile.build == null) {
            let blockToBuild;
            if (target.type == "BEAM") blockToBuild = Blocks.beamNode;
            else if (target.type == "B") blockToBuild = Blocks.ductBridge;
            else if (target.type == "R") blockToBuild = Blocks.duct;  // Router/Junction = duct
            else if (target.type == "T") blockToBuild = Blocks.duct;  // Terminal = duct
            else blockToBuild = Blocks.duct;
            tile.setNet(blockToBuild, Vars.player.team(), target.rot);
        }

        // Update progress preview highlight
        if (pathIsBuilding) {
            pathBuildProgress++;
        }
    }
}

// MENGHAPUS BANGUNAN (UNDO)
if (breakQueue.length > 0) {
    let unit = Vars.player.unit();
    if (unit != null && unit.canBuild()) {
        let target = breakQueue.shift();
        let tile = Vars.world.tile(target.x, target.y);

        if (tile != null && tile.build != null && tile.build.team == Vars.player.team()) {
            tile.setNet(Blocks.air, Vars.player.team(), 0);
        }
    }
}

// Fade-out preview setelah semua titik terbangun
if (pathIsBuilding && buildQueue.length == 0 && pathPreview.length > 0) {
    pathIsBuilding = false;
    pathFadeDelay = 180; // Highlight akan bertahan selama 3 detik sebelum hilang
}

if (pathFadeDelay > 0) {
    pathFadeDelay--;
    if (pathFadeDelay <= 0) {
        pathFadeTarget = 0; // Mulai animasi fade-out perlahan
        Log.info("[AI-Radar] Build selesai! Preview akan fade-out.");
    }
}
});