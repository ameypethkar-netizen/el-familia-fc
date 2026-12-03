"""Check a saved opponent scouting file against the checksum safa_opponent_snippet.js returned.
Usage: python3 check_safa_opponent.py safa_opponents/<team id>.json <checksum>"""
import json, sys

path, want = sys.argv[1], int(sys.argv[2])
text = open(path, encoding="utf-8").read().strip()
data = json.loads(text)
h = 0
units = text.encode("utf-16-le")
for i in range(0, len(units), 2):          # same as the JS hash over UTF-16 code units
    h = (h * 31 + int.from_bytes(units[i:i + 2], "little")) & 0xFFFFFFFF
rows = sum(len(t["rows"]) for m in data["matches"] for t in m["teams"])
print(f"{data['team']}: {len(data['matches'])} matches, {rows} player lines, checksum {h}")
print("OK" if h == want else f"MISMATCH (expected {want})")
sys.exit(0 if h == want else 1)
