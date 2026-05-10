import sys
import subprocess
import math
import numpy as np

try:
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                                 QPushButton, QLabel, QProgressBar, QScrollArea, QFrame, QTabWidget,
                                 QMessageBox, QCheckBox, QGridLayout)
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtGui import QColor, QBrush, QPen
    import pyqtgraph as pg
except ImportError:
    print("Modul belum lengkap! Silakan jalankan: pip install PyQt5 pyqtgraph")
    sys.exit(1)

from map_env import MapEnvironment, UKURAN_BANGUNAN, WARNA_BANGUNAN, BEAM_RANGE
from socket_worker import SocketWorker
from logistics_optimizer import LogisticsOptimizer
from beam_planner import BeamPlanner
from ai_planner import AIPlanner

# (Global variables dan fungsi algorithm lama telah dipindah ke modul terpisah:
#  map_env.py, logistics_optimizer.py, beam_planner.py)

# =======================
# PYQTGRAPH VISUALIZER WIDGET
# =======================
class PetaVisualWidget(QWidget):
    def __init__(self, parent_dashboard):
        super().__init__()
        self.dashboard = parent_dashboard
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        toolbar = QFrame()
        toolbar.setStyleSheet("background-color: #121826;")
        t_layout = QHBoxLayout(toolbar)
        t_layout.setContentsMargins(10, 5, 10, 5)
        
        lbl_hint = QLabel("W/A/S/D / Numpad: Pan | +/-: Zoom")
        lbl_hint.setStyleSheet("color: #00E5FF; font-weight: bold; margin-right: 10px; font-family: Arial; font-size: 12px;")
        t_layout.addWidget(lbl_hint)
        
        btn_zoom_in = QPushButton("➕ Zoom")
        btn_zoom_in.clicked.connect(self.zoom_in)
        btn_zoom_out = QPushButton("➖ Zoom")
        btn_zoom_out.clicked.connect(self.zoom_out)
        btn_reset = QPushButton("🏠 Reset")
        btn_reset.clicked.connect(self.reset_view)
        
        for btn in [btn_zoom_in, btn_zoom_out, btn_reset]:
            btn.setStyleSheet("background-color: #1a2235; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;")
            t_layout.addWidget(btn)
            
        t_layout.addStretch()
        
        # Tooltip Koordinat Real-Time
        self.lbl_tooltip = QLabel("[—, —]")
        self.lbl_tooltip.setStyleSheet("color: #888888; font-family: Courier; font-size: 11px; margin-left: 10px;")
        t_layout.addWidget(self.lbl_tooltip)
        layout.addWidget(toolbar)
        
        # Legenda Warna Peta
        legenda = QFrame()
        legenda.setStyleSheet("background-color: #0d1220;")
        l_leg = QHBoxLayout(legenda)
        l_leg.setContentsMargins(10, 3, 10, 3)
        l_leg.setSpacing(12)
        warna_leg = [
            ("● Plasma", "#FF32C8"), ("● Core", "#FFD700"),
            ("● Turbine", "#00C8FF"), ("● Beam", "#AAFFAA"),
            ("● Awal", "#0064FF"), ("● Akhir", "#FF3232"),
            ("━ Rute", "#00FF00"), ("★ NewBeam", "#FFFF00"),
        ]
        for teks, warna in warna_leg:
            lbl = QLabel(teks)
            lbl.setStyleSheet(f"color: {warna}; font-size: 10px; font-weight: bold;")
            l_leg.addWidget(lbl)
        l_leg.addStretch()
        layout.addWidget(legenda)
        
        pg.setConfigOption('background', '#0b0f19')
        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setAspectLocked(True)
        self.plot_widget.hideAxis('bottom')
        self.plot_widget.hideAxis('left')
        layout.addWidget(self.plot_widget)
        
        self.image_item = pg.ImageItem()
        self.plot_widget.addItem(self.image_item)
        self.has_auto_ranged = False
        self.overlay_items = []
        
        # Sambungkan event klik & hover peta ke sistem handler
        self.plot_widget.scene().sigMouseClicked.connect(self.on_map_clicked)
        self.plot_widget.scene().sigMouseMoved.connect(self.on_mouse_moved)
        
    def on_mouse_moved(self, pos):
        me = self.dashboard.map_env
        if self.plot_widget.sceneBoundingRect().contains(pos):
            vb = self.plot_widget.getViewBox()
            mousePoint = vb.mapSceneToView(pos)
            x, y = math.floor(mousePoint.x()), math.floor(mousePoint.y())
            if me.is_ready() and 0 <= x < me.width and 0 <= y < me.height:
                tile_type = me.identify_tile(x, y)
                self.lbl_tooltip.setText(f"[{x}, {y}] {tile_type}")
                self.lbl_tooltip.setStyleSheet("color: #00E5FF; font-family: Courier; font-size: 11px;")
            else:
                self.lbl_tooltip.setText("[—, —]")
                self.lbl_tooltip.setStyleSheet("color: #888888; font-family: Courier; font-size: 11px;")
    
    def on_map_clicked(self, event):
        me = self.dashboard.map_env
        if not self.dashboard.mode_klik_peta: return
        vb = self.plot_widget.getViewBox()
        pos = event.scenePos()
        if self.plot_widget.sceneBoundingRect().contains(pos):
            mousePoint = vb.mapSceneToView(pos)
            x, y = math.floor(mousePoint.x()), math.floor(mousePoint.y())
            if me.is_ready() and 0 <= x < me.width and 0 <= y < me.height:
                if event.button() == Qt.LeftButton:
                    # Smart Snap via MapEnvironment (numpy vectorized)
                    if me.grid[x, y] == 1:
                        result = me.smart_snap(x, y, max_radius=3)
                        if result:
                            (x, y), _ = result
                        else:
                            return  # Tile terisolasi, tolak
                    self.dashboard.tambah_titik((x, y))
                elif event.button() == Qt.RightButton:
                    self.dashboard.hapus_titik_terdekat((x, y))
        
    def zoom_in(self): self.plot_widget.getViewBox().scaleBy((0.8, 0.8))
    def zoom_out(self): self.plot_widget.getViewBox().scaleBy((1.2, 1.2))
    def reset_view(self): self.plot_widget.autoRange()

    def center_camera_on_player(self):
        gd = self.dashboard.map_env.game_data
        if "pemain" not in gd or not gd["pemain"]:
            return
        try:
            px, py = gd["pemain"]["x"], gd["pemain"]["y"]
            vb = self.plot_widget.getViewBox()
            vb.setRange(xRange=[px-20, px+20], yRange=[py-20, py+20], padding=0)
        except Exception:
            pass
        
    def render_peta(self):
        me = self.dashboard.map_env
        if not me.is_ready(): return
        grid = me.grid
        gd = me.game_data
        
        w, h = grid.shape
        img_array = np.zeros((w, h, 3), dtype=np.uint8)
        
        img_array[:, :, 0] = 20
        img_array[:, :, 1] = 20
        img_array[:, :, 2] = 30
        
        mask_halangan = (grid == 1)
        img_array[mask_halangan] = [100, 100, 100]
        
        for cat, warna in WARNA_BANGUNAN.items():
            s = UKURAN_BANGUNAN.get(cat, 3)
            for loc in gd[cat]["lokasi"]:
                px, py = loc
                x_start = px - (s - 1) // 2
                x_end = x_start + s
                y_start = py - (s - 1) // 2
                y_end = y_start + s
                
                x_min = max(0, x_start)
                x_max = min(w, x_end)
                y_min = max(0, y_start)
                y_max = min(h, y_end)
                
                # Gambar interior
                img_array[x_min:x_max, y_min:y_max] = warna
                
                # Gambar border gelap agar bangunan berdempetan dapat dibedakan
                border_color = [max(0, c - 60) for c in warna]
                if x_min < w: img_array[x_min, y_min:y_max] = border_color
                if x_max > 0: img_array[x_max-1, y_min:y_max] = border_color
                if y_min < h: img_array[x_min:x_max, y_min] = border_color
                if y_max > 0: img_array[x_min:x_max, y_max-1] = border_color
                
                # Center dot terang untuk penanda pusat
                if 0 <= px < w and 0 <= py < h:
                    img_array[px, py] = [255, 255, 255]
                
        # Bersihkan garis / teks lama
        for item in self.overlay_items:
            self.plot_widget.removeItem(item)
        self.overlay_items.clear()
        
        titik = self.dashboard.titik_klik
        
        # FITUR: Garis Penghubung (Dashed Line Preview) untuk Pasangan Titik
        for i in range(0, len(titik)-1, 2):
            A = titik[i]
            B = titik[i+1]
            line = pg.PlotCurveItem([A[0] + 0.5, B[0] + 0.5], [A[1] + 0.5, B[1] + 0.5], pen=pg.mkPen(color='w', width=3, style=Qt.DashLine))
            self.plot_widget.addItem(line)
            self.overlay_items.append(line)
            
        # FITUR: Visual Feedback Interaktif & Pewarnaan Titik
        for i, pt in enumerate(titik):
            px, py = pt
            pair_num = (i // 2) + 1
            is_start = (i % 2 == 0) # Genap = Awal (A1, A2), Ganjil = Akhir (B1, B2)
            
            if 0 <= px < w and 0 <= py < h:
                if is_start: 
                    img_array[px, py] = [0, 100, 255] # Biru Terang (A)
                else: 
                    img_array[px, py] = [255, 50, 50] # Merah Tua (B)
                
            label_teks = f"{pair_num}{'A' if is_start else 'B'}"
            text_item = pg.TextItem(label_teks, color='w', anchor=(0.5, 0.5))
            
            font = text_item.textItem.font()
            font.setPointSize(10)
            font.setBold(True)
            text_item.setFont(font)
            text_item.setPos(px + 0.5, py + 0.5)
            self.plot_widget.addItem(text_item)
            self.overlay_items.append(text_item)
                
        # Gambar Rute Hijau Pipa Terkalkulasi
        if len(self.dashboard.rute_terakhir) > 0:
            for item in self.dashboard.rute_terakhir:
                try:
                    px, py = map(int, item.split(",")[:2])
                    if 0 <= px < w and 0 <= py < h:
                        img_array[px, py] = [0, 255, 0]
                except: pass

        # Gambar Beam Node Plan (Kuning untuk node baru, Cyan garis koneksi)
        if self.dashboard.beam_plan:
            for bx, by in self.dashboard.beam_plan:
                if 0 <= bx < w and 0 <= by < h:
                    img_array[bx, by] = [255, 255, 0]  # Kuning terang
            
            for (ax, ay), (bx, by) in self.dashboard.beam_connections:
                line = pg.PlotCurveItem([ax + 0.5, bx + 0.5], [ay + 0.5, by + 0.5], 
                    pen=pg.mkPen(color=(0, 255, 255, 150), width=2, style=Qt.DashLine))
                self.plot_widget.addItem(line)
                self.overlay_items.append(line)

        self.image_item.setImage(img_array)
        
        if not self.has_auto_ranged:
            self.plot_widget.autoRange()
            self.has_auto_ranged = True

# =======================
# DASHBOARD UTAMA (PYQT5)
# =======================
class DashboardOtak(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Mindustry AI Dashboard Pro v2")
        self.showMaximized() 
        self.setStyleSheet("QMainWindow { background-color: #0b0f19; }")

        # === Core State ===
        self.map_env = MapEnvironment()
        self.kategori_terpilih = "plasma_bore"
        self.mod_terhubung = False
        self.map_scan_done = False
        self.bangunan_scan_done = False
        self.area_scan_result = None    # Hasil decode area_scan terakhir
        self.area_scan_text = None      # Format teks AI-friendly terakhir
        self.build_history = []         # Riwayat path yang sudah dibangun di game
        self.redo_build_history = []    # Riwayat path yang di-undo dari game
        self._ai_pending_result = None  # Buffer thread-safe untuk hasil AI Phi-3

        self.titik_klik = []
        self.rute_terakhir = []
        self.undo_stack = []
        self.redo_stack = []
        self.saved_paths = []
        self.mode_klik_peta = True
        self.optimizer_worker = None  # LogisticsOptimizer QThread
        
        # Beam Node Planner state
        self.beam_plan = []
        self.beam_connections = []
        self.beam_history = []  # Menyimpan history (beams, connections, info)
        self.beam_history_index = -1

        self.buat_antarmuka()
        self.start_adb()

        # === Socket Worker (QThread) ===
        self.socket_worker = SocketWorker(port=5050)
        self.socket_worker.connection_changed.connect(self._on_connection_changed)
        self.socket_worker.status_changed.connect(self._on_status_changed)
        self.socket_worker.player_updated.connect(self._on_player_updated)
        self.socket_worker.buildings_received.connect(self._on_buildings_received)
        self.socket_worker.map_started.connect(self._on_map_started)
        self.socket_worker.map_chunk_received.connect(self._on_map_chunk)
        self.socket_worker.map_completed.connect(self._on_map_completed)
        self.socket_worker.area_scan_received.connect(self._on_area_scan)
        self.socket_worker.start()
        
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_gui_loop)
        self.timer.start(100)

    # === Socket Signal Handlers (thread-safe) ===
    def _on_connection_changed(self, connected):
        self.mod_terhubung = connected

    def _on_status_changed(self, status):
        self._socket_status = status

    def _on_player_updated(self, data):
        self.map_env.game_data["pemain"] = data
        if self.map_scan_done:
            self.peta_widget.center_camera_on_player()

    def _on_buildings_received(self, parsed):
        gd = self.map_env.game_data
        for kat in gd:
            if kat != 'pemain' and kat in parsed:
                gd[kat] = parsed[kat]
        self.bangunan_scan_done = True

    def _on_map_started(self, w, h):
        self.map_env.init_grid(w, h)

    def _on_map_chunk(self, y, data):
        self.map_env.set_chunk(y, data)

    def _on_map_completed(self):
        self.map_scan_done = True
        self.peta_widget.center_camera_on_player()

    def _on_area_scan(self, data):
        """Handler saat data area_scan diterima dari mod."""
        try:
            self.area_scan_result = self.map_env.decode_area_scan(data)
            self.area_scan_text = self.map_env.format_area_for_ai(self.area_scan_result)
            print(f"[Area Scan] Diterima: {self.area_scan_result['sw']}x{self.area_scan_result['sh']} tiles, "
                  f"{len(self.area_scan_result['buildings'])} bangunan")
            # Cetak preview ke console
            print(self.area_scan_text)
        except Exception as e:
            print(f"[Area Scan] Error decode: {e}")
            self.area_scan_result = None
            self.area_scan_text = None

    def request_area_scan(self, radius=20):
        """Kirim perintah SCAN_AREA ke mod dengan radius tertentu.
        
        Args:
            radius: jarak dari posisi pemain (default 20)
        
        Returns:
            bool: True jika perintah berhasil dikirim
        """
        if not self.mod_terhubung:
            print("[Area Scan] Mod belum terhubung!")
            return False
        pesan = f"SCAN_AREA|{radius}" if radius != 20 else "SCAN_AREA"
        return self.socket_worker.send_message(pesan)

    def get_area_scan_text(self):
        """Ambil hasil area scan terakhir dalam format teks ringkas untuk AI.
        
        Returns:
            str atau None jika belum ada data
        """
        return self.area_scan_text

    def keyPressEvent(self, event):
        mod = event.modifiers()
        key = event.key()
        
        # Shortcut dengan Ctrl
        if mod == Qt.ControlModifier:
            if key == Qt.Key_Z: self.undo(); return
            elif key == Qt.Key_Y: self.redo(); return
            elif key == Qt.Key_S: self.simpan_ke_file(); return
            elif key == Qt.Key_O: self.muat_dari_file(); return
        if mod == (Qt.ControlModifier | Qt.ShiftModifier):
            if key == Qt.Key_Z: self.redo(); return
        
        # Shortcut tanpa modifier
        if key in (Qt.Key_Return, Qt.Key_Enter): self.kalkulasi_saja(); return
        elif key == Qt.Key_Delete: self.hapus_semua(); return
        elif key == Qt.Key_Space: self.toggle_mode_klik(); return
        elif key == Qt.Key_Escape:
            if self.mode_klik_peta: self.toggle_mode_klik()
            return
        
        # Navigasi peta (WASD / Arrow / Numpad)
        vb = self.peta_widget.plot_widget.getViewBox()
        view_rect = vb.viewRect()
        dx = view_rect.width() * 0.1
        dy = view_rect.height() * 0.1
        
        if key in (Qt.Key_W, Qt.Key_Up, Qt.Key_8): vb.translateBy(y=dy)
        elif key in (Qt.Key_S, Qt.Key_Down, Qt.Key_2): vb.translateBy(y=-dy)
        elif key in (Qt.Key_A, Qt.Key_Left, Qt.Key_4): vb.translateBy(x=-dx)
        elif key in (Qt.Key_D, Qt.Key_Right, Qt.Key_6): vb.translateBy(x=dx)
        elif key in (Qt.Key_Plus, Qt.Key_Equal): self.peta_widget.zoom_in()
        elif key == Qt.Key_Minus: self.peta_widget.zoom_out()
        else: super().keyPressEvent(event)

    def simpan_state_history(self):
        state = {
            'klik': list(self.titik_klik),
            'rute': list(self.rute_terakhir)
        }
        self.undo_stack.append(state)
        self.redo_stack.clear()
        
    def undo(self):
        if len(self.undo_stack) > 0:
            current_state = {
                'klik': list(self.titik_klik),
                'rute': list(self.rute_terakhir)
            }
            self.redo_stack.append(current_state)
            
            state = self.undo_stack.pop()
            self.titik_klik = list(state['klik'])
            self.rute_terakhir = list(state['rute'])
            self.update_waypoint_ui()
            self.peta_widget.render_peta()
            
    def redo(self):
        if len(self.redo_stack) > 0:
            current_state = {
                'klik': list(self.titik_klik),
                'rute': list(self.rute_terakhir)
            }
            self.undo_stack.append(current_state)
            
            state = self.redo_stack.pop()
            self.titik_klik = list(state['klik'])
            self.rute_terakhir = list(state['rute'])
            self.update_waypoint_ui()
            self.peta_widget.render_peta()

    def toggle_mode_klik(self):
        self.mode_klik_peta = not self.mode_klik_peta
        if self.mode_klik_peta:
            self.btn_mode_klik.setText("🖱️ Mode Input Peta: AKTIF")
            self.btn_mode_klik.setStyleSheet("background-color: #00AA00; color: white; padding: 6px; border-radius: 5px; font-weight: bold;")
        else:
            self.btn_mode_klik.setText("🖱️ Mode Input Peta: NONAKTIF")
            self.btn_mode_klik.setStyleSheet("background-color: #444444; color: white; padding: 6px; border-radius: 5px; font-weight: bold;")

    def tambah_titik(self, koordinat):
        if len(self.titik_klik) >= 100:
            QMessageBox.warning(self, "Batas Maksimal", "Maksimal 100 titik (50 pasangan).")
            return
            
        self.simpan_state_history()
        self.titik_klik.append(koordinat)
            
        self.update_waypoint_ui()
        self.peta_widget.render_peta()
        
        # Auto-Calculate: jika checkbox aktif dan pasangan baru saja lengkap
        if self.chk_auto_calc.isChecked() and len(self.titik_klik) >= 2 and len(self.titik_klik) % 2 == 0:
            QTimer.singleShot(300, self.kalkulasi_saja)
        
    # FITUR EDITING (Klik Kanan Hapus Titik Terdekat)
    def hapus_titik_terdekat(self, coord):
        if not self.titik_klik: return
        cx, cy = coord
        best_i, best_dist = -1, float('inf')
        for i, pt in enumerate(self.titik_klik):
            d = math.sqrt((pt[0] - cx)**2 + (pt[1] - cy)**2)
            if d <= 2.5 and d < best_dist:
                best_dist = d
                best_i = i
        if best_i >= 0:
            self.simpan_state_history()
            self.titik_klik.pop(best_i)
            self.update_waypoint_ui()
            self.peta_widget.render_peta()

    def hapus_semua(self):
        if len(self.titik_klik) >= 3:
            jawab = QMessageBox.question(self, "Konfirmasi", 
                f"Hapus {len(self.titik_klik)} titik dan semua rute?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if jawab != QMessageBox.Yes: return
        self.simpan_state_history()
        self.titik_klik.clear()
        self.rute_terakhir.clear()
        self.update_waypoint_ui()
        self.peta_widget.render_peta()
        self.lbl_astar_log.setText("Semua titik & rute dihapus.")
        self.lbl_estimasi.setText("")
        self.btn_bangun.setEnabled(False)

    # FITUR: Indikator UX Menunggu Pasangan
    def update_waypoint_ui(self):
        jml = len(self.titik_klik)
        pairs = jml // 2
        
        if jml == 0: 
            status = "🔵 Menunggu Titik Awal (1A)"
            warna = "#00FFFF"
        elif jml % 2 != 0: 
            status = f"🔴 Menunggu Titik Akhir ({pairs + 1}B)"
            warna = "#FF5555"
        else: 
            status = f"🟢 Siap Dihitung ({pairs} Pasangan)"
            warna = "#55FF55"
            
        self.lbl_status_pasangan.setText(status)
        self.lbl_status_pasangan.setStyleSheet(f"color: {warna}; font-family: Arial; font-size: 13px; font-weight: bold;")
        self.lbl_waypoints.setText(f"Total Koordinat: {jml} Titik")

    def simpan_ke_file(self):
        import json
        try:
            vb = self.peta_widget.plot_widget.getViewBox()
            rect = vb.viewRect()
            state = {
                'klik': self.titik_klik,
                'rute': self.rute_terakhir,
                'kamera': [rect.left(), rect.top(), rect.width(), rect.height()]
            }
            with open("otak_save_state.json", "w") as f: json.dump(state, f)
            QMessageBox.information(self, "Berhasil", "State (Titik, Rute, & Kamera) berhasil disimpan!")
        except Exception as e:
            QMessageBox.warning(self, "Gagal", f"Gagal menyimpan: {str(e)}")

    def muat_dari_file(self):
        import json
        try:
            with open("otak_save_state.json", "r") as f: state = json.load(f)
            self.simpan_state_history()
            self.titik_klik = [tuple(x) for x in state['klik']]
            self.rute_terakhir = state['rute']
            cam = state['kamera']
            self.peta_widget.plot_widget.getViewBox().setRange(xRange=[cam[0], cam[0]+cam[2]], yRange=[cam[1], cam[1]+cam[3]], padding=0)
            self.update_waypoint_ui()
            self.peta_widget.render_peta()
            self.btn_bangun.setEnabled(len(self.rute_terakhir) > 0)
            QMessageBox.information(self, "Berhasil", "State berhasil dimuat!")
        except Exception as e:
            QMessageBox.warning(self, "Gagal", f"Gagal memuat state (file tidak ditemukan).")

    def auto_suggest_rute(self):
        gd = self.map_env.game_data
        all_bore = gd["plasma_bore"]["lokasi"] + gd["large_plasma_bore"]["lokasi"]
        if not all_bore or not gd["core_bastion"]["lokasi"]:
            QMessageBox.warning(self, "Gagal", "Dibutuhkan Plasma Bore / Large Plasma Bore dan Core Bastion.")
            return
        self.lbl_astar_log.setText("Menganalisis Auto Suggestion...")
        self.lbl_astar_log.setStyleSheet("color: #FFFF00; font-weight: bold;")
        best_dist = float('inf')
        best_pair = None
        for b in all_bore:
            for c in gd["core_bastion"]["lokasi"]:
                dist = abs(b[0] - c[0]) + abs(b[1] - c[1])
                if dist < best_dist:
                    best_dist = dist
                    best_pair = (b, c)
        if best_pair:
            self.simpan_state_history()
            self.titik_klik = [tuple(best_pair[0]), tuple(best_pair[1])]
            self.update_waypoint_ui()
            self.peta_widget.render_peta()
            self.kalkulasi_saja()

    def minta_analisis_ai(self):
        """Meminta Phi-3 di Termux untuk menganalisis dan memberikan pairing logistik."""
        # Cek apakah peta sudah pernah di-scan (bukan flag sementara)
        if not self.map_env.is_ready():
            QMessageBox.warning(self, "Gagal", "Peta belum disinkronisasi. Klik 'Sinkronisasi' terlebih dahulu.")
            return
        
        # Cek apakah ada bangunan yang terdeteksi
        gd = self.map_env.game_data
        has_sources = any(gd.get(t, {}).get("jumlah", 0) > 0 for t in ["plasma_bore", "large_plasma_bore"])
        has_sinks = any(gd.get(t, {}).get("jumlah", 0) > 0 for t in ["core_bastion", "silicon_furnace", "electrolyzer", "oxidation_chamber", "surge_crucible"])
        if not has_sources or not has_sinks:
            QMessageBox.warning(self, "Gagal", "Tidak ada pasangan sumber-tujuan yang terdeteksi.\nPastikan ada minimal 1 Plasma Bore dan 1 Core/Pabrik di peta.")
            return
            
        self.lbl_astar_log.setText("🧠 Sedang bertanya ke AI Phi-3 di HP Anda...")
        self.lbl_astar_log.setStyleSheet("color: #FF00FF; font-weight: bold;")
        QApplication.processEvents()
        
        planner = AIPlanner(self.map_env)
        self._ai_pending_result = None  # Buffer untuk thread-safe
        import threading
        
        def _task():
            hasil = planner.request_plan()
            self._ai_pending_result = hasil
            
        threading.Thread(target=_task, daemon=True).start()

    def _check_ai_result(self):
        """Dipanggil oleh update_gui_loop untuk memproses hasil AI di main thread (thread-safe)."""
        if self._ai_pending_result is None:
            return
        hasil = self._ai_pending_result
        self._ai_pending_result = None  # Konsumsi hasil, reset buffer
        
        if "error" in hasil:
            error_msg = hasil["error"]
            raw_hint = hasil.get("raw", "")
            self.lbl_astar_log.setText(f"❌ AI Error: {error_msg}")
            self.lbl_astar_log.setStyleSheet("color: #FF4444; font-weight: bold;")
            if raw_hint:
                print(f"[AI-Debug] Raw response:\n{raw_hint}")
            return
            
        pairs = hasil.get("pairs", [])
        reasoning = hasil.get("reasoning", "Tidak ada alasan yang diberikan.")
        
        if not pairs:
            self.lbl_astar_log.setText("🤔 AI tidak menemukan rute yang perlu dibangun.")
            self.lbl_astar_log.setStyleSheet("color: #AAAAAA;")
            return
        
        # Validasi koordinat: pastikan ada di dalam batas peta
        w, h = self.map_env.width, self.map_env.height
        valid_pairs = []
        for p in pairs:
            try:
                sx, sy = int(p["source"][0]), int(p["source"][1])
                tx, ty = int(p["target"][0]), int(p["target"][1])
                if 0 <= sx < w and 0 <= sy < h and 0 <= tx < w and 0 <= ty < h:
                    valid_pairs.append(p)
                else:
                    print(f"[AI-Debug] Koordinat di luar peta, dibuang: {p}")
            except (KeyError, IndexError, TypeError) as e:
                print(f"[AI-Debug] Format pair tidak valid, dibuang: {p} ({e})")
        
        if not valid_pairs:
            self.lbl_astar_log.setText("❌ Semua koordinat dari AI tidak valid (di luar peta).")
            self.lbl_astar_log.setStyleSheet("color: #FF4444; font-weight: bold;")
            return
            
        # Simpan ke titik_klik
        self.simpan_state_history()
        self.titik_klik = []
        for p in valid_pairs:
            src = (int(p["source"][0]), int(p["source"][1]))
            tgt = (int(p["target"][0]), int(p["target"][1]))
            self.titik_klik.extend([src, tgt])
                
        self.update_waypoint_ui()
        self.peta_widget.render_peta()
        
        self.lbl_astar_log.setText(f"💡 AI ({len(valid_pairs)} pair): {reasoning}")
        self.lbl_astar_log.setStyleSheet("color: #00FF00; font-weight: bold;")
        
        # Langsung kalkulasi rute A*
        self.kalkulasi_saja()

    def buat_antarmuka(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ---------------- SIDEBAR (KIRI) ----------------
        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setMinimumWidth(280)
        self.sidebar_scroll.setMaximumWidth(350)
        self.sidebar_scroll.setStyleSheet("QScrollArea { border: none; background-color: #121826; }")

        sidebar_content = QWidget()
        sidebar_content.setStyleSheet("background-color: transparent;")
        sidebar_layout = QVBoxLayout(sidebar_content)
        sidebar_layout.setContentsMargins(15, 20, 15, 20)
        sidebar_layout.setSpacing(15)
        self.sidebar_scroll.setWidget(sidebar_content)

        lbl_header = QLabel("🤖 OTAK AI (Pro)")
        lbl_header.setStyleSheet("font-family: Arial; font-size: 22px; font-weight: bold; color: #00E5FF;")
        sidebar_layout.addWidget(lbl_header, alignment=Qt.AlignLeft)

        # 1. KONEKSI
        f_sync = QFrame()
        f_sync.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 8px; }")
        l_sync = QVBoxLayout(f_sync)
        l_sync.setContentsMargins(10, 10, 10, 10)
        l_sync.addWidget(QLabel("1. KONEKSI"))
        self.lbl_status = QLabel("Status: Terputus")
        self.lbl_status.setStyleSheet("color: #FF4444; font-weight: bold;")
        l_sync.addWidget(self.lbl_status)
        self.btn_adb = QPushButton("Start ADB Bridge")
        self.btn_adb.clicked.connect(self.start_adb)
        l_sync.addWidget(self.btn_adb)
        self.btn_sync = QPushButton("🔄 Sinkronisasi")
        self.btn_sync.clicked.connect(self.request_sync_all)
        l_sync.addWidget(self.btn_sync)
        sidebar_layout.addWidget(f_sync)

        # 2. INPUT RUTE (REDESIGN)
        f_point = QFrame()
        f_point.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 8px; }")
        l_point = QVBoxLayout(f_point)
        l_point.setContentsMargins(10, 10, 10, 10)
        l_point.addWidget(QLabel("2. SISTEM INPUT RUTING"))
        
        self.lbl_status_pasangan = QLabel("🔵 Menunggu Titik Awal (1A)")
        self.lbl_status_pasangan.setStyleSheet("color: #00FFFF; font-family: Arial; font-size: 13px; font-weight: bold;")
        l_point.addWidget(self.lbl_status_pasangan)
        
        self.lbl_waypoints = QLabel("Total Koordinat: 0 Titik")
        self.lbl_waypoints.setStyleSheet("color: #AAAAAA; font-size: 11px;")
        l_point.addWidget(self.lbl_waypoints)
        
        self.btn_mode_klik = QPushButton("🖱️ Mode Input Peta: AKTIF")
        self.btn_mode_klik.setStyleSheet("background-color: #00AA00; color: white; padding: 6px; border-radius: 5px; font-weight: bold;")
        self.btn_mode_klik.clicked.connect(self.toggle_mode_klik)
        l_point.addWidget(self.btn_mode_klik)
        
        l_ur = QHBoxLayout()
        btn_undo = QPushButton("↩️ Undo")
        btn_undo.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        btn_undo.clicked.connect(self.undo)
        btn_redo = QPushButton("↪️ Redo")
        btn_redo.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        btn_redo.clicked.connect(self.redo)
        btn_hapus = QPushButton("🗑️ Clear")
        btn_hapus.setStyleSheet("background-color: #AA0000; color: white; padding: 6px; border-radius: 5px;")
        btn_hapus.clicked.connect(self.hapus_semua)
        
        l_ur.addWidget(btn_undo)
        l_ur.addWidget(btn_redo)
        l_ur.addWidget(btn_hapus)
        l_point.addLayout(l_ur)
        
        lbl_hint2 = QLabel("Klik Kiri: Tambah | Klik Kanan: Hapus Titik")
        lbl_hint2.setStyleSheet("color: #888888; font-size: 10px; font-style: italic;")
        l_point.addWidget(lbl_hint2)
        
        self.chk_auto_calc = QCheckBox("⚡ Auto-Calculate saat pasangan lengkap")
        self.chk_auto_calc.setStyleSheet("color: #AAAAAA; font-size: 11px;")
        self.chk_auto_calc.setChecked(False)
        l_point.addWidget(self.chk_auto_calc)
        sidebar_layout.addWidget(f_point)

        # 3. EKSEKUSI
        f_exec = QFrame()
        f_exec.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 8px; }")
        l_exec = QVBoxLayout(f_exec)
        l_exec.setContentsMargins(10, 10, 10, 10)
        l_exec.addWidget(QLabel("3. EKSEKUSI A* (PAIRING)"))
        
        self.lbl_astar_log = QLabel("Siap")
        self.lbl_astar_log.setStyleSheet("color: #AAAAAA; font-size: 12px;")
        l_exec.addWidget(self.lbl_astar_log)
        
        self.btn_kalkulasi = QPushButton("🧠 Kalkulasi Semua Pasangan")
        self.btn_kalkulasi.setStyleSheet("background-color: #AA5500; color: white; padding: 10px; font-weight: bold; border-radius: 5px;")
        self.btn_kalkulasi.clicked.connect(self.kalkulasi_saja)
        l_exec.addWidget(self.btn_kalkulasi)
        
        self.btn_bangun = QPushButton("🛠️ Bangun Semua Rute")
        self.btn_bangun.setEnabled(False)
        self.btn_bangun.setStyleSheet("""
            QPushButton { background-color: #444444; color: white; padding: 10px; font-weight: bold; border-radius: 5px; }
            QPushButton:enabled { background-color: #00AA00; }
        """)
        self.btn_bangun.clicked.connect(self.bangun_saja)
        l_exec.addWidget(self.btn_bangun)
        
        # Tombol Undo/Redo Build Game
        l_game_ur = QHBoxLayout()
        self.btn_undo_build = QPushButton("↩️ Undo Build")
        self.btn_undo_build.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        self.btn_undo_build.setEnabled(False)
        self.btn_undo_build.clicked.connect(self.undo_build)
        
        self.btn_redo_build = QPushButton("↪️ Redo Build")
        self.btn_redo_build.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        self.btn_redo_build.setEnabled(False)
        self.btn_redo_build.clicked.connect(self.redo_build)
        
        l_game_ur.addWidget(self.btn_undo_build)
        l_game_ur.addWidget(self.btn_redo_build)
        l_exec.addLayout(l_game_ur)
        
        self.lbl_estimasi = QLabel("")
        self.lbl_estimasi.setStyleSheet("color: #AAAAAA; font-size: 11px; margin-top: 5px;")
        self.lbl_estimasi.setWordWrap(True)
        l_exec.addWidget(self.lbl_estimasi)
        sidebar_layout.addWidget(f_exec)

        # 4. MANAJEMEN STATE
        f_adv = QFrame()
        f_adv.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 8px; }")
        l_adv = QVBoxLayout(f_adv)
        l_adv.setContentsMargins(10, 10, 10, 10)
        l_adv.addWidget(QLabel("4. MANAJEMEN LANJUTAN"))
        
        l_sl = QHBoxLayout()
        btn_save = QPushButton("💾 Save State")
        btn_save.clicked.connect(self.simpan_ke_file)
        btn_save.setStyleSheet("background-color: #303b54; color: white; padding: 6px; border-radius: 5px;")
        btn_load = QPushButton("📂 Load State")
        btn_load.clicked.connect(self.muat_dari_file)
        btn_load.setStyleSheet("background-color: #303b54; color: white; padding: 6px; border-radius: 5px;")
        l_sl.addWidget(btn_save)
        l_sl.addWidget(btn_load)
        l_adv.addLayout(l_sl)
        
        btn_auto = QPushButton("⚡ Auto Suggestion Rute")
        btn_auto.setStyleSheet("background-color: #8800AA; color: white; padding: 8px; border-radius: 5px; font-weight: bold;")
        btn_auto.clicked.connect(self.auto_suggest_rute)
        l_adv.addWidget(btn_auto)
        
        btn_ai = QPushButton("🤖 Minta Analisis AI Phi-3")
        btn_ai.setStyleSheet("background-color: #FF00FF; color: white; padding: 8px; border-radius: 5px; font-weight: bold;")
        btn_ai.clicked.connect(self.minta_analisis_ai)
        l_adv.addWidget(btn_ai)
        
        sidebar_layout.addWidget(f_adv)

        # 5. BEAM NODE PLANNER
        f_beam = QFrame()
        f_beam.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 8px; }")
        l_beam = QVBoxLayout(f_beam)
        l_beam.setContentsMargins(10, 10, 10, 10)
        l_beam.addWidget(QLabel("5. BEAM NODE PLANNER"))
        
        self.lbl_beam_info = QLabel("Siap menganalisis jaringan daya.")
        self.lbl_beam_info.setStyleSheet("color: #AAAAAA; font-size: 11px;")
        self.lbl_beam_info.setWordWrap(True)
        l_beam.addWidget(self.lbl_beam_info)
        
        l_beam_mode = QHBoxLayout()
        self.btn_beam_tambah = QPushButton("➕ Tambah ke Existing")
        self.btn_beam_tambah.setStyleSheet("background-color: #006644; color: white; padding: 6px; border-radius: 5px; font-weight: bold;")
        self.btn_beam_tambah.clicked.connect(lambda checked, m='tambah': self.kalkulasi_beam(m))
        self.btn_beam_redesign = QPushButton("🔄 Redesign Penuh")
        self.btn_beam_redesign.setStyleSheet("background-color: #664400; color: white; padding: 6px; border-radius: 5px; font-weight: bold;")
        self.btn_beam_redesign.clicked.connect(lambda checked, m='redesign': self.kalkulasi_beam(m))
        l_beam_mode.addWidget(self.btn_beam_tambah)
        l_beam_mode.addWidget(self.btn_beam_redesign)
        l_beam.addLayout(l_beam_mode)
        
        l_beam_putaran = QHBoxLayout()
        self.btn_beam_putaran = QPushButton("🔁 Putaran (Optimasi Lebih Lanjut)")
        self.btn_beam_putaran.setStyleSheet("background-color: #8800AA; color: white; padding: 6px; border-radius: 5px; font-weight: bold;")
        self.btn_beam_putaran.clicked.connect(self.kalkulasi_beam_putaran)
        self.btn_beam_undo = QPushButton("↩️")
        self.btn_beam_undo.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        self.btn_beam_undo.setFixedWidth(40)
        self.btn_beam_undo.clicked.connect(self.beam_undo)
        self.btn_beam_redo = QPushButton("↪️")
        self.btn_beam_redo.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        self.btn_beam_redo.setFixedWidth(40)
        self.btn_beam_redo.clicked.connect(self.beam_redo)
        l_beam_putaran.addWidget(self.btn_beam_putaran)
        l_beam_putaran.addWidget(self.btn_beam_undo)
        l_beam_putaran.addWidget(self.btn_beam_redo)
        l_beam.addLayout(l_beam_putaran)
        
        l_beam_act = QHBoxLayout()
        self.btn_beam_clear = QPushButton("🗑️ Clear Plan")
        self.btn_beam_clear.setStyleSheet("background-color: #555555; color: white; padding: 6px; border-radius: 5px;")
        self.btn_beam_clear.clicked.connect(self.clear_beam_plan)
        self.btn_beam_bangun = QPushButton("🛠️ Bangun Beam")
        self.btn_beam_bangun.setEnabled(False)
        self.btn_beam_bangun.setStyleSheet("""
            QPushButton { background-color: #444444; color: white; padding: 6px; border-radius: 5px; font-weight: bold; }
            QPushButton:enabled { background-color: #00AA00; }
        """)
        self.btn_beam_bangun.clicked.connect(self.bangun_beam_nodes)
        l_beam_act.addWidget(self.btn_beam_clear)
        l_beam_act.addWidget(self.btn_beam_bangun)
        l_beam.addLayout(l_beam_act)
        
        sidebar_layout.addWidget(f_beam)
        sidebar_layout.addStretch()

        main_layout.addWidget(self.sidebar_scroll)

        # ---------------- TENGAH (PETA VISUAL WIDGET) ----------------
        self.peta_widget = PetaVisualWidget(self)
        main_layout.addWidget(self.peta_widget, stretch=1)

        # ---------------- KANAN (TABS) ----------------
        panel_kanan = QFrame()
        panel_kanan.setMinimumWidth(300)
        panel_kanan.setMaximumWidth(350)
        panel_kanan.setStyleSheet("background-color: #0b0f19;")
        kanan_layout = QVBoxLayout(panel_kanan)
        kanan_layout.setContentsMargins(10, 10, 10, 10)

        self.tabs_kanan = QTabWidget()
        self.tabs_kanan.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #1a2235; background: #121826; }
            QTabBar::tab { background: #1a2235; color: white; padding: 8px; border-radius: 4px; margin: 2px; }
            QTabBar::tab:selected { background: #0066CC; font-weight: bold; }
        """)
        kanan_layout.addWidget(self.tabs_kanan)

        # TAB 1: DAFTAR UNIT
        tab_unit = QWidget()
        t_unit_layout = QVBoxLayout(tab_unit)
        t_unit_layout.setContentsMargins(10,10,10,10)
        
        grid_kat = QGridLayout()
        grid_kat.setSpacing(4)
        self.menu_buttons = {}
        tabs_c = [
            ("plasma_bore", "Plasma"), ("large_plasma_bore", "Lg.Plasma"),
            ("core_bastion", "Core"), ("beam_node", "Beam Node"),
            ("turbine_condenser", "Turbine"), ("silicon_furnace", "Furnace"),
            ("cliff_crusher", "Cliff"), ("electrolyzer", "Electro"),
            ("oxidation_chamber", "Oxidation"), ("surge_crucible", "Surge")
        ]
        for idx, (key, text) in enumerate(tabs_c):
            btn = QPushButton(text)
            btn.setMinimumHeight(26)
            btn.setStyleSheet("font-size: 11px;")
            btn.clicked.connect(lambda checked, k=key: self.pilih_kategori(k))
            grid_kat.addWidget(btn, idx // 2, idx % 2)
            self.menu_buttons[key] = btn
        t_unit_layout.addLayout(grid_kat)
        
        self.lbl_main_title = QLabel("Plasma Bore")
        self.lbl_main_title.setStyleSheet("font-weight: bold; color: white; font-size: 16px; margin-top: 10px;")
        t_unit_layout.addWidget(self.lbl_main_title)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("QScrollArea { border: none; background-color: #121826; }")
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(Qt.AlignTop)
        self.scroll_area.setWidget(self.scroll_content)
        t_unit_layout.addWidget(self.scroll_area)
        self.tabs_kanan.addTab(tab_unit, "Pencarian Unit")

        # TAB 2: PATH COMPARISON
        tab_komp = QWidget()
        t_komp_layout = QVBoxLayout(tab_komp)
        t_komp_layout.setContentsMargins(10,10,10,10)
        
        btn_simpan_rute = QPushButton("Simpan Rute ke Komparasi")
        btn_simpan_rute.setStyleSheet("background-color: #00AA00; color: white; padding: 10px; font-weight: bold; border-radius: 4px;")
        btn_simpan_rute.clicked.connect(self.simpan_ke_komparasi)
        t_komp_layout.addWidget(btn_simpan_rute)
        
        self.scroll_komp = QScrollArea()
        self.scroll_komp.setWidgetResizable(True)
        self.scroll_komp.setStyleSheet("border: none; background-color: #121826;")
        self.scroll_komp_content = QWidget()
        self.scroll_komp_layout = QVBoxLayout(self.scroll_komp_content)
        self.scroll_komp_layout.setAlignment(Qt.AlignTop)
        self.scroll_komp.setWidget(self.scroll_komp_content)
        t_komp_layout.addWidget(self.scroll_komp)
        self.tabs_kanan.addTab(tab_komp, "Komparasi Rute")

        main_layout.addWidget(panel_kanan)
        self.pilih_kategori("plasma_bore")

    # ============================
    # BEAM NODE PLANNER ALGORITHM
    # ============================
    def kalkulasi_beam(self, mode='tambah'):
        """Kalkulasi Beam Node menggunakan MST (networkx)."""
        if not self.map_env.is_ready():
            self.lbl_beam_info.setText("⚠️ Peta belum disinkronisasi!")
            self.lbl_beam_info.setStyleSheet("color: #FF4444; font-size: 11px; font-weight: bold;")
            return
        planner = BeamPlanner(self.map_env)
        new_beams, connections, info = planner.calculate(mode)
        if new_beams is None:
            self.lbl_beam_info.setText(info)
            self.lbl_beam_info.setStyleSheet("color: #FF4444; font-size: 11px; font-weight: bold;")
        else:
            self.beam_plan = new_beams
            self.beam_connections = connections
            self.lbl_beam_info.setText(info)
            self.lbl_beam_info.setStyleSheet("color: #00E5FF; font-size: 11px; font-weight: bold;")
            self.btn_beam_bangun.setEnabled(len(new_beams) > 0)
            
            # Simpan state ke history awal
            self.beam_history = [(self.beam_plan, self.beam_connections, info)]
            self.beam_history_index = 0
            
        self.peta_widget.render_peta()
        
    def kalkulasi_beam_putaran(self):
        if not self.beam_plan or self.beam_history_index < 0:
            QMessageBox.warning(self, "Belum Ada Kalkulasi", "Harap lakukan Tambah/Redesign terlebih dahulu sebelum memutar!")
            return
            
        current_best_count = len(self.beam_plan)
        planner = BeamPlanner(self.map_env)
        
        self.lbl_beam_info.setText(f"Mencari rute yang lebih hemat dari {current_best_count} node...")
        QApplication.processEvents()
        
        # Eksekusi mode iterasi
        new_beams, connections, info = planner.calculate('iterasi', max_nodes=current_best_count)
        if new_beams is not None:
            self.beam_plan = new_beams
            self.beam_connections = connections
            self.lbl_beam_info.setText(info)
            self.lbl_beam_info.setStyleSheet("color: #00FF00; font-size: 11px; font-weight: bold;")
            
            # Potong history masa depan jika sedang di tengah undo
            self.beam_history = self.beam_history[:self.beam_history_index + 1]
            self.beam_history.append((self.beam_plan, self.beam_connections, info))
            self.beam_history_index += 1
        else:
            self.lbl_beam_info.setText(info) # Biasa berupa info gagal/mentok
            self.lbl_beam_info.setStyleSheet("color: #FFAA00; font-size: 11px; font-weight: bold;")
            
        self.peta_widget.render_peta()

    def beam_undo(self):
        if self.beam_history_index > 0:
            self.beam_history_index -= 1
            state = self.beam_history[self.beam_history_index]
            self.beam_plan, self.beam_connections, info = state
            self.lbl_beam_info.setText(f"Undo: {info}")
            self.btn_beam_bangun.setEnabled(len(self.beam_plan) > 0)
            self.peta_widget.render_peta()
            
    def beam_redo(self):
        if self.beam_history_index < len(self.beam_history) - 1:
            self.beam_history_index += 1
            state = self.beam_history[self.beam_history_index]
            self.beam_plan, self.beam_connections, info = state
            self.lbl_beam_info.setText(f"Redo: {info}")
            self.btn_beam_bangun.setEnabled(len(self.beam_plan) > 0)
            self.peta_widget.render_peta()
    
    def clear_beam_plan(self):
        self.beam_plan = []
        self.beam_connections = []
        self.beam_history = []
        self.beam_history_index = -1
        self.lbl_beam_info.setText("Siap menganalisis jaringan daya.")
        self.lbl_beam_info.setStyleSheet("color: #AAAAAA; font-size: 11px;")
        self.btn_beam_bangun.setEnabled(False)
        self.peta_widget.render_peta()
    
    def bangun_beam_nodes(self):
        if not self.beam_plan or not self.mod_terhubung:
            return
        jawab = QMessageBox.question(self, "Konfirmasi",
            f"Bangun {len(self.beam_plan)} Beam Node baru?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if jawab != QMessageBox.Yes:
            return
        data_parts = [f"{bx},{by}" for bx, by in self.beam_plan]
        pesan = f"BUILD_BEAM|{';'.join(data_parts)}"
        if self.socket_worker.send_message(pesan):
            self.lbl_beam_info.setText(f"✅ {len(self.beam_plan)} Beam Node dikirim ke game!")
            self.lbl_beam_info.setStyleSheet("color: #00FF00; font-size: 11px; font-weight: bold;")
            self.btn_beam_bangun.setEnabled(False)
        else:
            self.lbl_beam_info.setText("❌ Gagal mengirim ke game.")
            self.lbl_beam_info.setStyleSheet("color: #FF4444; font-size: 11px; font-weight: bold;")

    def simpan_ke_komparasi(self):
        if not self.rute_terakhir:
            QMessageBox.warning(self, "Gagal", "Tidak ada rute yang dihitung.")
            return
        nama = f"Rute #{len(self.saved_paths) + 1} - Panjang: {len(self.rute_terakhir)} Duct"
        data = {
            'nama': nama,
            'klik': list(self.titik_klik),
            'rute': list(self.rute_terakhir)
        }
        self.saved_paths.append(data)
        self.refresh_komparasi_ui()

    def muat_komparasi(self, index):
        data = self.saved_paths[index]
        self.simpan_state_history()
        self.titik_klik = list(data['klik'])
        self.rute_terakhir = list(data['rute'])
        self.update_waypoint_ui()
        self.peta_widget.render_peta()
        self.lbl_astar_log.setText(f"Memuat Komparasi: {data['nama']}")
        self.btn_bangun.setEnabled(True)

    def refresh_komparasi_ui(self):
        for i in reversed(range(self.scroll_komp_layout.count())): 
            widget = self.scroll_komp_layout.itemAt(i).widget()
            if widget is not None: widget.deleteLater()
        for i, data in enumerate(self.saved_paths):
            frame = QFrame()
            frame.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 6px; margin-bottom: 5px; }")
            layout = QVBoxLayout(frame)
            lbl = QLabel(f"{data['nama']} | Jml Pasangan: {len(data['klik'])//2}")
            lbl.setStyleSheet("color: white; font-weight: bold; font-size: 12px;")
            layout.addWidget(lbl)
            btn = QPushButton("👁️ Tampilkan Ulang")
            btn.setStyleSheet("background-color: #0066CC; color: white; padding: 5px; border-radius: 4px;")
            btn.clicked.connect(lambda checked, idx=i: self.muat_komparasi(idx))
            layout.addWidget(btn)
            self.scroll_komp_layout.addWidget(frame)

    def request_sync_all(self):
        if self.mod_terhubung:
            self.btn_sync.setEnabled(False)
            self.btn_sync.setText("⏳ SINKRONISASI...")
            self.map_scan_done = False
            self.bangunan_scan_done = False
            self.socket_worker.send_message("SCAN_SEKARANG")
            self.socket_worker.send_message("SCAN_MAP")

    # === KALKULASI: LogisticsOptimizer QThread (Anytime Algorithm) ===
    def kalkulasi_saja(self):
        if not self.map_env.is_ready():
            self.lbl_astar_log.setText("Peta belum disinkronisasi!")
            return
        if len(self.titik_klik) < 2:
            self.lbl_astar_log.setText("Buat minimal 1 pasangan titik (1A & 1B)!")
            self.lbl_astar_log.setStyleSheet("color: #FF4444; font-weight: bold;")
            return
        if len(self.titik_klik) % 2 != 0:
            self.lbl_astar_log.setText("Titik ganjil. Pasangan belum lengkap!")
            self.lbl_astar_log.setStyleSheet("color: #FFAA00; font-weight: bold;")
            return

        self.simpan_state_history()
        self.btn_kalkulasi.setEnabled(False)
        self.btn_kalkulasi.setText("⏳ Kalkulasi...")
        self.btn_bangun.setEnabled(False)
        self.lbl_astar_log.setText("Phase 1: Mencari solusi awal...")
        self.lbl_astar_log.setStyleSheet("color: #AAAAAA; font-weight: bold;")

        # Hentikan optimizer sebelumnya jika masih berjalan
        if self.optimizer_worker and self.optimizer_worker.isRunning():
            self.optimizer_worker.stop()

        pairs = []
        for i in range(0, len(self.titik_klik) - 1, 2):
            pairs.append((self.titik_klik[i], self.titik_klik[i + 1]))

        self.optimizer_worker = LogisticsOptimizer(self.map_env, pairs)
        self.optimizer_worker.initial_solution.connect(self._on_initial_solution)
        self.optimizer_worker.improved_solution.connect(self._on_improved_solution)
        self.optimizer_worker.optimization_done.connect(self._on_optimization_done)
        self.optimizer_worker.progress_update.connect(self._on_optimizer_progress)
        self.optimizer_worker.start()

    def _on_initial_solution(self, instructions, score):
        """Phase 1 selesai: tampilkan solusi kasar."""
        self.rute_terakhir = instructions
        self.lbl_astar_log.setText(f"Phase 1: {len(instructions)} duct (skor={score:.0f}). Mengoptimasi...")
        self.lbl_astar_log.setStyleSheet("color: #FFFF00; font-weight: bold;")
        self.peta_widget.render_peta()

    def _on_improved_solution(self, instructions, iteration, score):
        """Phase 2: solusi lebih baik ditemukan, update real-time."""
        self.rute_terakhir = instructions
        self.lbl_astar_log.setText(f"Iterasi {iteration}: {len(instructions)} duct (skor={score:.0f})")
        self.lbl_astar_log.setStyleSheet("color: #00CCFF; font-weight: bold;")
        self.peta_widget.render_peta()

    def _on_optimization_done(self, instructions):
        """Kalkulasi selesai (konvergen atau max iterasi)."""
        self.rute_terakhir = instructions
        jml_pairs = len(self.titik_klik) // 2
        if instructions:
            self.lbl_astar_log.setText(f"✅ Rute Final ({jml_pairs} Pasangan): {len(instructions)} Duct")
            self.lbl_astar_log.setStyleSheet("color: #00FF00; font-weight: bold;")
            self.btn_bangun.setEnabled(True)
            jml_duct = sum(1 for r in instructions if ',D,' in r)
            jml_bridge = sum(1 for r in instructions if ',B,' in r)
            self.lbl_estimasi.setText(
                f"📦 Duct: {jml_duct} | Bridge: {jml_bridge}\n"
                f"💎 Total Beryllium: {jml_duct + jml_bridge}")
            self.lbl_estimasi.setStyleSheet("color: #00E5FF; font-size: 11px; font-weight: bold; margin-top: 5px;")
        else:
            self.lbl_astar_log.setText("Rute Buntu / Koordinat Salah!")
            self.lbl_astar_log.setStyleSheet("color: #FF4444; font-weight: bold;")
            self.lbl_estimasi.setText("")
        self.btn_kalkulasi.setEnabled(True)
        self.btn_kalkulasi.setText("🧠 Kalkulasi Semua Pasangan")
        self.peta_widget.render_peta()

    def _on_optimizer_progress(self, msg):
        """Update status dari optimizer thread."""
        self.lbl_astar_log.setText(msg)

    def bangun_saja(self):
        if self.mod_terhubung and len(self.rute_terakhir) > 0:
            jml_d = sum(1 for r in self.rute_terakhir if ',D,' in r)
            jml_b = sum(1 for r in self.rute_terakhir if ',B,' in r)
            jawab = QMessageBox.question(self, "Konfirmasi Build",
                f"Bangun {jml_d} Duct + {jml_b} Bridge ke game?\n"
                f"Pastikan karakter berada di dekat area build.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if jawab != QMessageBox.Yes: return
            rute_str = ";".join(self.rute_terakhir)
            pesan = f"BUILD_PATH|{rute_str}"
            if self.socket_worker.send_message(pesan):
                self.lbl_astar_log.setText(f"Berhasil mengantre {len(self.rute_terakhir)} Duct!")
                self.lbl_astar_log.setStyleSheet("color: #00FFFF;")
                self.btn_bangun.setEnabled(False)
                
                # Simpan ke riwayat build untuk fitur Undo
                self.build_history.append(list(self.rute_terakhir))
                self.redo_build_history.clear()
                self.btn_undo_build.setEnabled(True)
                self.btn_redo_build.setEnabled(False)
            else:
                self.lbl_astar_log.setText("Gagal mengirim perintah.")

    def undo_build(self):
        """Menghapus duct terakhir yang baru saja dibangun di game."""
        if not self.build_history: return
        last_build = self.build_history.pop()
        self.redo_build_history.append(last_build)
        
        # Ekstrak koordinat x,y dari instruksi "x,y,D,rot"
        coords = [",".join(p.split(",")[:2]) for p in last_build]
        pesan = f"BREAK_PATH|{';'.join(coords)}"
        
        if self.socket_worker.send_message(pesan):
            self.lbl_astar_log.setText(f"Undo: Menghapus {len(coords)} blok di game.")
            self.btn_undo_build.setEnabled(len(self.build_history) > 0)
            self.btn_redo_build.setEnabled(True)

    def redo_build(self):
        """Membangun kembali duct yang baru saja di-undo."""
        if not self.redo_build_history: return
        last_undo = self.redo_build_history.pop()
        self.build_history.append(last_undo)
        
        pesan = f"BUILD_PATH|{';'.join(last_undo)}"
        if self.socket_worker.send_message(pesan):
            self.lbl_astar_log.setText(f"Redo: Membangun kembali {len(last_undo)} duct.")
            self.btn_redo_build.setEnabled(len(self.redo_build_history) > 0)
            self.btn_undo_build.setEnabled(True)

    def start_adb(self):
        import threading
        self.btn_adb.setEnabled(False)
        self.btn_adb.setText("Menjalankan ADB...")
        def run_adb():
            subprocess.run(["adb", "reverse", "tcp:5050", "tcp:5050"], capture_output=True)
            self.adb_selesai = True
        threading.Thread(target=run_adb, daemon=True).start()

    def pilih_kategori(self, kategori):
        self.kategori_terpilih = kategori
        for key, btn in self.menu_buttons.items():
            if key == kategori: btn.setStyleSheet("background-color: #0066CC; color: white;")
            else: btn.setStyleSheet("background-color: #1a2235; color: white;")
        self.cache_tampilan = "" 
        self.refresh_list_data()

    def update_gui_loop(self):
        if getattr(self, 'adb_selesai', False):
            self.adb_selesai = False
            self.btn_adb.setEnabled(True)
            self.btn_adb.setText("ADB Bridge Aktif")

        if self.mod_terhubung:
            self.lbl_status.setText("Status: Terhubung ✅")
            self.lbl_status.setStyleSheet("color: #00FF00; font-weight: bold;")
        else:
            status_sock = getattr(self, '_socket_status', 'Terputus')
            self.lbl_status.setText(f"Status: {status_sock}")
            self.lbl_status.setStyleSheet("color: #FF4444; font-weight: bold;")

        if self.map_scan_done and self.bangunan_scan_done:
            self.btn_sync.setEnabled(True)
            self.btn_sync.setText("🔄 Sinkronisasi")
            self.map_scan_done = False
            self.bangunan_scan_done = False
            if self.rute_terakhir:
                self.rute_terakhir.clear()
                self.lbl_astar_log.setText("⚠️ Map Berubah. Rute direset, mohon kalkulasi ulang.")
                self.lbl_astar_log.setStyleSheet("color: #FFAA00; font-weight: bold;")
                self.btn_bangun.setEnabled(False)
            self.peta_widget.render_peta()

        # Cek apakah ada hasil AI dari background thread yang perlu diproses
        self._check_ai_result()

        self.refresh_list_data()

    def refresh_list_data(self):
        data_kategori = self.map_env.game_data[self.kategori_terpilih]
        current_state = str(data_kategori['lokasi']) + self.kategori_terpilih
        if getattr(self, "cache_tampilan", "") == current_state: return
        self.cache_tampilan = current_state

        for i in reversed(range(self.scroll_layout.count())): 
            widget = self.scroll_layout.itemAt(i).widget()
            if widget is not None: widget.deleteLater()

        for i, loc in enumerate(data_kategori['lokasi']):
            frame = QFrame()
            frame.setStyleSheet("QFrame { background-color: #1a2235; border-radius: 6px; margin-bottom: 5px; }")
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(10, 10, 10, 10)
            lbl = QLabel(f"Unit {i + 1} | [{loc[0]}, {loc[1]}]")
            lbl.setStyleSheet("color: white; font-family: Courier; font-size: 12px; font-weight: bold; border: none;")
            layout.addWidget(lbl)
            btn_awal = QPushButton("📍 Tambahkan ke Peta")
            btn_awal.setStyleSheet("background-color: #005555; color: white; padding: 5px; border-radius: 4px; font-weight: bold;")
            btn_awal.clicked.connect(lambda checked, c=(loc[0], loc[1]): self.tambah_titik(c))
            layout.addWidget(btn_awal)
            self.scroll_layout.addWidget(frame)

    def closeEvent(self, event):
        """Bersihkan thread saat window ditutup."""
        if self.optimizer_worker and self.optimizer_worker.isRunning():
            self.optimizer_worker.stop()
        self.socket_worker.stop()
        super().closeEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = DashboardOtak()
    window.show()
    sys.exit(app.exec_())