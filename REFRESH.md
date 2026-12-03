# Refreshing the EL Familia FC dashboard

Dashboard: https://claude.ai/artifact/Uyd3PYg4FgbWmiCG9ZF9nX
EA club: EL Familia FC, club id 679640, platform `common-gen5` (PS5/PC crossplay).

EA's stats service blocks scripts, so the pull runs inside a signed-in Chrome tab on www.ea.com.

## Steps

1. **Get the history.** Use `history.json` and `latest.json` in this folder. If they're missing
   (for example, a new session), download the backups stored in the dashboard itself (see below).
2. **Pull.** In Chrome, open https://www.ea.com/games/ea-sports-fc/clubs/overview and run
   `refresh_snippet.js` in the page. It writes the full extract into the page as text.
3. **Save.** Read the page text and save it as `extracts/<date>.json`.
4. **Merge.** `python3 merge_extract.py extracts/<date>.json`. It adds new matches to
   `history.json`, never removes old ones, and updates `latest.json`.
5. **Build.** `python3 build_data.py` writes `out/*.json`.
6. **Publish.** Upload each changed `out/*.json`, `history.json` and `latest.json` as assets to the
   dashboard. Point each `datasets/<id>` document's `source.url` at its new asset and update its
   `updated.at`, then delete the replaced assets.
7. Report any figures that changed.

## Backups in the dashboard (update these ids on every refresh)

- history.json: `/_blob/32356733f162e4587d2b4f07bbcb9a39`
- latest.json: `/_blob/2d3c5561ce18d8dd655e3072f78c7f2e`

## Rules the build applies

- Matches against **Vipera FC**, or any match with our own members on the other side, are
  **Practice** (internal attack vs defence). They're listed but left out of records and averages.
- "Ended early" matches (under ~83 minutes) are left out of averages and form.
- A 120-minute match is labelled extra time; its score may include a shootout.
- Refresh at least every ~10 matches of any one type, or EA will drop matches before they're saved.
