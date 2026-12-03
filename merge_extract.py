"""Merge an EA extract into the club's match history.

Usage:
  python3 merge_extract.py --init                 # build history.json + latest.json from data.js and opp_extract.json
  python3 merge_extract.py path/to/extract.json   # add new matches from an extract made by refresh_snippet.js

history.json keeps every match ever pulled, keyed by EA match id, and never drops one: EA only lists
about the last 10 matches per type, so anything older survives only here. latest.json holds the
club, member and career totals from the newest extract, which EA keeps up to date itself.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
HIST, LATEST = os.path.join(HERE, "history.json"), os.path.join(HERE, "latest.json")
SNAPSHOT_KEYS = ["fetchedAt", "clubId", "info", "overall", "lb", "positionCount", "MH", "members", "careerH", "career", "playoffAchievements"]


def load(p, default=None):
    return json.load(open(p)) if os.path.exists(p) else default


def forfeit_flags(m):
    """EA's forfeit flags, when the extract has them: [we won by forfeit, they won by forfeit, our result code, theirs]."""
    f = m[12] if len(m) > 12 else None
    return {"usWonByForfeit": bool(f[0]), "oppWonByForfeit": bool(f[1]), "usResultCode": f[2], "oppResultCode": f[3]} if f else None


def record(m, fetched_at):
    mid, mtype, ts, gf, ga, rc, opp, au, ao, players, opp_id, opp_players = m[:12]
    r = {"type": mtype, "timestamp": ts, "gf": gf, "ga": ga, "rcode": rc, "opponent": opp,
         "aggUs": au, "aggOpp": ao, "players": players, "oppClubId": opp_id, "oppPlayers": opp_players,
         "firstSeen": fetched_at}
    if forfeit_flags(m):
        r["forfeit"] = forfeit_flags(m)
    return r


def merge(extract, hist, latest):
    for k in ("PH", "AH", "OH"):
        if hist.get(k) and hist[k] != extract[k]:
            sys.exit(f"Column list {k} changed; update the history format before merging.")
        hist[k] = extract[k]
    added = [m[0] for m in extract["matches"] if m[0] not in hist["matches"]]
    for m in extract["matches"]:
        hist["matches"].setdefault(m[0], record(m, extract["fetchedAt"]))
        # backfill EA's forfeit flags onto matches saved before they were collected
        if forfeit_flags(m) and "forfeit" not in hist["matches"][m[0]]:
            hist["matches"][m[0]]["forfeit"] = forfeit_flags(m)
    # a slim extract carries flags for already-saved matches separately: {matchId: [usWon, oppWon, usCode, oppCode]}
    for mid, f in (extract.get("forfeitFlags") or {}).items():
        if mid in hist["matches"] and "forfeit" not in hist["matches"][mid]:
            hist["matches"][mid]["forfeit"] = forfeit_flags([None] * 12 + [f])
    opp = {str(c["clubId"]): c for c in (latest or {}).get("oppClubs", [])}
    opp.update({str(c["clubId"]): c for c in extract["oppClubs"]})
    new_latest = {k: extract[k] for k in SNAPSHOT_KEYS}
    new_latest["oppClubs"] = list(opp.values())
    hist["lastMerged"] = extract["fetchedAt"]
    return added, new_latest


def init():
    s = open(os.path.join(HERE, "data.js")).read()
    D = json.loads(s[s.index("{"):s.rstrip().rstrip(";").rindex("}") + 1])
    X = json.load(open(os.path.join(HERE, "opp_extract.json")))
    extract = {k: D[k] for k in SNAPSHOT_KEYS if k in D}
    extract.update({"PH": D["PH"], "AH": D["AH"], "OH": X["OH"], "oppClubs": X["oppClubs"],
                    "playoffAchievements": X["playoffAchievements"]})
    extract["matches"] = [m + [X["opp"][m[0]]["clubId"], X["opp"][m[0]]["players"]] for m in D["matches"]]
    return extract


if __name__ == "__main__":
    hist = load(HIST, {"matches": {}})
    latest = load(LATEST)
    if sys.argv[1:] == ["--init"]:
        extract = init()
    else:
        extract = json.load(open(sys.argv[1]))
    added, latest = merge(extract, hist, latest)
    json.dump(hist, open(HIST, "w"), ensure_ascii=False)
    json.dump(latest, open(LATEST, "w"), ensure_ascii=False)
    print(f"history: {len(hist['matches'])} matches ({len(added)} new)")
    for mid in added:
        m = hist["matches"][mid]
        print("  +", mid, m["type"], m["opponent"], f"{m['gf']}-{m['ga']}")
