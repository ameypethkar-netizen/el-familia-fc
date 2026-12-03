"""Assemble the public site in docs/ (served by GitHub Pages) from the dashboard page and the built datasets.

Run after build_data.py. The result is plain static files (no server code):
  docs/index.html     the dashboard page
  docs/assets/        runtime (dash-lite.js) and base styles
  docs/data/*.json    the datasets, as {rows, meta}
"""
import json, os, re, shutil
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "docs")
DATASETS = ["club", "matches", "match_players", "team_vs_opp", "players", "gk_matches", "keeper_recent",
            "keeper_split", "opp_players", "opponents", "seasons", "club_split", "shapes", "player_positions", "forfeits", "dropouts", "forfeit_summary", "weeks", "week_players", "team_of_week", "player_ratings", "safa_fixtures", "safa_players", "safa_player_matches", "safa_matches", "safa_opp_teams", "safa_opp_matches", "safa_opp_players", "safa_opp_lineup"]
D3 = "https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"

latest = json.load(open(os.path.join(HERE, "latest.json")))
refreshed = datetime.fromisoformat(latest["fetchedAt"].replace("Z", "+00:00")).strftime("%-d %b %Y")

page = open(os.path.join(HERE, "index.html")).read()
page = re.sub(r'<meta name="dash-[^"]+"[^>]*>\n?', "", page)
page = page.replace("It was pulled in one go, so these numbers stay as they were when it was taken. Ask Claude to refresh it.",
                    "The club admin refreshes it after games; the date at the bottom of the page says when it was last done.")
assert "Ask Claude" not in page

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>EL Familia FC · Club Stats</title>
<meta name="description" content="Fan-made stats dashboard for the FC 27 Pro Club EL Familia FC: team, players, goalkeeping, every match and every player line.">
<meta name="theme-color" content="#000000">
<link rel="icon" type="image/png" sizes="32x32" href="assets/favicon-32.png">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<meta property="og:title" content="EL Familia FC · Club Stats">
<meta property="og:description" content="Fan-made stats dashboard for the FC 27 Pro Club EL Familia FC.">
<meta property="og:image" content="https://ameypethkar-netizen.github.io/el-familia-fc/assets/crest.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@112..125,600..900&family=Inter:wght@400;500;600;700&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600&display=swap">
<link rel="stylesheet" href="assets/base.css">
<script src="{D3}"></script>
<script src="assets/dash-lite.js"></script>
</head>
<body>
<div id="dash-root">
{page}
<p class="efc-foot">Data from EA's public Pro Clubs stats (PS5/PC crossplay), last refreshed {refreshed}. Fan-made club dashboard; not affiliated with or endorsed by Electronic Arts. Code and data are open source under the MIT licence.</p>
</div>
</body>
</html>
"""

if os.path.exists(SITE):
    shutil.rmtree(SITE)
for d in ("assets", "data"):
    os.makedirs(os.path.join(SITE, d))
open(os.path.join(SITE, "index.html"), "w").write(html)
open(os.path.join(SITE, ".nojekyll"), "w").write("")
for f in ("dash-lite.js", "base.css"):
    shutil.copy(os.path.join(HERE, "site_src", f), os.path.join(SITE, "assets", f))
for f in ("crest.webp", "crest.png", "favicon-32.png", "apple-touch-icon.png"):
    shutil.copy(os.path.join(HERE, "site_src", "crest", f), os.path.join(SITE, "assets", f))
# every dataset, all-time and (with a __season suffix) current-season versions
SEASON = [d for d in DATASETS if os.path.exists(os.path.join(HERE, "out", d + "__season.json"))]
for ds in DATASETS + [d + "__season" for d in SEASON]:
    j = json.load(open(os.path.join(HERE, "out", ds + ".json")))
    meta = [m for m in j.get("meta", []) if m.get("type") != "code"]
    json.dump({"rows": j["rows"], "meta": meta}, open(os.path.join(SITE, "data", ds + ".json"), "w"), ensure_ascii=False)
print("site built:", sum(len(fs) for _, _, fs in os.walk(SITE)), "files; refreshed", refreshed)
