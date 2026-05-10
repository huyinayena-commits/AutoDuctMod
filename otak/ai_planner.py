import json
import urllib.request

class AIPlanner:
    def __init__(self, map_env, hp_ip="192.168.1.3", port="11434"):
        self.map_env = map_env
        self.ai_url = f"http://{hp_ip}:{port}/api/chat"

    def build_prompt_context(self):
        gd = self.map_env.game_data

        sources = []
        for b_type in ["plasma_bore", "large_plasma_bore"]:
            for loc in gd.get(b_type, {}).get("lokasi", []):
                sources.append({"type": b_type, "x": loc[0], "y": loc[1]})

        sinks = []
        for b_type in ["core_bastion", "silicon_furnace", "oxidation_chamber", "surge_crucible", "electrolyzer"]:
            for loc in gd.get(b_type, {}).get("lokasi", []):
                sinks.append({"type": b_type, "x": loc[0], "y": loc[1]})

        context = {
            "sources": sources,
            "sinks": sinks
        }

        prompt = (
            "Anda adalah AI perencana logistik Mindustry.\n"
            f"DATA SOURCES (tambang resource): {json.dumps(sources)}\n"
            f"DATA SINKS (pabrik yang butuh resource): {json.dumps(sinks)}\n\n"
            "TUGAS: Pilih pasangan source -> sink yang optimal.\n"
            "ATURAN PENTING:\n"
            "1. Gunakan KOORDINAT PERSIS dari data di atas. JANGAN membuat koordinat baru.\n"
            "2. Setiap source hanya boleh terhubung ke SATU sink.\n"
            "3. Prioritaskan jarak terdekat (Euclidean distance).\n\n"
            "CONTOH OUTPUT (pakai koordinat dari data):\n"
            "{\n"
            "  \"reasoning\": \"Plasma Bore di [10,20] ke Core Bastion di [15,25] karena paling dekat.\",\n"
            "  \"pairs\": [\n"
            "    {\"source\": [10, 20], \"target\": [15, 25]},\n"
            "    {\"source\": [30, 40], \"target\": [35, 45]}\n"
            "  ]\n"
            "}\n\n"
            "PENTING: JANGAN ubah format. Gunakan ONLY koordinat dari data di atas."
        )
        return prompt

    def request_plan(self):
        prompt = self.build_prompt_context()
        data = {
            "model": "phi3",
            "messages": [
                {"role": "system", "content": "You are an expert logistics AI for Mindustry. You strictly follow instructions and only return JSON."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "stream": False
        }

        req = urllib.request.Request(self.ai_url, data=json.dumps(data).encode("utf-8"), headers={"Content-Type": "application/json"})
        content = None
        try:
            with urllib.request.urlopen(req) as response:
                result = json.loads(response.read().decode())
                content = result['message']['content']

                print(f"[AI-Debug] Raw response:\n{content[:500]}...")

                content = content.strip()
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]

                parsed_json = json.loads(content.strip())
                return parsed_json
        except Exception as e:
            return {"error": str(e), "raw": content if content else None}
