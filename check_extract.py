"""Check a saved extract against the fingerprint refresh_snippet.js printed in the browser.

Usage: python3 check_extract.py extracts/<date>.json <matches> <lines> <fingerprint>
Exits non-zero (and prints MISMATCH) if the saved file differs from what the browser pulled.
"""
import json, sys

path, want_matches, want_lines, want_fp = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
d = json.load(open(path))
fp, n = 0.0, 0
for m in d["matches"]:
    for p in m[9] + m[11]:
        n += 1
        fp += sum(v for v in p if isinstance(v, (int, float)) and not isinstance(v, bool))
ok = len(d["matches"]) == want_matches and n == want_lines and round(fp, 1) == round(want_fp, 1)
print(("OK" if ok else "MISMATCH"), f"matches={len(d['matches'])}/{want_matches} lines={n}/{want_lines} fingerprint={round(fp,1)}/{want_fp}")
sys.exit(0 if ok else 1)
