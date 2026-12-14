"""Turn the club's EA Pro Clubs data into the dashboard's datasets.

Inputs (both written by merge_extract.py from extracts pulled off proclubs.ea.com, platform
common-gen5, club 679640, through the club owner's browser):
  latest.json  - club, member and career totals from the newest extract
  history.json - every match ever pulled, kept even after EA stops listing it
Output: out/*.json, each {rows, meta}.
"""
import collections, json, os, re, sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
L = json.load(open(os.path.join(HERE, "latest.json")))
H = json.load(open(os.path.join(HERE, "history.json")))

# ---- seasons ----
# EA publishes no season data for Pro Clubs (no season endpoint, and every match's season_id is 0), so seasons are
# read from the club's own matches: a Clubs league season ends with its playoffs, and a new one starts at the first
# league match after a playoff run. EA's playoff achievements count the seasons already completed.
SCOPE = os.environ.get("SCOPE", "all")          # "all" (all time) or "season" (current season)
SUFFIX = "" if SCOPE == "all" else "__season"
_comp = sorted((m for m in H["matches"].values() if m["type"] in ("league", "playoff")), key=lambda m: m["timestamp"])
_breaks, _in_playoffs = [], False
for _m in _comp:
    if _m["type"] == "playoff":
        _in_playoffs = True
    elif _in_playoffs:
        _breaks.append(_m["timestamp"]); _in_playoffs = False
