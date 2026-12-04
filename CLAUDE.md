# EPL Connections Map

Map every Premier League player (1992-93 → present) as a node; connect two players
if they were on the same club in the same PL season. Use it for "six degrees"
shortest paths, most-connected players, and an interactive visualization.

Prefer Python; explain non-obvious steps briefly.

## Layout
- `src/fbref_scrape.py` — downloads FBref league + club-season pages into `raw/`
  (cached, skipped if present), then parses to `player_club_season.csv`.
- `docs/data-feasibility.md` — data source research and open design decisions. Read it
  before changing data sources.
- `raw/` — cached HTML (git-ignored). Never delete it without asking.

## Rules
- FBref limit: max 10 requests/minute. Keep DELAY_SECONDS >= 7. On a 403/429, stop;
  never add workarounds to evade rate limiting or bot detection.
- Always parse from the `raw/` cache; don't re-download to fix parsing bugs.
- Key players by FBref `player_id`, never by name (names collide).
- Test scraping on a single season (set LAST_SEASON = FIRST_SEASON) before full runs.

## Planned next steps
1. Validate scraper on 1992-93; full download.
2. `src/build_graph.py`: group by (club_id, season) → teammate edges in networkx;
   store edge attributes (club, seasons shared).
3. `shortest_path(player_a, player_b)` with fuzzy name lookup → explain the chain.
4. Centrality stats (degree, closeness) → "most connected PL player".
5. Interactive viz: pyvis first, then D3/sigma.js page.

## Setup
python -m venv .venv && source .venv/bin/activate   (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
