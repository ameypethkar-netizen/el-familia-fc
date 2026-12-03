"""Check a saved safa_stats.json against the checksum safa_stats_snippet.js printed in the browser.

Usage: python3 check_safa_stats.py safa_stats.json <checksum>   (exits non-zero and prints MISMATCH on a bad copy)
"""
import json, sys

text = open(sys.argv[1]).read().rstrip("\n")
h = 0
for c in text:
    h = (h * 31 + ord(c)) & 0xFFFFFFFF
d = json.loads(text)
ok = h == int(sys.argv[2]) and d.get("players") and d.get("fetchedAt")
print(("OK" if ok else "MISMATCH"), f"checksum={h}/{sys.argv[2]} players={len(d.get('players', []))} matches={len(d.get('matches', []))}")
sys.exit(0 if ok else 1)
