# Refreshing the EL Familia FC site

Public site: https://ameypethkar-netizen.github.io/el-familia-fc/
Repository: https://github.com/ameypethkar-netizen/el-familia-fc
EA club: EL Familia FC, club id 679640, platform `common-gen5` (PS5/PC crossplay).

A scheduled task runs this every night at 1 AM while the Mac, the Claude app and Chrome are open.
EA blocks scripted requests, so the pull has to run inside a Chrome tab on www.ea.com.

## Steps

0. **SAFA fixtures.** In Chrome, open https://playsafa.com/fixtures and run the contents of `safa_snippet.js`.
   Save the page text (the JSON starting with `{"source"`) as `safa.json`, then
   `python3 check_safa.py safa.json <rows> <checksum>` with the numbers it returned.
0b. **SAFA player stats.** Needs Chrome signed in to playsafa.com (Discord): since Dec 2026 SAFA hides player pages,
   squads and club stats from signed-out visitors. On any playsafa.com page, run the contents of `safa_stats_snippet.js` (10-30 s).
   Save the page text (the JSON starting with `{"source"`) as `safa_stats.json`, then
   `python3 check_safa_stats.py safa_stats.json <checksum>`. Re-run if it reports incomplete matches.
   The pull now also keeps each player's full match lines (shots, passes, tackles, saves, conceded, minutes) on every
   match, for the shots and save-rate columns on SAFA → Our players. `safa_stats_detail.json` holds those lines for the
   14 Dec 2026 pull, made before the snippet kept them.

0c. **Opponent scouting (before a SAFA match).** On any playsafa.com page, set `TEAM_ID`/`TEAM` at the top of
   `safa_opponent_snippet.js` (ids are in the /teams/<id> links) and run it. Save the page text as
   `safa_opponents/<team id>.json`, then `python3 check_safa_opponent.py safa_opponents/<team id>.json <checksum>`.
   The written report for that opponent goes in `safa_opponents/notes.json` under the team id; the tables and
   the lineup update by themselves from the saved file. They show on SAFA → Opponent analysis.

1. **Pull.** In Chrome, open https://www.ea.com/games/ea-sports-fc/clubs/overview and run the contents
   of `refresh_snippet.js` in the page. It writes the full extract into the page as text and returns
   `{bytes, matches, lines, fingerprint}`.
2. **Save.** Read the page text (the JSON after the page header) and save it as `extracts/<YYYY-MM-DD>.json`.
3. **Check.** `python3 check_extract.py extracts/<date>.json <matches> <lines> <fingerprint>`, using the
   numbers from step 1. Stop if it prints MISMATCH: the saved copy differs from what EA returned.
4. **Publish.** `sh update.sh extracts/<date>.json`. It merges new matches into `history.json` (never
   dropping old ones), rebuilds `docs/`, commits and pushes. GitHub Pages updates within a minute or two.
   It prints `NO CHANGES` if there was nothing new.

## Rules the build applies

- Matches against **Vipera FC**, or with our own members on the other side, are **Practice**
  (internal attack vs defence). They're listed but left out of records and averages.
- "Ended early" matches (under ~83 minutes) are left out of averages and form.
- A 120-minute match is labelled extra time; its score may include a shootout.
- EA lists only about 10 matches per type, so a refresh must run before 10 more of any type are played.

## Setup notes

- `.tools/gh` is the GitHub CLI (signed in as ameypethkar-netizen); git uses it for credentials.
- The earlier Claude-hosted dashboard is no longer updated; the GitHub Pages site is the live one.
