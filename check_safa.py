"""Check a saved safa.json against the row count and checksum safa_snippet.js printed in the browser.

Usage: python3 check_safa.py safa.json <rows> <checksum>   (exits non-zero and prints MISMATCH on a bad copy)
"""
import json, sys

d = json.load(open(sys.argv[1]))
rows, want_n, want_h = d["rows"], int(sys.argv[2]), int(sys.argv[3])
h = 0
for c in "\n".join(rows):
    h = (h * 31 + ord(c)) & 0xFFFFFFFF
ok = len(rows) == want_n and h == want_h and d.get("fetchedAt") and d.get("source")
print(("OK" if ok else "MISMATCH"), f"rows={len(rows)}/{want_n} checksum={h}/{want_h}")
sys.exit(0 if ok else 1)
