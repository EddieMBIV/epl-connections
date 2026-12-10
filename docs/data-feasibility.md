# EPL Connections Map — data feasibility notes (Dec 2026)

## Goal
Graph of Premier League players; an edge = two players were on the same club in the same PL season. Enables "six degrees" shortest paths, most-connected player, etc.

## Sources checked
- **openfootball/england** — public domain. Match results for every season 2000-01 → 2026-27. Squad lists only for 2023-24 (all 20 clubs) and 2014-15 (5 clubs). Not enough on its own for teammate edges; useful for results/club names.
- **FBref** — per-club, per-season "Standard Stats" pages back to 1992-93 listing every player who appeared, with minutes. Rate limit: 10 requests/min (blocked up to a day if exceeded). **Dec 2026: returned 403 on the very first request (automated access blocked), so not used.**
- **Kaggle "All Premier League Team And Players (1992-2024)"** (samoilovmikhail, version 5) — **chosen as the main source.** Transfermarkt squad lists, one CSV per club per season, Transfermarkt player and team ids, no minutes. Despite the title it covers 1992-93 → 2026-27 (folder `Season_YYYY` = season starting YYYY). Checked quality:
  - 1992-93 → 2023-24: complete full-season squads (mid-season movers listed at both clubs, e.g. Torres 2010-11, Ronaldo 2022-23).
  - 2024-25 onward: squad snapshots. Missing mid-season and some end-of-season leavers (Walker, Durán, Alexander-Arnold in 2024-25); includes some players who joined after the season (Cherki, Reijnders at Man City 2024-25). `joinedOn` is overwritten on later moves, so it can't be trusted for older seasons.
- **Wikipedia club-season pages** — used to correct 2024-25 onward. The dated "Transfers out"/"Loaned out" tables give the missing leavers. Table headers vary by club ("Player"/"Name", "Date"/"Date from", neutral "Club" column), and some pages include academy and women's tables. Players are mapped to Transfermarkt ids through Wikidata P2446. The API throttled us (429) at ~1 request/2s with a generic User-Agent; fine at 1 request/3s with the repo URL in the User-Agent.
- **Wikidata club spells (P54)** — tested as a squad source for Man City 2024-25; too noisy (stale open-ended spells, missing players). Used only for the Transfermarkt id lookup.
- **dcaribou/transfermarkt-datasets** — appearances + game lineups, weekly refresh, mostly 2012+. Enables a stricter edge: "played in the same match".

## Design decisions
- Edge definition: same club-season, registered squad (decided by the data: Kaggle has no minutes). A stricter "played in the same match" edge would need transfermarkt-datasets (2012+ only).
- Registered-but-never-played players: included (they're in the squad lists).
- Departures between 15 Aug and the end of the window count as squad members for that season (e.g. Gallagher, Chelsea 2024-25).
- Player IDs: Transfermarkt ids, never names — many duplicates (e.g. multiple "Gabriel").

## Proposed stack
Python: requests/BeautifulSoup (or pandas.read_html) → tidy `player_club_season.csv` → networkx graph → BFS shortest path, centrality → interactive front end (pyvis for quick look; sigma.js / D3 for a polished page).