SEASONS_DONE = len(L.get("playoffAchievements") or [])
SEASON_NO = SEASONS_DONE + 1
# the season starts at the beginning of that day, India time (friendlies played that day count too)
_IST_SHIFT = 5 * 3600 + 1800
SEASON_START_TS = ((_breaks[-1] + _IST_SHIFT) // 86400) * 86400 - _IST_SHIFT if _breaks else None
SEASON_START = datetime.fromtimestamp(SEASON_START_TS + _IST_SHIFT, tz=timezone.utc).strftime("%Y-%m-%d") if SEASON_START_TS else None


def season_of(ts):
    """Season number for a match: breaks are where seasons change, counted back from the current one."""
    later = sum(1 for b in _breaks if ts < ((b + _IST_SHIFT) // 86400) * 86400 - _IST_SHIFT)
    return SEASON_NO - later


# Baseline for "goals saved": the share of opponents' shots that went in when no member kept goal, across all
# saved competitive matches that ran to full time. Worked out before any season filter so both views share it.
_ai_shots = _ai_goals = 0
for _m in H["matches"].values():
    _secs = max((p[16] for p in _m["players"]), default=0)
    if _m["opponent"] == "Vipera FC" or _m["type"] not in ("league", "playoff", "friendly") or _secs < 5000:
        continue
    if any(p[2] == "goalkeeper" for p in _m["players"]):
        continue
    _ai_shots += _m["aggOpp"][2]; _ai_goals += _m["ga"]
AI_CONV = (_ai_goals / _ai_shots) if _ai_shots else 0.3

if SCOPE == "season" and SEASON_START_TS:
    H["matches"] = {k: v for k, v in H["matches"].items() if v["timestamp"] >= SEASON_START_TS}
D = dict(L, PH=H["PH"], AH=H["AH"])
D["matches"] = [[mid, m["type"], m["timestamp"], m["gf"], m["ga"], m["rcode"], m["opponent"], m["aggUs"], m["aggOpp"], m["players"]]
                for mid, m in H["matches"].items()]
CODE = open(os.path.abspath(__file__)).read()
# Opponent side of each match, opponent club profiles and playoff history, in the shape used below.
X = {"OH": H["OH"], "oppClubs": L["oppClubs"], "playoffAchievements": L["playoffAchievements"],
     "opp": {mid: {"clubId": m["oppClubId"], "players": m["oppPlayers"]} for mid, m in H["matches"].items()}}
# EA's forfeit flags, saved for matches pulled since they were collected (friendlies never carry them).
FORFEIT = {mid: m.get("forfeit") for mid, m in H["matches"].items()}
OPP_CLUB = {str(c["clubId"]): c for c in X["oppClubs"]}
MEMBER_NAMES = {r[0] for r in D["members"]}
PRACTICE_OPPONENT = "Vipera FC"
FETCHED = D["fetchedAt"]
_ts = sorted(m["timestamp"] for m in H["matches"].values())
HIST_FROM = datetime.fromtimestamp(_ts[0], tz=timezone.utc).strftime("%Y-%m-%d") if _ts else None
HIST_TO = datetime.fromtimestamp(_ts[-1], tz=timezone.utc).strftime("%Y-%m-%d") if _ts else None
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)


POS_ORDER = ["goalkeeper", "defender", "midfielder", "forward"]


def shape_key(ps):
    c = {k: sum(p["pos"] == k for p in ps) for k in POS_ORDER}
    return f"{c['defender']}-{c['midfielder']}-{c['forward']}" + (" +GK" if c["goalkeeper"] else "")


def shape_label(ps):
    c = {k: sum(p["pos"] == k for p in ps) for k in POS_ORDER}
    parts = [f"{c['defender']} DEF", f"{c['midfielder']} MID", f"{c['forward']} FWD"]
    return " · ".join(parts) + (" · member in goal" if c["goalkeeper"] else " · AI keeper")


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def per(a, b, nd=2):
    return round(a / b, nd) if b else None


ALL_TIME_ONLY = {"career", "club_split", "seasons", "safa_fixtures", "safa_players", "safa_player_matches", "safa_matches",
                 "safa_opp_teams", "safa_opp_matches", "safa_opp_players", "safa_opp_lineup"}   # no season breakdown (SAFA fixtures are already one season)


def save(name, rows, what):
    if SCOPE == "season" and name in ALL_TIME_ONLY:
        return
    if SCOPE == "season":
        what += f" Current season only: Season {SEASON_NO}, from {SEASON_START}."
    meta = [
        {"label": "build_data.py", "value": CODE, "type": "code", "lang": "python"},
        {"label": "Input", "value": f"EA Pro Clubs API (proclubs.ea.com, platform common-gen5, club {D['clubId']}), totals fetched {FETCHED}; match history of {len(H['matches'])} matches kept since {HIST_FROM}, last merged {H.get('lastMerged')}"},
        {"label": "Contents", "value": what},
    ]
    with open(os.path.join(OUT, name + SUFFIX + ".json"), "w") as f:
        json.dump({"rows": rows, "meta": meta}, f, ensure_ascii=False)
    print(name + SUFFIX, len(rows))


# ---- matches ---------------------------------------------------------------
PH, AH = D["PH"], D["AH"]
matches, lines, gk_rows, opp_lines = [], [], [], []
SAVE_TYPES = [("reflex_saves", "reflexSaves"), ("diving_saves", "ballDiveSaves"), ("parry_saves", "parrySaves"),
              ("cross_claims", "crossSaves"), ("punches", "punchSaves"), ("good_positioning_saves", "goodDirectionSaves")]
for mid, mtype, ts, gf, ga, rcode, opp, agg_us, agg_op, players in D["matches"]:
    au, ao = dict(zip(AH, agg_us)), dict(zip(AH, agg_op))
    ps = [dict(zip(PH, p)) for p in players]
    secs = max((p["secondsPlayed"] for p in ps), default=0)
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    result = "W" if gf > ga else "L" if gf < ga else "D"
    ff = FORFEIT.get(str(mid))
    note = ""
    if rcode == 10 or secs < 5000 or (ff and (ff["usWonByForfeit"] or ff["oppWonByForfeit"])):
        note = "Ended early"
    elif secs >= 7000:
        note = "Went to extra time; score may include a shootout"
    elif au["goals"] != gf or ao["goals"] != ga:
        note = "Score differs from player goal totals"
    n = len(ps)
    ox = X["opp"].get(str(mid), {"clubId": None, "players": []})
    ops = [dict(zip(X["OH"], p)) for p in ox["players"]]
    oc = OPP_CLUB.get(str(ox["clubId"]), {})
    internal = any(p["playername"] in MEMBER_NAMES for p in ops)
    early = note == "Ended early"
    # Who forfeited: EA's own flag where the match has one, otherwise read from the result of a match that ended early.
    forfeit_by, forfeit_how = None, None
    if ff and ff["usWonByForfeit"]:
        forfeit_by, forfeit_how = "Opponent", "EA forfeit flag"
    elif ff and ff["oppWonByForfeit"]:
        forfeit_by, forfeit_how = "EL Familia FC", "EA forfeit flag"
    elif early:
        forfeit_by = {"W": "Opponent", "L": "EL Familia FC"}.get(result, "Unclear")
        forfeit_how = "Ended early; no EA flag, read from the result"
    if forfeit_by == "Opponent":
        note = "Opponent forfeited (quit early)"
    elif forfeit_by == "EL Familia FC":
        note = "We forfeited (quit early)"
    # Matches against Vipera FC are the club's internal practice games (attack vs defence), as are any
    # where our own members played on the other side. They get their own type and stay out of
    # competitive averages and records.
    practice = internal or opp == PRACTICE_OPPONENT
    mtype_label = "Practice" if practice else mtype.capitalize()
    if practice:
        note = (note + "; " if note else "") + "internal practice match (attack vs defence)"
        note = note[0].upper() + note[1:]
    counts = not early and not practice
    for p in ops:
        opp_lines.append({
            "key": f"{mid}-{p['playername']}", "match_id": str(mid), "opponent": opp, "player": p["playername"],
            "position": p["pos"], "goals": p["goals"], "assists": p["assists"], "shots": p["shots"],
            "passes": p["passattempts"], "passes_made": p["passesmade"], "pass_pct": pct(p["passesmade"], p["passattempts"]),
            "tackles": p["tackleattempts"], "tackles_won": p["tacklesmade"], "tackle_pct": pct(p["tacklesmade"], p["tackleattempts"]),
            "rating": p["rating"], "motm": p["mom"], "red_cards": p["redcards"], "saves": p["saves"],
            "minutes": round(p["secondsPlayed"] / 60)})
    matches.append({
        "opponent_club_id": str(ox["clubId"]) if ox["clubId"] else None,
        "opp_skill_rating": oc.get("skillRating"), "opp_best_division": oc.get("bestDivision") or None,
        "internal": internal, "opp_players_used": len(ops),
        "assists_for": au["assists"], "assists_against": ao["assists"],
        "passes_made_for": au["passesmade"], "passes_made_against": ao["passesmade"],
        "tackles_against": ao["tackleattempts"], "tackles_won_for": au["tacklesmade"], "tackles_won_against": ao["tacklesmade"],
        "tackle_pct_against": pct(ao["tacklesmade"], ao["tackleattempts"]),
        "saves_for": au["saves"], "saves_against": ao["saves"],
        "red_cards_for": au["redcards"], "red_cards_against": ao["redcards"],
        "opp_avg_rating": per(ao["rating"], len(ops), 1) if ops else None,
        "human_keeper": any(p["pos"] == "goalkeeper" for p in ps),
        # Human lineup: EA records only each member's broad position, and nothing for AI teammates.
        "lineup_gk": sum(p["pos"] == "goalkeeper" for p in ps), "lineup_def": sum(p["pos"] == "defender" for p in ps),
        "lineup_mid": sum(p["pos"] == "midfielder" for p in ps), "lineup_fwd": sum(p["pos"] == "forward" for p in ps),
        "lineup": shape_label(ps), "lineup_shape": shape_key(ps),
        "opp_human_keeper": any(p["pos"] == "goalkeeper" for p in ops),
        "match_id": str(mid), "date": dt.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": mtype_label, "ea_type": mtype.capitalize(),
        "opponent": opp, "goals_for": gf, "goals_against": ga, "result": result,
        "score": f"{gf}–{ga}", "note": note, "complete": not early, "practice": practice, "counts": counts,
        "forfeit_by": forfeit_by, "forfeit_how": forfeit_how, "season": season_of(ts),
        "players_used": n, "minutes": round(secs / 60),
        "shots_for": au["shots"], "shots_against": ao["shots"],
        "passes_for": au["passattempts"], "passes_against": ao["passattempts"],
        "pass_pct_for": pct(au["passesmade"], au["passattempts"]),
        "pass_pct_against": pct(ao["passesmade"], ao["passattempts"]),
        "tackles_for": au["tackleattempts"], "tackle_pct_for": pct(au["tacklesmade"], au["tackleattempts"]),
        "avg_rating": per(au["rating"], n, 1),
    })
    keeper = next((p for p in ps if p["pos"] == "goalkeeper"), None)
    gk_rows.append({
        "match_id": str(mid), "date": dt.strftime("%Y-%m-%dT%H:%M:%SZ"), "type": mtype_label, "ea_type": mtype.capitalize(), "opponent": opp,
        "score": f"{gf}–{ga}", "result": result, "complete": not early, "practice": practice, "counts": counts, "note": note,
        "keeper": keeper["playername"] if keeper else "AI keeper",
        "human_keeper": bool(keeper),
        "goals_against": ga, "shots_faced": ao["shots"],
        "saves": keeper["saves"] if keeper else None,
        "save_pct": pct(keeper["saves"], keeper["saves"] + ga) if keeper else None,
        "clean_sheet": ga == 0,
        "rating": keeper["rating"] if keeper else None,
        "motm": keeper["mom"] if keeper else None,
        "passes": keeper["passattempts"] if keeper else None,
        "pass_pct": pct(keeper["passesmade"], keeper["passattempts"]) if keeper else None,
        **{k: (keeper[s] if keeper else None) for k, s in SAVE_TYPES},
        "minutes": round(keeper["secondsPlayed"] / 60) if keeper else round(secs / 60),
    })
    for p in ps:
        lines.append({
            "key": f"{mid}-{p['playername']}", "match_id": str(mid), "date": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "type": mtype_label, "ea_type": mtype.capitalize(), "opponent": opp, "score": f"{gf}–{ga}", "result": result,
            "complete": not early, "practice": practice, "counts": counts,
            "player": p["playername"], "position": p["pos"], "goals": p["goals"], "assists": p["assists"],
            "shots": p["shots"], "passes": p["passattempts"], "passes_made": p["passesmade"],
            "pass_pct": pct(p["passesmade"], p["passattempts"]),
            "tackles": p["tackleattempts"], "tackles_won": p["tacklesmade"],
            "tackle_pct": pct(p["tacklesmade"], p["tackleattempts"]),
            "rating": p["rating"], "motm": p["mom"], "red_cards": p["redcards"], "saves": p["saves"],
            "minutes": round(p["secondsPlayed"] / 60),
            # dropped out of a match that otherwise ran its course
            "left_early": (not early) and secs > 0 and p["secondsPlayed"] < 0.75 * secs,
            "match_minutes": round(secs / 60),
        })
matches.sort(key=lambda m: m["date"])
lines.sort(key=lambda l: (l["date"], l["player"]))
opp_lines.sort(key=lambda l: (l["match_id"], -l["rating"]))
save("opp_players", opp_lines, "One row per opponent player per recent match: their stat line against us.")

# opponents: their club profile and our record against them
opps = {}
for m in matches:
    if not m["opponent_club_id"] or m["practice"]: continue
    o = opps.setdefault(m["opponent_club_id"], {"club_id": m["opponent_club_id"], "opponent": m["opponent"], "played": 0, "won": 0, "drawn": 0, "lost": 0, "goals_for": 0, "goals_against": 0, "last_met": m["date"]})
    o["opponent"] = m["opponent"]; o["last_met"] = max(o["last_met"], m["date"])
    o["played"] += 1; o["goals_for"] += m["goals_for"]; o["goals_against"] += m["goals_against"]
    o[{"W": "won", "D": "drawn", "L": "lost"}[m["result"]]] += 1
opp_rows = []
for cid, o in opps.items():
    c = OPP_CLUB.get(cid, {})
    o.update({"skill_rating": c.get("skillRating"), "best_division": c.get("bestDivision") or None,
              "their_games": c.get("gamesPlayed"), "their_win_pct": pct(c.get("wins", 0), c.get("gamesPlayed", 0)),
              "skill_gap": (c.get("skillRating") - D["overall"]["skillRating"]) if c.get("skillRating") else None})
    opp_rows.append(o)
opp_rows.sort(key=lambda o: o["last_met"], reverse=True)
save("opponents", opp_rows, "Each club we met in the recent matches: their EA skill rating, best division and record, and our results against them.")

seasons = [{"season": int(s["seasonId"]), "season_name": f"Season {int(s['seasonId'])}", "best_division": int(s["bestDivision"]),
            "best_finish_group": int(s["bestFinishGroup"])} for s in X["playoffAchievements"]]
seasons.sort(key=lambda s: s["season"])
save("seasons", seasons, "The club's best division reached in each completed league season, from EA's playoff achievements.")

gk_rows.sort(key=lambda r: r["date"])
save("gk_matches", gk_rows, "One row per recent match: who kept goal (a member or the AI keeper), the shots they faced, saves, save type and rating. Goals against is the match score.")

# keeper split: human keeper vs AI keeper, full-time matches only
split = []
for label, rows in (("Human keeper", [r for r in gk_rows if r["human_keeper"] and r["counts"]]),
                    ("AI keeper", [r for r in gk_rows if not r["human_keeper"] and r["counts"]])):
    n = len(rows)
    ga_ = sum(r["goals_against"] for r in rows); sh = sum(r["shots_faced"] for r in rows)
    split.append({"keeper": label, "matches": n, "goals_against": ga_, "conceded_pg": per(ga_, n),
                  "shots_faced_pg": per(sh, n, 1), "goals_per_shot_faced_pct": pct(ga_, sh),
                  "clean_sheets": sum(1 for r in rows if r["clean_sheet"]),
                  "won": sum(1 for r in rows if r["result"] == "W"), "win_pct": pct(sum(1 for r in rows if r["result"] == "W"), n)})
kr = []
for name in sorted({r["keeper"] for r in gk_rows if r["human_keeper"]}):
    rows = [r for r in gk_rows if r["keeper"] == name and r["counts"]]
    n = len(rows); sv = sum(r["saves"] for r in rows); ga_ = sum(r["goals_against"] for r in rows)
    kr.append({"keeper": name, "matches": n, "saves": sv, "saves_pg": per(sv, n, 1), "goals_against": ga_,
               "conceded_pg": per(ga_, n), "save_pct": pct(sv, sv + ga_),
               "shots_faced_pg": per(sum(r["shots_faced"] for r in rows), n, 1),
               "clean_sheets": sum(1 for r in rows if r["clean_sheet"]),
               "avg_rating": per(sum(r["rating"] for r in rows), n, 2), "motm": sum(r["motm"] for r in rows),
               **{k: sum(r[k] for r in rows) for k, _ in SAVE_TYPES}})
save("keeper_recent", kr, "Each member who kept goal: totals over the recent full-time matches they played in goal.")

save("keeper_split", split,"Recent full-time matches with a member in goal against those with the AI keeper.")

# ---- forfeits and drop-outs ----
forf = []
for m in matches:
    if not (m["forfeit_by"] or not m["complete"]): continue
    who = "Practice ended early" if m["practice"] else {"Opponent": "Opponent forfeited", "EL Familia FC": "We forfeited"}.get(m["forfeit_by"], "Ended early, unclear who")
    forf.append({k: m[k] for k in ("match_id", "date", "type", "opponent", "score", "result", "minutes", "players_used", "opp_players_used", "practice", "forfeit_how")}
                | {"outcome": who})
forf.sort(key=lambda r: r["date"], reverse=True)
save("forfeits", forf, "Every match in the history that ended early: forfeits by the opponent or by us (EA's forfeit flag where it has one), and practice matches that stopped early.")
drops = [l for l in lines if l["left_early"]]
drops = [{k: l[k] for k in ("key", "match_id", "date", "type", "opponent", "score", "result", "player", "position", "minutes", "match_minutes", "rating")} for l in drops]
drops.sort(key=lambda r: r["date"], reverse=True)
save("dropouts", drops, "Members who dropped out of a match that otherwise ran its course (played under three quarters of the match).")
comp_ff = [r for r in forf if not r["practice"]]
fsum = [{"opp_forfeits": sum(r["outcome"] == "Opponent forfeited" for r in comp_ff), "our_forfeits": sum(r["outcome"] == "We forfeited" for r in comp_ff),
         "unclear": sum(r["outcome"].startswith("Ended early") for r in comp_ff), "practice_early": sum(r["practice"] for r in forf),
         "dropouts": len(drops), "matches_with_dropouts": len({d["match_id"] for d in drops}),
         # friendlies earn no points, so only league and playoff forfeit wins count here
         "forfeit_points_won": 3 * sum(r["outcome"] == "Opponent forfeited" and r["result"] == "W" and r["type"] in ("League", "Playoff") for r in comp_ff),
         "forfeit_points_lost": 3 * sum(r["outcome"] == "We forfeited" and r["type"] in ("League", "Playoff") for r in comp_ff)}]
save("forfeit_summary", fsum, "Counts of forfeits by the opponent and by us, practice matches that ended early, and member drop-outs, across the history.")

save("matches", matches,"The club's most recent matches EA keeps: league, playoff and friendly, one row per match.")
save("match_players", lines, "One row per player per recent match: that player's stat line.")

# ---- team vs opponents (complete matches only) -----------------------------
full = [m for m in matches if m["counts"]]
def tot(k): return sum(m[k] for m in full)
raw = {str(m[0]): (dict(zip(AH, m[7])), dict(zip(AH, m[8]))) for m in D["matches"]}
U = {k: sum(raw[m["match_id"]][0][k] for m in full) for k in AH}
O = {k: sum(raw[m["match_id"]][1][k] for m in full) for k in AH}
GF, GA, N = tot("goals_for"), tot("goals_against"), len(full)
team = [
    {"metric": "Goals per match", "us": per(GF, N), "opponents": per(GA, N)},
    {"metric": "Shots per match", "us": per(U["shots"], N, 1), "opponents": per(O["shots"], N, 1)},
    {"metric": "Shot conversion %", "us": pct(GF, U["shots"]), "opponents": pct(GA, O["shots"])},
    {"metric": "Passes per match", "us": per(U["passattempts"], N, 0), "opponents": per(O["passattempts"], N, 0)},
    {"metric": "Pass accuracy %", "us": pct(U["passesmade"], U["passattempts"]), "opponents": pct(O["passesmade"], O["passattempts"])},
    {"metric": "Tackles per match", "us": per(U["tackleattempts"], N, 1), "opponents": per(O["tackleattempts"], N, 1)},
    {"metric": "Tackle success %", "us": pct(U["tacklesmade"], U["tackleattempts"]), "opponents": pct(O["tacklesmade"], O["tackleattempts"])},
]
save("team_vs_opp", team, f"Averages over the {N} recent matches that ran to full time, ours against our opponents'.")

# ---- club -----------------------------------------------------------------
o, lb = D["overall"], D["lb"]
recent = {"W": 0, "D": 0, "L": 0}
comp = [m for m in matches if not m["practice"]]
for m in comp: recent[m["result"]] += 1
club = [{
    "name": D["info"]["name"], "stadium": D["info"]["stadium"], "skill_rating": o["skillRating"],
    "current_division": lb["currentDivision"],
    # best ever: the better of the leaderboard field and the overall stats (the leaderboard one can lag)
    "best_division": min(d for d in (lb["bestDivision"], o["bestDivision"]) if d),
    "league_played": lb["gamesPlayed"], "league_won": lb["wins"], "league_drawn": lb["ties"], "league_lost": lb["losses"],
    "league_win_pct": pct(lb["wins"], lb["gamesPlayed"]), "league_goals_for": lb["goals"], "league_goals_against": lb["goalsAgainst"],
    "league_goal_diff": lb["goals"] - lb["goalsAgainst"], "league_clean_sheets": lb["cleanSheets"], "league_points": lb["points"],
    "promotions": lb["promotions"], "relegations": lb["relegations"], "playoff_played": lb["gamesPlayedPlayoff"],
    "alltime_played": o["gamesPlayed"], "alltime_won": o["wins"], "alltime_drawn": o["ties"], "alltime_lost": o["losses"],
    "alltime_win_pct": pct(o["wins"], o["gamesPlayed"]), "alltime_goals_for": o["goals"], "alltime_goals_against": o["goalsAgainst"],
    "alltime_promotions": o["promotions"], "alltime_relegations": o["relegations"],
    "history_matches": len(matches), "history_from": HIST_FROM, "history_to": HIST_TO,
    "recent_played": len(comp), "practice_played": len(matches) - len(comp), "recent_won": recent["W"], "recent_drawn": recent["D"], "recent_lost": recent["L"],
    "squad_size": sum(1 for m in D["members"] if m[4] > 0),
    "scope": SCOPE, "season_no": SEASON_NO, "season_start": SEASON_START, "seasons_completed": SEASONS_DONE,
}]
if SCOPE == "season":
    # EA's leaderboard and all-time totals have no season split, so the season record comes from the matches.
    lg = [m for m in matches if m["type"] in ("League", "Playoff")]
    lw, ld, ll = (sum(m["result"] == k for m in lg) for k in "WDL")
    lgf, lga = sum(m["goals_for"] for m in lg), sum(m["goals_against"] for m in lg)
    club[0].update({"league_played": len(lg), "league_won": lw, "league_drawn": ld, "league_lost": ll, "league_win_pct": pct(lw, len(lg)),
                    "league_goals_for": lgf, "league_goals_against": lga, "league_goal_diff": lgf - lga,
                    "league_clean_sheets": sum(m["goals_against"] == 0 and m["complete"] for m in lg), "league_points": 3 * lw + ld,
                    "promotions": None, "relegations": None, "playoff_played": sum(m["type"] == "Playoff" for m in lg),
                    "alltime_promotions": o["promotions"], "alltime_relegations": o["relegations"]})
save("club", club, "Club summary: the leaderboard record EA shows for the club, all-time totals, and the record over the recent matches.")

# ---- players ---------------------------------------------------------------
MH = D["MH"]
rec = {}
for l in lines:
    if not l["counts"]: continue
    r = rec.setdefault(l["player"], {"apps": 0, "g": 0, "a": 0, "rt": 0.0, "pm": 0, "pa": 0, "sh": 0, "tk": 0, "tw": 0, "mom": 0})
    r["apps"] += 1; r["g"] += l["goals"]; r["a"] += l["assists"]; r["rt"] += l["rating"]
    r["pm"] += l["passes_made"]; r["pa"] += l["passes"]; r["sh"] += l["shots"]; r["tk"] += l["tackles"]; r["tw"] += l["tackles_won"]; r["mom"] += l["motm"]
latest_pos = {}
for l in sorted(lines, key=lambda l: l["date"]):
    latest_pos[l["player"]] = (l["position"], l["date"])
players = []
for row in D["members"]:
    m = dict(zip(MH, row))
    gp = m["gamesPlayed"]
    if not gp: continue
    r = rec.get(m["name"])
    players.append({
        "player": m["name"], "position": m["favoritePosition"], "overall": m["proOverall"], "height_cm": m["proHeight"],
        "games": gp, "win_pct": m["winRate"], "goals": m["goals"], "assists": m["assists"], "g_plus_a": m["goals"] + m["assists"],
        "goals_pg": per(m["goals"], gp), "assists_pg": per(m["assists"], gp), "ga_pg": per(m["goals"] + m["assists"], gp),
        "shot_conv_pct": m["shotSuccessRate"], "passes_made": m["passesMade"], "passes_pg": per(m["passesMade"], gp, 1),
        "pass_pct": m["passSuccessRate"], "tackles_won": m["tacklesMade"], "tackles_pg": per(m["tacklesMade"], gp, 2),
        "tackle_pct": m["tackleSuccessRate"], "avg_rating": m["ratingAve"], "motm": m["manOfTheMatch"],
        "motm_pct": pct(m["manOfTheMatch"], gp), "clean_sheets": m["cleanSheetsDef"] + m["cleanSheetsGK"], "red_cards": m["redCards"],
        "gk_clean_sheets": m["cleanSheetsGK"], "gk_clean_sheet_pct": pct(m["cleanSheetsGK"], gp) if m["favoritePosition"] == "goalkeeper" else None,
        "latest_position": latest_pos.get(m["name"], (None, None))[0],
        "latest_position_date": latest_pos.get(m["name"], (None, None))[1],
        "recent_apps": r["apps"] if r else 0,
        "recent_goals": r["g"] if r else 0, "recent_assists": r["a"] if r else 0,
        "recent_rating": round(r["rt"] / r["apps"], 2) if r else None,
        "recent_pass_pct": pct(r["pm"], r["pa"]) if r else None,
        "form_delta": round(r["rt"] / r["apps"] - m["ratingAve"], 2) if r else None,
    })
if SCOPE == "season":
    # No season split in EA's player totals, so build them from the season's matches: appearances, goals and
    # results from every competitive match; ratings, passing and tackling from those that ran to full time.
    ea = {r[0]: dict(zip(MH, r)) for r in D["members"]}
    agg = {}
    for l in lines:
        if l["practice"]: continue
        a = agg.setdefault(l["player"], {"gp": 0, "w": 0, "g": 0, "a": 0, "sh": 0, "pm": 0, "pa": 0, "tk": 0, "tw": 0, "rt": 0.0, "n": 0, "mom": 0, "red": 0, "cs": 0, "gkcs": 0, "gkn": 0, "rts": []})
        a["gp"] += 1; a["w"] += l["result"] == "W"; a["g"] += l["goals"]; a["a"] += l["assists"]; a["mom"] += l["motm"]; a["red"] += l["red_cards"]
        ga_ = int(l["score"].split("–")[1])
        # a clean sheet needs a match that was actually played, not a forfeit awarded 3-0
        if l["complete"] and l["position"] in ("goalkeeper", "defender") and ga_ == 0: a["cs"] += 1
        if l["position"] == "goalkeeper": a["gkn"] += 1; a["gkcs"] += l["complete"] and ga_ == 0
        if l["counts"]:
            a["n"] += 1; a["rt"] += l["rating"]; a["rts"].append((l["date"], l["rating"])); a["sh"] += l["shots"]; a["pm"] += l["passes_made"]
            a["pa"] += l["passes"]; a["tk"] += l["tackles"]; a["tw"] += l["tackles_won"]
    players = []
    for name, a in agg.items():
        m = ea.get(name, {}); gp = a["gp"]
        avg = round(a["rt"] / a["n"], 2) if a["n"] else None
        last5 = [r for _, r in sorted(a["rts"])[-5:]]
        players.append({
            "player": name, "position": m.get("favoritePosition") or latest_pos.get(name, (None,))[0], "overall": m.get("proOverall"), "height_cm": m.get("proHeight"),
            "games": gp, "win_pct": pct(a["w"], gp), "goals": a["g"], "assists": a["a"], "g_plus_a": a["g"] + a["a"],
            "goals_pg": per(a["g"], gp), "assists_pg": per(a["a"], gp), "ga_pg": per(a["g"] + a["a"], gp),
            "shot_conv_pct": pct(a["g"], a["sh"]) if a["sh"] else None, "passes_made": a["pm"], "passes_pg": per(a["pm"], a["n"], 1),
            "pass_pct": pct(a["pm"], a["pa"]), "tackles_won": a["tw"], "tackles_pg": per(a["tw"], a["n"], 2), "tackle_pct": pct(a["tw"], a["tk"]),
            "avg_rating": avg, "motm": a["mom"], "motm_pct": pct(a["mom"], gp), "clean_sheets": a["cs"], "red_cards": a["red"],
            "gk_clean_sheets": a["gkcs"], "gk_clean_sheet_pct": pct(a["gkcs"], a["gkn"]) if a["gkn"] else None,
            "latest_position": latest_pos.get(name, (None, None))[0], "latest_position_date": latest_pos.get(name, (None, None))[1],
            "recent_apps": min(5, a["n"]), "recent_goals": None, "recent_assists": None,
            "recent_rating": round(sum(last5) / len(last5), 2) if last5 else None, "recent_pass_pct": None,
            "form_delta": round(sum(last5) / len(last5) - avg, 2) if last5 and avg else None,
        })
players.sort(key=lambda p: -p["games"])
save("players", players, "Each member's stats for EL Familia FC (games, goals, passing, tackling, ratings), plus their form over the recent full-time matches.")

career = [dict(zip(D["careerH"], c)) for c in D["career"] if c[1] > 0]
for c in career:
    c["player"] = c.pop("name"); c["games"] = c.pop("gamesPlayed"); c["motm"] = c.pop("manOfTheMatch"); c["avg_rating"] = c.pop("ratingAve")
    c["g_plus_a_pg"] = per(c["goals"] + c["assists"], c["games"])
career.sort(key=lambda c: -c["games"])
save("career", career, "Each member's Pro Clubs career across every club they've played for, not just this one.")

# El Familia vs other clubs: career minus club totals
club_by = {dict(zip(MH, r))["name"]: dict(zip(MH, r)) for r in D["members"]}
split_rows = []
for c in career:
    m = club_by.get(c["player"])
    if not m: continue
    cg, og = m["gamesPlayed"], c["games"] - m["gamesPlayed"]
    row = {"player": c["player"], "position": m["favoritePosition"] or None,
           "club_games": cg, "club_goals": m["goals"], "club_assists": m["assists"], "club_motm": m["manOfTheMatch"],
           "club_ga_pg": per(m["goals"] + m["assists"], cg), "club_rating": m["ratingAve"] if cg else None,
           "other_games": og, "other_goals": c["goals"] - m["goals"], "other_assists": c["assists"] - m["assists"],
           "other_motm": c["motm"] - m["manOfTheMatch"],
           "other_ga_pg": per(c["goals"] + c["assists"] - m["goals"] - m["assists"], og),
           # EA gives ratings to one decimal, so this back-calculated average is an estimate.
           "other_rating": round((c["avg_rating"] * c["games"] - m["ratingAve"] * cg) / og, 1) if og > 0 else None,
           "career_games": c["games"], "club_share_pct": pct(cg, c["games"])}
    split_rows.append(row)
split_rows.sort(key=lambda r: -r["career_games"])
# ---- lineups: shapes and who played where (competitive full-time matches only) ----
counted = [m for m in matches if m["counts"]]
shapes = {}
for m in counted:
    s_ = shapes.setdefault(m["lineup_shape"], {"shape": m["lineup_shape"], "lineup": m["lineup"], "def": m["lineup_def"], "mid": m["lineup_mid"],
                                                  "fwd": m["lineup_fwd"], "member_in_goal": m["human_keeper"], "matches": 0, "won": 0, "drawn": 0, "lost": 0,
                                                  "goals_for": 0, "goals_against": 0, "last_used": m["date"]})
    s_["matches"] += 1; s_["goals_for"] += m["goals_for"]; s_["goals_against"] += m["goals_against"]
    s_[{"W": "won", "D": "drawn", "L": "lost"}[m["result"]]] += 1; s_["last_used"] = max(s_["last_used"], m["date"])
shape_rows = []
for s_ in shapes.values():
    n = s_["matches"]
    s_.update({"humans": s_["def"] + s_["mid"] + s_["fwd"] + (1 if s_["member_in_goal"] else 0), "win_pct": pct(s_["won"], n),
               "gf_pg": per(s_["goals_for"], n), "ga_pg": per(s_["goals_against"], n)})
    shape_rows.append(s_)
shape_rows.sort(key=lambda r: (-r["matches"], -(r["win_pct"] or 0)))
save("shapes", shape_rows, "Each human lineup shape used in competitive full-time matches (defenders-midfielders-forwards, and whether a member kept goal), with results.")

counted_ids = {m["match_id"] for m in counted}
pp = {}
for l in lines:
    if l["match_id"] not in counted_ids: continue
    r = pp.setdefault((l["player"], l["position"]), {"key": f"{l['player']}|{l['position']}", "player": l["player"], "position": l["position"],
                                                     "apps": 0, "minutes": 0, "goals": 0, "assists": 0, "shots": 0, "passes": 0, "passes_made": 0,
                                                     "tackles": 0, "tackles_won": 0, "saves": 0, "rating_sum": 0.0, "motm": 0, "won": 0,
                                                     "first_played": l["date"], "last_played": l["date"]})
    r["apps"] += 1; r["goals"] += l["goals"]; r["assists"] += l["assists"]; r["rating_sum"] += l["rating"]; r["motm"] += l["motm"]
    r["won"] += l["result"] == "W"; r["minutes"] += l["minutes"]; r["shots"] += l["shots"]; r["passes"] += l["passes"]
    r["passes_made"] += l["passes_made"]; r["tackles"] += l["tackles"]; r["tackles_won"] += l["tackles_won"]; r["saves"] += l["saves"]
    r["first_played"] = min(r["first_played"], l["date"]); r["last_played"] = max(r["last_played"], l["date"])
pos_rows = []
for r in pp.values():
    r["avg_rating"] = round(r.pop("rating_sum") / r["apps"], 2); r["win_pct"] = pct(r["won"], r["apps"])
    r["ga_pg"] = per(r["goals"] + r["assists"], r["apps"]); r["pass_pct"] = pct(r["passes_made"], r["passes"])
    r["tackle_pct"] = pct(r["tackles_won"], r["tackles"]); r["tackles_won_pg"] = per(r["tackles_won"], r["apps"], 1)
    pos_rows.append(r)
pos_rows.sort(key=lambda r: (r["player"].lower(), POS_ORDER.index(r["position"]) if r["position"] in POS_ORDER else 9))
save("player_positions", pos_rows, "Each player's appearances, minutes, goals, assists, shots, passing, tackling, saves, Man of the Match awards, win rate and average rating in each position, with the first and last match played there, over competitive full-time matches.")

save("club_split", split_rows, "Each member's games, goals, assists, Man of the Match awards and rating for EL Familia FC, and for every other club (career totals minus EL Familia totals).")


# ---- player ratings: a 0-100 rating and rank for every player ----
# Built from competitive full-time matches in the history. Outfield players are scored against each other by
# percentile on per-match measures, weighted by their main position. Goalkeepers are scored on what keepers do:
# saves, goals saved against the AI keeper's record, save rate and clean sheets; EA's match rating is left out.
MIN_APPS = 3
# Each position is rated on what that position is for, using per-match numbers against fixed targets, so a
# rating means the same thing whoever else is in the squad. Each measure scores 0 at the first value and full
# marks at the second (for goals conceded, lower is better). EA's own match rating is not used; it's shown
# beside ours for comparison. EA records no interceptions for Pro Clubs, so tackles won stand in for winning the ball.
SPEC = {
    "forward": [("goals", .40, "goals_pg", 0, 0.8), ("assists", .20, "assists_pg", 0, 0.5), ("conversion", .15, "conv_adj", 0, 35),
                ("shots", .10, "shots_pg", 0, 3), ("pass", .10, "pass_adj", 50, 85), ("tkl", .05, "tackles_won_pg", 0, 1.5)],
    "midfielder": [("assists", .20, "assists_pg", 0, 0.4), ("goals", .15, "goals_pg", 0, 0.4), ("pass", .15, "pass_adj", 55, 85),
                   ("passes", .20, "passes_pg", 0, 20), ("tkl", .20, "tackles_won_pg", 0, 2.5), ("tklpct", .10, "tackle_adj", 15, 50)],
    # defenders are rated on their own defending and passing; goals and assists don't count for them, and team
    # results (goals conceded, clean sheets) count for little. The weights are the earlier ones with goal
    # involvement (10%) taken out and the rest scaled up to 100%.
    "defender": [("tkl", .35 / .9, "tackles_won_pg", 0, 2.5), ("tklpct", .15 / .9, "tackle_adj", 15, 50), ("passes", .20 / .9, "passes_pg", 0, 18),
                 ("pass", .10 / .9, "pass_adj", 55, 85), ("conceded", .07 / .9, "conceded_pg", 3, 0.5),
                 ("clean", .03 / .9, "cs_pct", 0, 40)],
    "goalkeeper": [("saves", .35, "saves_pg", 0, 7), ("goals_saved", .35, "goals_saved_pg", -1, 2), ("save_pct", .20, "save_pct", 40, 90),
                   ("clean", .10, "cs_pct", 0, 50)],
}
# Percentages only count fully with enough volume: each is blended with a typical value as if the player had
# this many extra attempts at that typical rate, so 8 of 14 tackles isn't treated like 80 of 140.
PRIOR = {"tackle": (12, 0.30), "pass": (60, 0.70), "shot": (6, 0.20)}
# A rating from a few matches is pulled toward a below-average baseline until there are more games:
# final = (matches x rating + SHRINK_K x BASELINE) / (matches + SHRINK_K), on the 0-100 score.
SHRINK_K, BASELINE = 3, 40
RED_PENALTY = 15   # points off per red card per match
COMP_LABEL = {"goals": "goals", "assists": "assists", "conversion": "finishing", "shots": "shots", "pass": "passing accuracy",
              "passes": "passes completed", "tkl": "tackles won", "tklpct": "tackle success", "conceded": "goals conceded",
              "clean": "clean sheets", "ga": "goal involvement", "saves": "saves", "goals_saved": "goals saved", "save_pct": "save rate"}


def clamp01(x):
    return max(0.0, min(1.0, x))


def tier(score):
    return "Elite" if score >= 80 else "Strong" if score >= 65 else "Solid" if score >= 50 else "Below average"


def rate_players(line_list, min_apps):
    """Rate every player over a set of match lines; returns rows with our score, tier, ranks, strengths, weakest
    area and EA's own average match rating for comparison."""
    by_id = {m["match_id"]: m for m in matches}
    acc = {}
    for l in line_list:
        if not l["counts"]: continue
        m = by_id[l["match_id"]]
        a = acc.setdefault(l["player"], {"apps": 0, "min": 0, "rt": 0.0, "g": 0, "a": 0, "sh": 0, "pm": 0, "pa": 0, "tk": 0, "tw": 0, "red": 0,
                                         "mom": 0, "w": 0, "lines": {}, "ga_team": 0, "cs": 0,
                                         "gk_apps": 0, "saves": 0, "faced": 0, "conceded": 0, "gk_cs": 0})
        a["apps"] += 1; a["min"] += l["minutes"]; a["rt"] += l["rating"]; a["g"] += l["goals"]; a["a"] += l["assists"]; a["sh"] += l["shots"]
        a["pm"] += l["passes_made"]; a["pa"] += l["passes"]; a["tk"] += l["tackles"]; a["tw"] += l["tackles_won"]; a["red"] += l["red_cards"]
        a["mom"] += l["motm"]; a["w"] += l["result"] == "W"; a["lines"][l["position"]] = a["lines"].get(l["position"], 0) + 1
        a["ga_team"] += m["goals_against"]; a["cs"] += m["goals_against"] == 0
        if l["position"] == "goalkeeper":
            a["gk_apps"] += 1; a["saves"] += l["saves"]; a["faced"] += m["shots_against"]; a["conceded"] += m["goals_against"]
            a["gk_cs"] += m["goals_against"] == 0

    rows = []
    for name, a in acc.items():
        line = max(a["lines"].items(), key=lambda kv: (kv[1], POS_ORDER.index(kv[0])))[0]
        n = a["apps"]
        r = {"player": name, "line": line, "apps": n, "minutes": a["min"], "eligible": n >= min_apps,
             "goals": a["g"], "assists": a["a"], "shots": a["sh"], "goals_pg": per(a["g"], n), "assists_pg": per(a["a"], n),
             "ga_pg": per(a["g"] + a["a"], n), "shots_pg": per(a["sh"], n, 1), "conv_pct": pct(a["g"], a["sh"]) if a["sh"] else 0.0,
             "pass_pct": pct(a["pm"], a["pa"]), "passes_pg": per(a["pm"], n, 1), "tackles_won_pg": per(a["tw"], n, 2),
             "tackle_pct": pct(a["tw"], a["tk"]), "conceded_pg": per(a["ga_team"], n, 2), "cs_pct": pct(a["cs"], n),
             "tackle_adj": round(100 * (a["tw"] + PRIOR["tackle"][0] * PRIOR["tackle"][1]) / (a["tk"] + PRIOR["tackle"][0]), 1),
             "pass_adj": round(100 * (a["pm"] + PRIOR["pass"][0] * PRIOR["pass"][1]) / (a["pa"] + PRIOR["pass"][0]), 1),
             "conv_adj": round(100 * (a["g"] + PRIOR["shot"][0] * PRIOR["shot"][1]) / (a["sh"] + PRIOR["shot"][0]), 1),
             "clean_sheets": a["cs"], "red_cards": a["red"], "motm": a["mom"], "win_pct": pct(a["w"], n),
             # EA's own figure, shown next to ours
             "avg_rating": round(a["rt"] / n, 2), "ea_rating": round(a["rt"] / n, 2)}
        if line == "goalkeeper":
            g = a["gk_apps"]; expected = a["faced"] * AI_CONV
            r.update({"gk_apps": g, "saves": a["saves"], "saves_pg": per(a["saves"], g, 1), "shots_faced": a["faced"], "conceded": a["conceded"],
                      "save_pct": pct(a["saves"], a["saves"] + a["conceded"]), "goals_saved": round(expected - a["conceded"], 1),
                      "goals_saved_pg": round((expected - a["conceded"]) / g, 2) if g else None, "clean_sheets": a["gk_cs"],
                      "cs_pct": pct(a["gk_cs"], g), "eligible": g >= min_apps})
            if not g: r["eligible"] = False; rows.append(r); continue
        spec = SPEC[line]
        comp = {k: clamp01(((r[f] if r[f] is not None else lo) - lo) / (hi - lo)) for k, w, f, lo, hi in spec}
        raw = max(0.0, 100 * sum(w * comp[k] for k, w, f, lo, hi in spec) - RED_PENALTY * a["red"] / n)
        apps_for_rating = r.get("gk_apps") or n
        score = (apps_for_rating * raw + SHRINK_K * BASELINE) / (apps_for_rating + SHRINK_K)
        r["raw_score"] = round(raw, 1)
        r["score"] = round(score, 1); r["tier"] = tier(score)
        # our rating on a range like EA's match rating: 3.0 for nothing, 6.5 for an average performance, 10 for full marks
        r["rating"] = round(3 + 0.07 * score, 1)
        # tier from the rating shown, so a displayed 6.5 is never "below average"
        r["tier"] = "Elite" if r["rating"] >= 8.6 else "Strong" if r["rating"] >= 7.6 else "Solid" if r["rating"] >= 6.5 else "Below average"
        r["vs_ea"] = round(r["rating"] - r["ea_rating"], 1)     # ours minus EA's average match rating
        for k, w, f, lo, hi in spec: r["c_" + k] = round(100 * comp[k])

        def val(k):
            return {"goals": f"{r['goals']} in {n} ({r['goals_pg']:.2f} a match)", "assists": f"{r['assists']} in {n} ({r['assists_pg']:.2f} a match)",
                    "conversion": f"{r['goals']} from {r['shots']} shots", "shots": f"{r['shots_pg']:.1f} a match",
                    "pass": f"{r['pass_pct'] or 0:.0f}% of {a['pa']}", "passes": f"{r['passes_pg'] or 0:.0f} a match",
                    "tkl": f"{r['tackles_won_pg']:.1f} a match", "tklpct": f"{a['tw']} of {a['tk']} won",
                    "conceded": f"{r['conceded_pg']:.1f} a match", "clean": f"{r['clean_sheets']} in {r.get('gk_apps') or n}",
                    "ga": f"{r['goals']} goals, {r['assists']} assists", "saves": f"{r.get('saves_pg') or 0:.1f} a match",
                    "goals_saved": f"{r.get('goals_saved') or 0:+.1f} against the AI keeper", "save_pct": f"{r.get('save_pct') or 0:.0f}%"}[k]
        best = sorted(spec, key=lambda t: -(t[1] * comp[t[0]]))[:2]
        weak = min((t for t in spec if t[1] >= .1 and t not in best), key=lambda t: comp[t[0]])
        lab = lambda k: COMP_LABEL[k][0].upper() + COMP_LABEL[k][1:]
        r["strengths"] = "; ".join(f"{lab(t[0])}: {val(t[0])}" for t in best)
        r["work_on"] = f"{lab(weak[0])}: {val(weak[0])}"
        if a["red"]: r["work_on"] += f"; {a['red']} red card{'s' if a['red'] > 1 else ''}"
        rows.append(r)

    elig = sorted([r for r in rows if r.get("eligible") and "score" in r], key=lambda r: -r["score"])
    for i, r in enumerate(elig, 1): r["rank"] = i
    for line in POS_ORDER:
        for i, r in enumerate([x for x in elig if x["line"] == line], 1): r["rank_in_line"] = i
    ea_order = sorted(elig, key=lambda r: -r["ea_rating"])
    for i, r in enumerate(ea_order, 1): r["ea_rank"] = i
    for r in elig: r["rank_vs_ea"] = r["ea_rank"] - r["rank"]     # positive: we rank them higher than EA does
    rows.sort(key=lambda r: (r.get("rank") or 999, -r["apps"]))
    return rows


# ---- weekly analysis and Team of the Week ----
# Weeks run Monday to Sunday in India time (the club's time zone). Records count every competitive match;
# player performance counts only competitive matches that ran to full time, so a forfeit doesn't skew it.
from datetime import timedelta
IST = timezone(timedelta(hours=5, minutes=30))
LINE_WORD = {"goalkeeper": "Goalkeeper", "defender": "Defender", "midfielder": "Midfielder", "forward": "Forward"}
LINE_PLACE = {"goalkeeper": "in goal", "defender": "in defence", "midfielder": "in midfield", "forward": "up front"}


def n_of(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def week_of(iso):
    d = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(IST).date()
    start = d - timedelta(days=d.weekday())
    y, w, _ = start.isocalendar()
    return f"{y}-W{w:02d}", start




week_rows, wp_rows, totw_rows = [], [], []
by_week = {}
for m in matches:
    wid, start = week_of(m["date"])
    by_week.setdefault(wid, {"start": start, "matches": [], "lines": []})["matches"].append(m)
for l in lines:
    by_week[week_of(l["date"])[0]]["lines"].append(l)

for wid, wk in sorted(by_week.items()):
    start = wk["start"]; end = start + timedelta(days=6)
    label = f"{start.strftime('%-d %b')} – {end.strftime('%-d %b %Y')}"
    comp = [m for m in wk["matches"] if not m["practice"]]
    full = [m for m in comp if m["counts"]]
    res = {k: sum(m["result"] == k for m in comp) for k in "WDL"}
    # per-player week totals
    agg = {}
    for l in wk["lines"]:
        if not l["counts"]: continue
        a = agg.setdefault(l["player"], {"apps": 0, "minutes": 0, "goals": 0, "assists": 0, "shots": 0, "passes": 0, "passes_made": 0,
                                         "tackles": 0, "tackles_won": 0, "saves": 0, "ga_in_goal": 0, "cs": 0, "rating": 0.0, "motm": 0,
                                         "wins": 0, "lines": {}})
        a["apps"] += 1; a["minutes"] += l["minutes"]; a["goals"] += l["goals"]; a["assists"] += l["assists"]; a["shots"] += l["shots"]
        a["passes"] += l["passes"]; a["passes_made"] += l["passes_made"]; a["tackles"] += l["tackles"]; a["tackles_won"] += l["tackles_won"]
        a["rating"] += l["rating"]; a["motm"] += l["motm"]; a["wins"] += l["result"] == "W"; a["lines"][l["position"]] = a["lines"].get(l["position"], 0) + 1
        if l["position"] == "goalkeeper":
            a["saves"] += l["saves"]; ga_ = int(l["score"].split("–")[1]); a["ga_in_goal"] += ga_; a["cs"] += ga_ == 0
    players_w = []
    for name, a in agg.items():
        line = max(a["lines"].items(), key=lambda kv: (kv[1], ["goalkeeper", "defender", "midfielder", "forward"].index(kv[0])))[0]
        p = {"key": f"{wid}|{name}", "week": wid, "player": name, "line": line, "apps": a["apps"], "minutes": a["minutes"],
             "goals": a["goals"], "assists": a["assists"], "shots": a["shots"], "pass_pct": pct(a["passes_made"], a["passes"]),
             "tackles_won": a["tackles_won"], "tackle_pct": pct(a["tackles_won"], a["tackles"]), "saves": a["saves"],
             "save_pct": pct(a["saves"], a["saves"] + a["ga_in_goal"]) if line == "goalkeeper" else None,
             "clean_sheets": a["cs"], "motm": a["motm"], "win_pct": pct(a["wins"], a["apps"]),
             "avg_rating": round(a["rating"] / a["apps"], 2),
             "lines_played": ", ".join(f"{LINE_WORD[k].lower()} {v}" for k, v in sorted(a["lines"].items(), key=lambda kv: -kv[1]))}
        p["score"] = None
        players_w.append(p)
    # team of the week, a 4-3-3: best keeper, then the best 4 defenders, 3 midfielders and 3 forwards by score;
    # empty slots filled by the best players left.
    # A player needs at least 2 full-time matches that week, unless the week had fewer than 3 such matches.
    min_apps = 2 if len(full) >= 3 else 1
    # the week's ratings use the same system as the season ratings: keepers on saves and goals saved
    wr = {r["player"]: r for r in rate_players(wk["lines"], min_apps)}
    for p in players_w:
        r = wr.get(p["player"], {})
        p.update({k: r.get(k) for k in ("score", "rating", "vs_ea", "tier", "rank", "rank_in_line", "strengths", "work_on", "eligible", "ea_rating")})
        p.update({k: v for k, v in r.items() if k.startswith("c_") or k in ("saves_pg", "goals_saved", "goals_saved_pg", "shots_faced", "conceded", "gk_apps")})
        if r.get("line"): p["line"] = r["line"]
    pool = sorted([p for p in players_w if p["apps"] >= min_apps and p["score"] is not None], key=lambda p: -p["score"])
    slots = {"goalkeeper": 1, "defender": 4, "midfielder": 3, "forward": 3}
    chosen = []
    for line, n in slots.items():
        chosen += [p | {"slot": line} for p in [q for q in pool if q["line"] == line][:n]]
    left = [p for p in pool if p["player"] not in {c["player"] for c in chosen}]
    # if too few players reached the match minimum, the best of the rest fill the team so it stays an eleven
    left += sorted([p for p in players_w if p["apps"] < min_apps and p["score"] is not None and p["line"] != "goalkeeper"], key=lambda p: -p["score"])
    for line, n in slots.items():
        if line == "goalkeeper": continue
        while sum(c["slot"] == line for c in chosen) < n and left:
            # prefer a player who plays that line, then the best player left
            i = next((k for k, q in enumerate(left) if q["line"] == line), 0)
            chosen.append(left.pop(i) | {"slot": line})
    potw = max(chosen, key=lambda p: p["score"]) if chosen else None
    # ranks within the week, for the "why" text
    def leader(stat, rows=players_w):
        best = max((p[stat] or 0) for p in rows) if rows else 0
        return best, {p["player"] for p in rows if (p[stat] or 0) == best and best > 0}
    leads = {k: leader(k) for k in ("goals", "assists", "motm", "tackles_won")}
    top_rating = max((p["avg_rating"] for p in pool), default=None)
    for c in chosen:
        why = [f"our rating {c['rating']:.1f} ({c['tier']}), EA rating {c['avg_rating']:.1f}"]
        if potw and c["player"] == potw["player"]: why.insert(0, "Player of the Week: the highest rating of the week")
        why.append(n_of(c['apps'], 'full-time match', 'full-time matches'))
        if c["slot"] == "goalkeeper" or c["line"] == "goalkeeper":
            if c.get("goals_saved") is not None: why.append(f"{c['goals_saved']:+.1f} goals saved compared with the AI keeper")
            if c["save_pct"] is not None: why.append(f"{c['save_pct']:.0f}% save rate ({n_of(c['saves'], 'save')})")
            if c["clean_sheets"]: why.append(n_of(c["clean_sheets"], "clean sheet"))
        if c["goals"] or c["assists"]:
            t = " and ".join(x for x in (n_of(c["goals"], "goal") if c["goals"] else "", n_of(c["assists"], "assist") if c["assists"] else "") if x)
            tags = [w for k, w in (("goals", "top scorer"), ("assists", "most assists")) if c["player"] in leads[k][1]]
            why.append(t + (f" ({', '.join(tags)} of the week)" if tags else ""))
        if c["motm"]: why.append(n_of(c["motm"], "Man of the Match award") + (" (most of the week)" if c["player"] in leads["motm"][1] else ""))
        if c["line"] in ("defender", "midfielder") and c["tackles_won"]:
            why.append(f"{n_of(c['tackles_won'], 'tackle')} won" + (" (most of the week)" if c["player"] in leads["tackles_won"][1] else ""))
        if c["pass_pct"] and c["pass_pct"] >= 80 and c["line"] != "goalkeeper": why.append(f"{c['pass_pct']:.0f}% passing")
        if c["win_pct"] is not None: why.append(f"won {c['win_pct']:.0f}% of their matches")
        why[0] = why[0][0].upper() + why[0][1:]
        if c["apps"] < min_apps and c["slot"] == c["line"]: why.append(f"only {n_of(c['apps'], 'full-time match', 'full-time matches')} this week, picked to complete the team")
        elif c["apps"] < min_apps: why.append(f"only {n_of(c['apps'], 'full-time match', 'full-time matches')} this week")
        if c["slot"] != c["line"]: why.append(f"picked {LINE_PLACE[c['slot']]} to complete the team (mostly played {LINE_PLACE[c['line']]})")
        totw_rows.append({k: c.get(k) for k in ("key", "week", "player", "line", "slot", "apps", "goals", "assists", "motm", "avg_rating", "save_pct", "clean_sheets", "tackles_won", "pass_pct", "score", "rating", "tier", "goals_saved", "saves")}
                         | {"player_of_week": bool(potw and c["player"] == potw["player"]), "why": "; ".join(why) + "."})
    wp_rows += players_w
    gf_, ga_ = sum(m["goals_for"] for m in comp), sum(m["goals_against"] for m in comp)
    week_rows.append({"week": wid, "label": label, "start": start.isoformat(), "end": end.isoformat(),
                      "matches": len(comp), "full_time": len(full), "practice": len(wk["matches"]) - len(comp),
                      "won": res["W"], "drawn": res["D"], "lost": res["L"], "win_pct": pct(res["W"], len(comp)),
                      "goals_for": gf_, "goals_against": ga_, "goal_diff": gf_ - ga_,
                      "forfeit_wins": sum(m["forfeit_by"] == "Opponent" for m in comp), "forfeit_losses": sum(m["forfeit_by"] == "EL Familia FC" for m in comp),
                      "members_used": len(agg), "avg_rating": round(sum(p["avg_rating"] * p["apps"] for p in players_w) / max(1, sum(p["apps"] for p in players_w)), 2) if players_w else None,
                      "player_of_week": potw["player"] if potw else None, "potw_line": potw["line"] if potw else None,
                      "types": ", ".join(f"{t} {n}" for t, n in sorted({m['type']: sum(x['type'] == m['type'] for x in comp) for m in comp}.items()))})
week_rows.sort(key=lambda w: w["week"])
save("weeks", week_rows, "One row per week (Monday to Sunday, India time): matches, record, goals, forfeits, members used and the Player of the Week.")
save("week_players", wp_rows, "Each member's stats per week over competitive full-time matches, with the score used to pick the Team of the Week.")
save("team_of_week", totw_rows, "Team of the Week for each week, a 4-3-3: a keeper, four defenders, three midfielders and three forwards, picked by score, with the reasons in words.")




rows = rate_players(lines, MIN_APPS)
save("player_ratings", rows, f"Each player's 0-100 rating and rank from competitive full-time matches (at least {MIN_APPS} to be ranked), using fixed targets per position: forwards on goals, assists, finishing, shots, passing and tackles; midfielders on assists, goals, passing, passes completed and tackling; defenders on tackling, passing, goals conceded and clean sheets (goals and assists do not count for defenders); goalkeepers on saves, goals saved against the AI keeper's record ({AI_CONV:.0%} of shots faced go in), save rate and clean sheets. Red cards cost points. EA's average match rating and rank are included for comparison.")



# ---- SAFA fixtures: El Familia FC's matches in the SAFA Pro League, read from playsafa.com/fixtures ----
SAFA_PATH = os.path.join(HERE, "safa.json")
if os.path.exists(SAFA_PATH) and SCOPE == "all":
    sf = json.load(open(SAFA_PATH))
    fetched = datetime.fromisoformat(sf["fetchedAt"].replace("Z", "+00:00"))
    MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
    IST_TZ = timezone(timedelta(hours=5, minutes=30))
    fx = []
    for raw in sf["rows"]:
        if raw.startswith("UNPARSED"): continue
        day, hm, md, status, home, score, away = raw.split("|")
        mon, dd = day.split()
        month = MONTHS[mon]
        # the page shows no year: a month more than five before the pull's month belongs to the next year
        year = fetched.year + (1 if month < fetched.month - 5 else 0)
        hh, mm = map(int, hm.split(":"))
        ko = datetime(year, month, int(dd), hh, mm, tzinfo=IST_TZ)
        home_game = home.strip().lower() == "el familia fc"
        gh, ga_ = score.split(":")
        played = status.upper() == "FT" and gh.isdigit() and ga_.isdigit()
        gf_ = gaa = None
        if played:
            h_, a_ = int(gh), int(ga_)
            gf_, gaa = (h_, a_) if home_game else (a_, h_)
        fx.append({"key": f"{year}-{month:02d}-{int(dd):02d} {hm} {home} v {away}", "matchday": int(md), "kickoff": ko.isoformat(),
                   "date": ko.strftime("%Y-%m-%d"), "day": ko.strftime("%a"), "time": hm, "home": home, "away": away,
                   "venue": "Home" if home_game else "Away", "opponent": away if home_game else home,
                   "status": "Played" if played else ("Live" if status.upper() == "LIVE" else "Upcoming"),
                   "goals_for": gf_ if played else None, "goals_against": gaa if played else None,
                   "result": (("W" if gf_ > gaa else "L" if gf_ < gaa else "D") if played else None),
                   "score": f"{gh}–{ga_}" if played else None,
                   "competition": sf.get("competition"), "fetched": sf["fetchedAt"]})
    fx.sort(key=lambda r: r["kickoff"])
    save("safa_fixtures", fx, f"El Familia FC's fixtures in the {sf.get('competition', 'SAFA league')}, from {sf['source']} (read {sf['fetchedAt']}). Times as shown on the site, India time.")



# ---- SAFA player stats: El Familia FC's players in the SAFA Pro League, read from playsafa.com ----
# safa_stats.json holds each squad player's SAFA profile (season totals) and the player lines from every
# played SAFA match page. SAFA names can differ from EA gamertags; ea_name links them where they clearly match.
STATS_PATH = os.path.join(HERE, "safa_stats.json")
if os.path.exists(STATS_PATH) and SCOPE == "all":
    st = json.load(open(STATS_PATH))
    # full player lines (shots, passes, tackles, saves, conceded, minutes) from the match pages' detail rows:
    # newer pulls keep them on each match; safa_stats_detail.json holds them for an older pull
    DET_PATH = os.path.join(HERE, "safa_stats_detail.json")
    det_by = {m["id"]: m["detail"] for m in st["matches"] if m.get("detail")}
    if os.path.exists(DET_PATH):
        for mid, d in json.load(open(DET_PATH))["detail"].items(): det_by.setdefault(mid, d)
    DF = "name pos rating mps g a sh pa pc tk tw red sv con min arch".split()
    det_tot = collections.defaultdict(lambda: collections.Counter())
    for mid, d in det_by.items():
        for x in d:
            r = dict(zip(DF, x.split("~")))
            if not any(r[k] not in ("", "0") for k in ("sh", "pa", "tk", "sv", "con", "min")): continue   # page had no detail for this player
            t = det_tot[r["name"]]; t["games"] += 1
            for k in ("sh", "sv", "con", "pa", "pc", "tk", "tw", "min"): t[k] += int(float(r[k] or 0))
            if r["pos"] == "GK": t["gk"] += 1
    norm = lambda x: "".join(ch for ch in x.lower() if ch.isalnum())
    ea_names = {norm(r[0]): r[0] for r in D["members"]}

    def num(x):
        try: return float(str(x).replace("%", ""))
        except (TypeError, ValueError): return None

    # match each SAFA match to its fixture for the date, venue and kick-off
    fx_by = {}
    if os.path.exists(SAFA_PATH):
        for r in json.load(open(os.path.join(OUT, "safa_fixtures.json")))["rows"]:
            fx_by[(norm(r["home"]), norm(r["away"]))] = r
    sm_rows, spm_rows = [], []
    for m in st["matches"]:
        f = fx_by.get((norm(m["home"]), norm(m["away"])), {})
        home_game = norm(m["home"]) == norm(st["club"])
        hs, as_ = (int(x) for x in m["score"].split("-"))
        gf, ga = (hs, as_) if home_game else (as_, hs)
        opp = m["away"] if home_game else m["home"]
        md = int((re.search(r"MATCHDAY (\d+)", m["hdr"]) or [0, 0])[1])
        side = (lambda k: (m["st"].get(k, [None, None])[0 if home_game else 1], m["st"].get(k, [None, None])[1 if home_game else 0]))
        motm_name, motm_team = (m["motm"].split(" · ") + ["", ""])[:2]
        best = max((x.split("~") for x in m["ours"]), key=lambda r: float(r[2]), default=None)
        sm_rows.append({"match_id": m["id"], "matchday": md, "date": f.get("date"), "kickoff": f.get("kickoff"), "time": f.get("time"),
                        "venue": "Home" if home_game else "Away", "opponent": opp, "goals_for": gf, "goals_against": ga,
                        "score": f"{gf}–{ga}", "result": "W" if gf > ga else "L" if gf < ga else "D",
                        "shots_for": num(side("SHOTS")[0]), "shots_against": num(side("SHOTS")[1]),
                        "pass_pct_for": num(side("PASS ACCURACY")[0]), "pass_pct_against": num(side("PASS ACCURACY")[1]),
                        "tackles_won_for": num(side("TACKLES WON")[0]), "tackles_won_against": num(side("TACKLES WON")[1]),
                        "saves_for": num(side("SAVES")[0]), "saves_against": num(side("SAVES")[1]),
                        "red_cards_for": num(side("RED CARDS")[0]), "red_cards_against": num(side("RED CARDS")[1]),
                        "motm": motm_name, "motm_team": motm_team, "motm_ours": norm(motm_team) == norm(st["club"]),
                        "our_best": best[0] if best else None, "our_best_rating": float(best[2]) if best else None,
                        "players_used": len(m["ours"])})
        dmap = {}
        for x in det_by.get(m["id"], []):
            r = dict(zip(DF, x.split("~")))
            if any(r[k] not in ("", "0") for k in ("sh", "pa", "tk", "sv", "con", "min")): dmap[r["name"]] = r
        for line in m["ours"]:
            name, pos, rating, mps, g, a = line.split("~")
            d = dmap.get(name)
            dn = lambda k: int(float(d[k])) if d and d[k] not in ("", None) else None
            spm_rows.append({"key": f"{m['id']}-{name}", "match_id": m["id"], "matchday": md, "date": f.get("date"), "kickoff": f.get("kickoff"),
                             "opponent": opp, "venue": "Home" if home_game else "Away", "score": f"{gf}–{ga}",
                             "result": "W" if gf > ga else "L" if gf < ga else "D", "player": name, "ea_name": ea_names.get(norm(name)),
                             "position": pos, "rating": float(rating), "mps": num(mps), "goals": int(g), "assists": int(a),
                             "motm": norm(name) == norm(motm_name), "archetype": d["arch"] if d else None,
                             "minutes": dn("min"), "shots": dn("sh"), "passes": dn("pa"), "passes_completed": dn("pc"),
                             "pass_pct": round(100 * dn("pc") / dn("pa"), 1) if d and dn("pa") else None,
                             "tackles": dn("tk"), "tackles_won": dn("tw"),
                             "saves": dn("sv") if pos == "GK" else None, "conceded": dn("con") if pos == "GK" else None})
    sm_rows.sort(key=lambda r: (r["kickoff"] or "", r["match_id"]))
    spm_rows.sort(key=lambda r: (r["kickoff"] or "", r["player"].lower()))

    sp_rows = []
    for pl in st["players"]:
        so, top = pl["so"], pl["top"]
        games = int(num(top.get("GAMES")) or 0)
        lines_ = [r for r in spm_rows if r["player"] == pl["n"]]
        mps_vals = [r["mps"] for r in lines_ if r["mps"] is not None]
        arch = pl["arch"]
        if "ARCHETYPE USAGE~ATT~MID~DEF~GK~" in arch: arch = arch.split("ARCHETYPE USAGE~ATT~MID~DEF~GK~")[1]
        if "~RANK~" in arch or "VIEW ALL" in arch: arch = ""
        pairs = lambda t: [(t.split("~")[i], t.split("~")[i + 1]) for i in range(0, len(t.split("~")) - 1, 2)] if t else []
        tackles, tpct = num(so.get("Tackles")) or 0, num(so.get("Tackle %")) or 0
        dt = det_tot[pl["n"]] if pl["n"] in det_tot else collections.Counter()
        if not games and lines_:
            # SAFA's profile page came back empty for this player: count from their lines on our match pages instead
            games = len(lines_)
            so = {"Minutes Played": dt["min"], "Avg Rating": round(sum(r["rating"] for r in lines_) / games, 1),
                  "Goals": sum(r["goals"] for r in lines_), "Assists": sum(r["assists"] for r in lines_),
                  "Passes": dt["pa"], "Pass Completion": round(100 * dt["pc"] / dt["pa"], 1) if dt["pa"] else None,
                  "Saves": dt["sv"], "Red Cards": 0}
            top = {"MOTMS": sum(r["motm"] for r in lines_)}
            tackles, tpct = dt["tk"], round(100 * dt["tw"] / dt["tk"], 1) if dt["tk"] else 0
        sp_rows.append({"player": pl["n"], "ea_name": ea_names.get(norm(pl["n"])), "positions": pl["p"],
                        "position_usage": ", ".join(f"{a} {b}" for a, b in pairs(pl["pos"])), "main_position": (pairs(pl["pos"]) or [("", "")])[0][0],
                        "archetype": ", ".join(f"{a} {b}" for a, b in pairs(arch)), "rank": pl["r"] or None,
                        "games": games, "minutes": int(num(so.get("Minutes Played")) or 0), "avg_rating": num(so.get("Avg Rating")),
                        "avg_mps": round(sum(mps_vals) / len(mps_vals), 1) if mps_vals else None,
                        "best_rating": max((r["rating"] for r in lines_), default=None),
                        "goals": int(num(so.get("Goals")) or 0), "assists": int(num(so.get("Assists")) or 0),
                        "ga_pg": round((num(so.get("Goals")) or 0 + 0) / games + (num(so.get("Assists")) or 0) / games, 2) if games else None,
                        "motm": int(num(top.get("MOTMS")) or 0), "tackles": int(tackles), "tackle_pct": tpct,
                        "tackles_won": round(tackles * tpct / 100), "passes": int(num(so.get("Passes")) or 0),
                        "pass_pct": num(so.get("Pass Completion")), "saves": int(num(so.get("Saves")) or 0),
                        "clean_sheets": int(num(so.get("Clean Sheets")) or 0), "red_cards": int(num(so.get("Red Cards")) or 0),
                        "shots": det_tot[pl["n"]]["sh"] if pl["n"] in det_tot else None,
                        "shots_pg": round(det_tot[pl["n"]]["sh"] / det_tot[pl["n"]]["games"], 1) if det_tot[pl["n"]]["games"] else None,
                        "conceded": det_tot[pl["n"]]["con"] if det_tot[pl["n"]]["gk"] else None,
                        "save_pct": round(100 * det_tot[pl["n"]]["sv"] / (det_tot[pl["n"]]["sv"] + det_tot[pl["n"]]["con"]), 1)
                            if det_tot[pl["n"]]["gk"] and det_tot[pl["n"]]["sv"] + det_tot[pl["n"]]["con"] else None,
                        "matches_in_data": len(lines_), "fetched": st["fetchedAt"]})
    sp_rows.sort(key=lambda r: (-(r["games"] > 0), -(r["avg_rating"] or 0)))
    save("safa_players", sp_rows, f"Each El Familia FC squad player's SAFA Pro League totals from their playsafa.com profile (read {st['fetchedAt']}), plus average SAFA match performance score (MPS), best rating, shots, and goals conceded and save rate for keepers from the match pages.")
    save("safa_player_matches", spm_rows, "Every El Familia FC player's line in each played SAFA match: position, SAFA rating, MPS, goals, assists, and (where SAFA recorded them) minutes, shots, passes, tackles, and saves and goals conceded for keepers, from playsafa.com match pages.")
    save("safa_matches", sm_rows, "Team stats for each played SAFA match, ours and the opponent's: shots, pass accuracy, tackles won, saves, red cards, Man of the Match and our best-rated player.")


# ---- SAFA opponent scouting ----
# safa_opponents/<team id>.json comes from safa_opponent_snippet.js (club overview, stats, squad and every played match
# with both sides' player lines). safa_opponents/notes.json holds the written scouting report for each opponent.
OPP_DIR = os.path.join(HERE, "safa_opponents")
if os.path.isdir(OPP_DIR) and SCOPE == "all":
    notes = json.load(open(os.path.join(OPP_DIR, "notes.json"))) if os.path.exists(os.path.join(OPP_DIR, "notes.json")) else {}
    LINE = {"GK": "GK", "CB": "D", "LCB": "D", "RCB": "D", "LB": "D", "RB": "D", "LWB": "D", "RWB": "D",
            "CDM": "DM", "LDM": "DM", "RDM": "DM", "CM": "M", "LCM": "M", "RCM": "M", "LM": "M", "RM": "M",
            "CAM": "AM", "LAM": "AM", "RAM": "AM", "ST": "F", "LS": "F", "RS": "F", "CF": "F", "LF": "F", "RF": "F", "LW": "F", "RW": "F"}
    def formation(ps):
        c = collections.Counter(LINE.get(p, "M") for p in ps)
        return "-".join(str(c[k]) for k in ("D", "DM", "M", "AM", "F") if c[k])
    FIELDS = "name pos rating mps g a sh pa pc tk tw red sv con min arch".split()
    numf = lambda v: float(v) if v not in ("", "-", None) else None
    ot_rows, om_rows, op_rows, ol_rows = [], [], [], []
    for fn in sorted(os.listdir(OPP_DIR)):
        if not re.fullmatch(r"\d+\.json", fn): continue
        od = json.load(open(os.path.join(OPP_DIR, fn))); team, tid = od["team"], od["teamId"]
        ov, stl = od["overview"], od["stats"]
        # SAFA labels come in caps on some club pages and mixed case on others, so match them case-insensitively
        def after(L, lab, k=1):
            i = next((j for j, x in enumerate(L) if x.upper() == lab.upper()), None)
            return L[i + k] if i is not None and i + k < len(L) else None
        def manager_of(L):
            m = after(L, "MANAGER")
            if m: return m
            return next((x[8:].strip() for x in L if x.upper().startswith("MANAGER ")), None)
        # latest formation from the overview: "FORMATION: 3-1-4-2 | MANAGER: X", then name / "# POS" pairs
        fi = next((i for i, x in enumerate(ov) if x.upper().startswith("FORMATION:")), None)
        latest_form = ov[fi].split("|")[0].split(":")[1].strip() if fi is not None else None
        latest_vs = ov[fi - 1][3:] if fi is not None and ov[fi - 1].startswith("vs ") else None
        slots = []
        if fi is not None:
            k = fi + 1
            while k + 1 < len(ov):
                if ov[k + 1].startswith("# "): slots.append((ov[k], ov[k + 1][2:])); k += 2
                elif re.fullmatch(r"[A-Z0-9]{1,2}", ov[k]) and k + 2 < len(ov) and ov[k + 2].startswith("# "): k += 1   # stray club badge
                else: break
        tbl_pos = next((x.split(":")[1].strip() for x in ov if x.startswith("Position:")), None)
        # matches: our view of each game from the opponent's side
        per = collections.defaultdict(lambda: collections.defaultdict(float)); ppos = collections.defaultdict(collections.Counter); parch = {}
        res = collections.Counter(); gf = ga = 0
        for m in sorted(od["matches"], key=lambda m: int(m["id"])):
            home = m["home"] == team; side = 0 if home else 1
            st = {k.upper(): v for k, v in m["st"].items()}
            us_t = next(t for t in m["teams"] if t["team"] == team); them_t = next(t for t in m["teams"] if t["team"] != team)
            h, a = map(int, m["score"].split("-")); f, g = (h, a) if home else (a, h); gf += f; ga += g
            r = "W" if f > g else "L" if f < g else "D"; res[r] += 1
            rows = [dict(zip(FIELDS, x.split("~"))) for x in us_t["rows"]]
            orow = [dict(zip(FIELDS, x.split("~"))) for x in them_t["rows"]]
            ki = lambda k, i: numf((st.get(k) or [None, None])[i].rstrip("%")) if st.get(k) else None
            when = m.get("when", "")
            try: dt = datetime.strptime(when.title().replace(" @ ", " "), "%b %d, %Y %I:%M %p")
            except ValueError: dt = None
            om_rows.append({"team_id": tid, "match_id": m["id"], "date": dt.strftime("%Y-%m-%d") if dt else None,
                            "matchday": int(re.search(r"MATCHDAY (\d+)", m["hdr"]).group(1)) if re.search(r"MATCHDAY (\d+)", m["hdr"]) else None,
                            "opponent": them_t["team"], "venue": "Home" if home else "Away", "score": f"{f}-{g}", "result": r,
                            "formation": formation([x["pos"] for x in rows]), "opp_formation": formation([x["pos"] for x in orow]),
                            "shots_for": ki("SHOTS", side), "shots_against": ki("SHOTS", 1 - side),
                            "pass_pct_for": ki("PASS ACCURACY", side), "pass_pct_against": ki("PASS ACCURACY", 1 - side),
                            "tackles_won_for": ki("TACKLES WON", side), "tackles_won_against": ki("TACKLES WON", 1 - side),
                            "saves": ki("SAVES", side), "motm": m.get("motm", ""),
                            "scorers": ", ".join(f"{x['name']}{' ×' + x['g'] if int(x['g']) > 1 else ''}" for x in rows if int(x["g"] or 0)),
                            "conceded_to": ", ".join(f"{x['name']} ({x['pos']}){' ×' + x['g'] if int(x['g']) > 1 else ''}" for x in orow if int(x["g"] or 0))})
            for x in rows:
                p = per[x["name"]]; p["apps"] += 1; ppos[x["name"]][x["pos"]] += 1; parch[x["name"]] = x["arch"]
                p["rating"] += numf(x["rating"]) or 0
                if numf(x["mps"]) is not None: p["mps"] += numf(x["mps"]); p["mps_n"] += 1
                for k in ("g", "a", "sh", "pa", "pc", "tk", "tw", "sv", "con", "min"): p[k] += numf(x[k]) or 0
        for name, p in per.items():
            n = p["apps"]; sq = od["squad"].get(name, "")
            car = re.search(r"(\d+) Apps (\d+) Goals (\d+) Assists", sq)
            main = ppos[name].most_common(1)[0][0]
            op_rows.append({"team_id": tid, "player": name, "main_position": main, "positions": ", ".join(f"{k} {v}" for k, v in ppos[name].most_common()),
                            "line": LINE.get(main, "M"), "archetype": parch.get(name, ""), "apps": int(n),
                            "avg_rating": round(p["rating"] / n, 2), "avg_mps": round(p["mps"] / p["mps_n"], 1) if p["mps_n"] else None,
                            "goals": int(p["g"]), "assists": int(p["a"]), "shots": int(p["sh"]),
                            "passes": int(p["pa"]), "pass_pct": round(100 * p["pc"] / p["pa"], 1) if p["pa"] else None,
                            "tackles": int(p["tk"]), "tackles_won": int(p["tw"]), "tackle_pct": round(100 * p["tw"] / p["tk"], 1) if p["tk"] else None,
                            "saves": int(p["sv"]) if main == "GK" else None, "conceded": int(p["con"]) if main == "GK" else None,
                            "save_pct": round(100 * p["sv"] / (p["sv"] + p["con"]), 1) if main == "GK" and p["sv"] + p["con"] else None,
                            "career_apps": int(car.group(1)) if car else None, "career_goals": int(car.group(2)) if car else None,
                            "career_assists": int(car.group(3)) if car else None,
                            "in_latest_xi": name in [a for a, _ in slots]})
        op_rows.sort(key=lambda r: (r["team_id"], -r["apps"], -r["avg_rating"]))
        # pitch slots for the latest formation; same-position players spread across the width in listed order
        X = {"GK": .06, "D": .24, "DM": .41, "M": .56, "AM": .72, "F": .88}
        SIDE = {"L": .14, "R": .86}
        groups = collections.defaultdict(list)
        for pl, pos in slots: groups[LINE.get(pos, "M")].append((pl, pos))
        avg_r = {r["player"]: r["avg_rating"] for r in op_rows if r["team_id"] == tid}
        for ln, items in groups.items():
            wide = [(pl, pos) for pl, pos in items if pos[0] in "LR" and pos not in ("LCB", "RCB", "LCM", "RCM", "LDM", "RDM", "LAM", "RAM", "LS", "RS")]
            mid = [it for it in items if it not in wide]
            # full-backs sit a little higher than the centre-backs; wide midfielders higher still
            for pl, pos in wide: ol_rows.append({"team_id": tid, "player": pl, "position": pos, "x": round(X[ln] + (.08 if ln in ("M", "AM") else .04 if ln == "D" else 0), 3), "y": SIDE[pos[0]], "avg_rating": avg_r.get(pl)})
            lo, hi = (.37, .63) if wide and ln == "D" and len(mid) == 2 else (.3, .7) if wide or ln in ("F", "DM", "AM") else (.2, .8)
            for i, (pl, pos) in enumerate(mid):
                y = .5 if len(mid) == 1 else lo + (hi - lo) * i / (len(mid) - 1)
                ol_rows.append({"team_id": tid, "player": pl, "position": pos, "x": X[ln], "y": round(y, 3), "avg_rating": avg_r.get(pl)})
        ms = [r for r in om_rows if r["team_id"] == tid]
        mean = lambda k: round(sum(r[k] for r in ms if r[k] is not None) / max(1, sum(1 for r in ms if r[k] is not None)), 1)
        forms = collections.Counter(r["formation"] for r in ms)
        nt = notes.get(str(tid), {})
        nxt = next((x for x in json.load(open(os.path.join(OUT, "safa_fixtures.json")))["rows"] if x.get("opponent") == team and x.get("status") != "Played"), None) \
            if os.path.exists(os.path.join(OUT, "safa_fixtures.json")) else None
        ot_rows.append({"team_id": tid, "team": team, "url": f"https://playsafa.com/teams/{tid}", "fetched": od["fetchedAt"],
                        "manager": manager_of(ov), "club_ranking": after(ov, "ALL TIME CLUB RANKING"), "table_position": tbl_pos,
                        "latest_formation": latest_form, "latest_vs": latest_vs,
                        "formations_used": ", ".join(f"{k} ×{v}" for k, v in forms.most_common()),
                        "played": len(ms), "wins": res["W"], "draws": res["D"], "losses": res["L"], "goals_for": gf, "goals_against": ga,
                        "form": "".join(r["result"] for r in sorted(ms, key=lambda r: (r["date"] or "", r["match_id"]))[-5:]),
                        "shots_for": mean("shots_for"), "shots_against": mean("shots_against"),
                        "pass_pct_for": mean("pass_pct_for"), "pass_pct_against": mean("pass_pct_against"),
                        "tackles_won_for": mean("tackles_won_for"), "tackles_won_against": mean("tackles_won_against"),
                        "alltime_played": int(after(stl, "MATCHES PLAYED") or 0), "alltime_wins": int(after(stl, "RECORD") or 0),
                        "alltime_draws": int(after(stl, "WINS") or 0), "alltime_losses": int(after(stl, "DRAWS") or 0),
                        "alltime_goals": after(stl, "GOALS"), "alltime_win_rate": after(stl, "WIN RATE"),
                        "next_vs_us": nxt, "notes_written": nt.get("written"), "for_match": nt.get("for_match"), "summary": nt.get("summary"),
                        "how_they_play": nt.get("how_they_play", []), "strengths": nt.get("strengths", []), "weaknesses": nt.get("weaknesses", []),
                        "expect": nt.get("expect", []), "game_plan": nt.get("game_plan", []), "player_jobs": nt.get("player_jobs", []),
                        "key_players": nt.get("key_players", [])})
    # next opponent first (soonest kickoff against us), then the rest by when they were scouted, newest first
    ot_rows.sort(key=lambda r: r["fetched"] or "", reverse=True)
    ot_rows.sort(key=lambda r: (r["next_vs_us"] is None, (r["next_vs_us"] or {}).get("kickoff") or ""))
    save("safa_opp_teams", ot_rows, "Scouting summary for each SAFA opponent we've analysed: club details, latest formation, this season's record and team averages from playsafa.com, plus the written scouting report.")
    save("safa_opp_matches", om_rows, "Every played SAFA match of each analysed opponent, from their side: score, formation used, shots, pass accuracy, tackles won, saves, their scorers and who scored against them.")
    save("safa_opp_players", op_rows, "Each analysed opponent's players this SAFA season, from the match pages: positions, archetype, average rating and MPS, goals, assists, shots, passing, tackling, keeper saves, plus career totals from the squad page.")
    save("safa_opp_lineup", ol_rows, "Each analysed opponent's latest formation from their club page, with pitch positions for drawing (x: own goal to opponent's goal, y: left to right).")
