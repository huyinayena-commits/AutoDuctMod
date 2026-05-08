"""
SocketWorker: QThread + pyqtSignal untuk komunikasi socket dengan mod Mindustry.
Menggantikan threading.Thread biasa agar thread-safe dengan Qt event loop.
"""
import socket
import json
import time

from PyQt5.QtCore import QThread, pyqtSignal


class SocketWorker(QThread):
    """Worker thread untuk mengelola koneksi socket ke mod Mindustry."""

    # --- Signals ke Main Thread ---
    connection_changed = pyqtSignal(bool)       # True = terhubung, False = terputus
    status_changed = pyqtSignal(str)            # Pesan status untuk UI
    player_updated = pyqtSignal(dict)           # Data pemain {x, y, hp, ...}
    buildings_received = pyqtSignal(dict)       # Data radar_map (semua bangunan)
    map_started = pyqtSignal(int, int)          # (width, height) saat map_start
    map_chunk_received = pyqtSignal(int, str)   # (y, data_string) per chunk
    map_completed = pyqtSignal()                # Sinyal map selesai
    area_scan_received = pyqtSignal(dict)       # Data area_scan (tile+bangunan sekitar pemain)

    def __init__(self, port=5050, parent=None):
        super().__init__(parent)
        self.port = port
        self.running = True
        self._connection = None
        self._map_height = 0

    def run(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('0.0.0.0', self.port))
        server.listen(1)
        server.settimeout(2.0)  # Agar bisa di-stop dengan bersih
        reconnect_count = 0

        while self.running:
            try:
                reconnect_count += 1
                self.status_changed.emit(f"Menunggu koneksi... (#{reconnect_count})")

                # Accept dengan timeout agar thread bisa di-stop
                try:
                    conn, addr = server.accept()
                except socket.timeout:
                    continue

                self._connection = conn
                self.connection_changed.emit(True)
                reconnect_count = 0
                self.status_changed.emit("Terhubung")
                stream = conn.makefile('r')

                while self.running:
                    data = stream.readline()
                    if not data:
                        break
                    teks = data.strip()
                    if not teks.startswith("{"):
                        continue
                    try:
                        parsed = json.loads(teks)
                        self._dispatch(parsed)
                    except (json.JSONDecodeError, Exception):
                        pass

                self.connection_changed.emit(False)
                self.status_changed.emit("Terputus, menunggu reconnect...")
                self._connection = None
                try:
                    conn.close()
                except Exception:
                    pass
                time.sleep(2)
            except Exception:
                self.connection_changed.emit(False)
                self.status_changed.emit("Error, retry...")
                self._connection = None
                time.sleep(2)

        try:
            server.close()
        except Exception:
            pass

    def _dispatch(self, parsed):
        """Distribusikan data JSON yang diterima ke signal yang tepat."""
        tipe = parsed.get('tipe')
        if tipe == 'status_pemain':
            self.player_updated.emit(parsed)
        elif tipe == 'radar_map':
            self.buildings_received.emit(parsed)
        elif tipe == 'map_start':
            self._map_height = parsed.get('height', 0)
            self.map_started.emit(parsed['width'], parsed['height'])
        elif tipe == 'map_chunk':
            y = parsed['y']
            self.map_chunk_received.emit(y, parsed['data'])
            if y == self._map_height - 1:
                self.map_completed.emit()
        elif tipe == 'area_scan':
            self.area_scan_received.emit(parsed)

    def send_message(self, message):
        """Kirim pesan ke mod (dipanggil dari Main Thread)."""
        if self._connection:
            try:
                if not message.endswith('\n'):
                    message += '\n'
                self._connection.sendall(message.encode('utf-8'))
                return True
            except Exception:
                return False
        return False

    def stop(self):
        """Hentikan worker dengan bersih."""
        self.running = False
        self.wait(5000)
