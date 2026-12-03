# EL Familia FC · Club Stats

A fan-made stats dashboard for **EL Familia FC**, a Pro Club in FC 27 (PS5/PC crossplay).

It shows:

- **Team:** record, division, form, goal difference and team stats against opponents
- **Players:** stats for the club, leaders, and recent form
- **Goalkeeping:** saves and save types, and how the team does with a member in goal against the AI keeper
- **Player focus:** one player's numbers for the club and for other clubs
- **Every match:** both teams' stats and every player's line
- **Match log:** every player's line from every saved match
- **Opponents:** each club met, how strong it is, and our record against it

## How it works

It's a static site with no server, so it runs on GitHub Pages or any static host.

- `docs/`: the website GitHub Pages serves.
  - `docs/index.html` is the page. It draws everything in the browser with [d3](https://d3js.org).
  - `docs/assets/dash-lite.js` loads the data files and redraws the page when they arrive.
  - `docs/data/*.json` are the datasets, each `{rows, meta}`.
- `history.json`: every match ever pulled. EA only lists about the last 10 matches of each type, so the history keeps them after EA drops them.
- `latest.json`: club, member and career totals from the newest pull.
- `refresh_snippet.js`: pulls the club's stats from EA's public Pro Clubs pages. It runs in a browser tab on ea.com, because EA blocks scripted requests.
- `merge_extract.py`: adds new matches from a pull to `history.json`.
- `build_data.py`: turns the history into the datasets.
- `build_site.py`: assembles `docs/`.
- `index.html` and `site_src/`: the page source and the small runtime it uses.

## Refreshing

1. Run `refresh_snippet.js` in a browser tab on www.ea.com and save the page text as `extracts/<date>.json`.
2. `python3 merge_extract.py extracts/<date>.json`
3. `python3 build_data.py`
4. `python3 build_site.py`
5. Commit and push. GitHub Pages updates in a minute or two.

Refresh before the club plays 10 more matches of any one type, or the oldest will drop off EA before they're saved.

## Notes

- Matches against **Vipera FC** are the club's internal practice games (attack vs defence). They're listed, but left out of records and averages.
- Player names are public EA gamertags, shown as they appear on EA's Pro Clubs pages.

## Licence and disclaimer

Code and data files are released under the MIT licence (see `LICENSE`).

This is a fan project. It is not affiliated with, endorsed by or sponsored by Electronic Arts. EA SPORTS FC and related names are trademarks of their owners.
