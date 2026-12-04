# EPL Connections Map — data feasibility notes (Dec 2026)

## Goal
Graph of Premier League players; an edge = two players were on the same club in the same PL season. Enables "six degrees" shortest paths, most-connected player, etc.

## Sources checked
- **openfootball/england** — public domain. Match results for every season 2000-01 → 2026-27. Squad lists only for 2023-24 (all 20 clubs) and 2014-15 (5 clubs). Not enough on its own for teammate edges; useful for results/club names.
- **FBref** — per-club, per-season "Standard Stats" pages back to 1992-93 listing every player who appeared, with minutes. Best single source for full history. Rate limit: 10 requests/min (blocked up to a day if exceeded). ~34 seasons x 20 clubs ≈ 680 pages ≈ 70+ min polite crawl; cache raw HTML locally.
- **Kaggle "All Premier League Team And Players (1992-2024)"** (samoilovmikhail) — ready-made player lists per season; good seed / cross-check, stops at 2024.
- **dcaribou/transfermarkt-datasets** — appearances + game lineups, weekly refresh, mostly 2012+. Enables a stricter edge: "played in the same match".

## Design decisions to make
- Edge definition: same club-season (loose) vs. shared minutes on pitch (strict).
- Count registered-but-never-played players? (FBref lists appearances only.)
- Player IDs: use source IDs (FBref player id), never names — many duplicates (e.g. multiple "Gabriel").

## Proposed stack
Python: requests/BeautifulSoup (or pandas.read_html) → tidy `player_club_season.csv` → networkx graph → BFS shortest path, centrality → interactive front end (pyvis for quick look; sigma.js / D3 for a polished page).
