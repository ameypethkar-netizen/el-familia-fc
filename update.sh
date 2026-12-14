#!/bin/sh
# Merge a fresh EA extract into the history, rebuild the site, and publish it to GitHub Pages.
# Usage: sh update.sh extracts/<date>.json   (refresh safa.json first; see REFRESH.md)
# Prints "NO CHANGES" when there is nothing new to publish.
set -e
cd "$(dirname "$0")"
EXTRACT="$1"
[ -f "$EXTRACT" ] || { echo "Extract file not found: $EXTRACT"; exit 1; }
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); assert d['clubId']=='679640' and d['matches'] and d['members'], 'extract looks incomplete'" "$EXTRACT"
python3 merge_extract.py "$EXTRACT"
python3 build_data.py > /dev/null
SCOPE=season python3 build_data.py > /dev/null
python3 build_site.py
git add docs history.json latest.json safa.json safa_stats.json safa_stats_detail.json safa_opponents
if git diff --cached --quiet; then
  echo "NO CHANGES"
  exit 0
fi
git commit -q -m "Refresh club stats ($(date -u +%Y-%m-%d))"
git push -q origin main
echo "PUBLISHED $(git rev-parse --short HEAD)"
