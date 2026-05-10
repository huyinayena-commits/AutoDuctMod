import urllib.request
import json

# Konfigurasi IP HP Anda
HP_IP = "192.168.1.3"
PORT = "11434"
URL = f"http://{HP_IP}:{PORT}/api/chat"

# Prompt percobaan untuk mengetes kemampuan logika dasar Phi-3
data = {
    "model": "phi3",
    "messages": [
        {"role": "system", "content": "Anda adalah asisten perencana logistik Mindustry. Jawab dengan sangat singkat."},
        {"role": "user", "content": "Pabrik Silicon Smelter butuh Pasir dan Batu Bara. Di koordinat A ada tambang Pasir, di koordinat B ada tambang Tembaga, di koordinat C ada tambang Batu Bara. Tambang mana saja yang harus saya hubungkan ke pabrik?"}
    ],
    "temperature": 0.1,
    "stream": False
}

req = urllib.request.Request(URL, data=json.dumps(data).encode("utf-8"), headers={"Content-Type": "application/json"})

print(f"Mengirim permintaan ke HP ({HP_IP})...\nMenunggu AI berpikir...")
try:
    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.loads(response.read().decode())
        jawaban = result['message']['content']
        print("\n✅ RESPON DARI HP (PHI-3):")
        print("-" * 40)
        print(jawaban)
        print("-" * 40)
except Exception as e:
    print(f"\n❌ GAGAL MENGHUBUNGI HP: {e}")
    print("Pastikan llama-server sudah berjalan di Termux dan HP tidak dalam mode sleep.")
