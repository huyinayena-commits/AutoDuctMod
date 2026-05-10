import json
import urllib.request
from map_env import UKURAN_BANGUNAN

class AIPlanner:
    def __init__(self, map_env, hp_ip="192.168.1.3", port="11434"):
        self.map_env = map_env
        import os
        self.api_key = os.environ.get("OPENROUTER_API_KEY", "")
        if not self.api_key:
            print("[Warning] OPENROUTER_API_KEY not set in environment!")
        self.openrouter_url = "https://openrouter.ai/api/v1/chat/completions"

    def build_prompt_context(self):
        gd = self.map_env.game_data
        from map_env import KATEGORI_SOURCES, KATEGORI_SINKS

        sources = []
        for b_type in KATEGORI_SOURCES:
            size = UKURAN_BANGUNAN.get(b_type, 2)
            for loc in gd.get(b_type, {}).get("lokasi", []):
                sources.append({"type": b_type, "x": loc[0], "y": loc[1], "size": size})

        sinks = []
        for b_type in KATEGORI_SINKS:
            size = UKURAN_BANGUNAN.get(b_type, 3)
            for loc in gd.get(b_type, {}).get("lokasi", []):
                sinks.append({"type": b_type, "x": loc[0], "y": loc[1], "size": size})

        sources_count = len(sources)
        def calc_connection_point(x, y, size, direction):
            half = (size - 1) // 2
            offset = half + 1
            if direction == 'N':
                return (x, y + offset)
            elif direction == 'S':
                return (x, y - offset)
            elif direction == 'E':
                return (x + offset, y)
            elif direction == 'W':
                return (x - offset, y)
            return (x, y)

        connection_info = "\n".join([
            f"Building at ({s['x']},{s['y']}) size={s['size']}: N={calc_connection_point(s['x'],s['y'],s['size'],'N')}, S={calc_connection_point(s['x'],s['y'],s['size'],'S')}, E={calc_connection_point(s['x'],s['y'],s['size'],'E')}, W={calc_connection_point(s['x'],s['y'],s['size'],'W')}"
            for s in sources[:5]
        ]) + (" ... " if len(sources) > 5 else "")

        prompt = (
            f"You are a Mindustry logistics planner. Connect all sources to nearest sinks.\n"
            f"IMPORTANT: Each building has a SIZE indicating its area (size=2 means 2x2, size=3 means 3x3).\n"
            f"IMPORTANT: Output CONNECTION POINTS (1 tile outside the building boundary), not center!\n"
            f"For building at (x,y) with size S:\n"
            f"  - half = (S - 1) // 2\n"
            f"  - offset = half + 1  (THIS IS THE OUTSIDE TILE)\n"
            f"  - North: (x, y + offset), South: (x, y - offset)\n"
            f"  - East: (x + offset, y), West: (x - offset, y)\n"
            f"Example: size=2 at (10,10) -> half=0, offset=1 -> East=(11,10), North=(10,11)\n"
            f"\nNumber of sources: {sources_count}\n"
            f"Sources: {json.dumps(sources)}\n"
            f"Sinks: {json.dumps(sinks)}\n\n"
            f"RULES:\n"
            f"1. Output EXACTLY {sources_count} pairs.\n"
            "2. Use ONLY coordinates from data above.\n"
            "3. Output CONNECTION POINTS (1 tile outside), not center points.\n"
            "4. Do NOT add comments.\n\n"
            "OUTPUT ONLY JSON:\n"
            "{\"reasoning\": \"short\", \"pairs\": [{\"source\": [x,y], \"target\": [x,y]}, ...]}\n"
        )
        return prompt

    def request_plan(self):
        prompt = self.build_prompt_context()
        gd = self.map_env.game_data
        sources_count = len([loc for b in ["plasma_bore", "large_plasma_bore"] for loc in gd.get(b, {}).get("lokasi", [])])
        print(f"[AI-Info] Sources terdeteksi: {sources_count}")

        data = {
            "model": "openai/gpt-4o-mini",
            "messages": [
                {"role": "system", "content": "You are a JSON-only assistant. Always output valid JSON."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1
        }

        req = urllib.request.Request(
            self.openrouter_url,
            data=json.dumps(data).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "HTTP-Referer": "https://github.com",
                "X-Title": "MindustryAI"
            }
        )

        content = None
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode())
                content = result['choices'][0]['message']['content']

                print(f"[AI-Debug] Raw response:\n{content[:500]}...")

                content = content.strip()
                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]

                import re
                content = re.sub(r'//.*', '', content)

                parsed_json = json.loads(content.strip())
                return parsed_json
        except Exception as e:
            return {"error": str(e), "raw": content if content else None}
