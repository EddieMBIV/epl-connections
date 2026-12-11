# EPL Connections Map

Map every Premier League player (1992-93 → present) as a node; connect two players
if they were on the same club in the same PL season. Use it for "six degrees"
shortest paths, most-connected players, and an interactive visualization.

Prefer Python; explain non-obvious steps briefly.

## Data pipeline
Run `python src/build_dataset.py` from the project root → `player_club_season.csv`
(one row per player per club per PL season; git-ignored).
- `src/kaggle_squads.py` — loads the Kaggle Transfermarkt squad lists (samoilovmikhail,
  pinned to version 5 via kagglehub). Complete for 1992-93 → 2023-24; from 2024-25 on
  each season is a squad snapshot (misses mid-season leavers, includes some later joiners).
- `src/wikipedia_transfers.py` — dated transfer/loan tables from Wikipedia club-season
  pages; Wikipedia article → Transfermarkt id via Wikidata (P2446). Cached in
  `raw/wikipedia/`.
- `src/build_dataset.py` — Kaggle + corrections for 2024-25 onward: drops late joiners
  without evidence, adds leavers (15 Aug → 1 Jul) who were in the prior-season squad or
  arrived that season. Added rows only for clubs in the PL that season. Also writes
  from_date/to_date (2024-25 on) for mid-season arrivals and departures.
- `src/build_graph.py` — `python src/build_graph.py` → `data/` (git-ignored): teammate
  edges (weight = club-seasons shared), players, `graph.pkl`. Pairs whose dates never
  overlapped are skipped.
- `src/paths.py` — `python src/paths.py "Alan Shearer" "Erling Haaland"`. Shortest
  path; ties broken by most shared club-seasons. Name lookup ignores accents/case and
  lists candidates when ambiguous (pass a player_id to pick one).
- `src/build_site.py` + `web/template.html` — `python src/build_site.py` →
  `data/epl_connections.html`, the interactive D3 page. Edit the template, not the output.
  `--no-logos` → `data/epl_connections_public.html`, the version to publish.
  Its path finder and overlap rule mirror `paths.py`/`build_graph.py`; keep them in sync.
- `src/stats.py` — summary statistics → `data/stats.json` for the page's Statistics tab.
  Run after build_graph.py and before build_site.py.
- `src/fetch_logos.py` — club crests from Wikipedia → `raw/logos/`, inlined into the page
  for the club network. Trademarked/fair-use: never commit them; check before publishing.
- `src/viz_pyvis.py` — `python src/viz_pyvis.py "James Milner"` → quick pyvis network of
  one player's closest teammates.
- `src/fbref_scrape.py` — original FBref scraper. Unused: FBref returned 403 on the
  first request (Dec 2026). Kept for reference.
- `docs/data-feasibility.md` — data source research and design decisions. Read it
  before changing data sources.
- `raw/` — cached downloads (git-ignored). Never delete it without asking.

An edge means "registered at the same club in the same PL season" (squad lists
include unused players), not "played together".

## Rules
- On a 403/429 from any site, stop; never add workarounds to evade rate limiting or
  bot detection.
- Wikipedia/Wikidata API: keep DELAY_SECONDS >= 3 and the User-Agent with the repo URL
  (Wikimedia policy; we were throttled without it).
- FBref (if ever retried): max 10 requests/minute, DELAY_SECONDS >= 7, test on a single
  season (LAST_SEASON = FIRST_SEASON) before full runs.
- Always parse from the `raw/` cache; don't re-download to fix parsing bugs.
- Key players and clubs by Transfermarkt id, never by name (names collide). Players
  from Wikipedia without a Transfermarkt id are skipped, never name-matched.

## Planned next steps
1. ~~Build player_club_season.csv~~ (done, Dec 2026).
2. ~~`src/build_graph.py`~~ (done).
3. ~~Shortest path with name lookup~~ (done, `src/paths.py`).
4. ~~Centrality stats~~ (done, `src/centrality.py` → `data/centrality.csv`, ~5 min).
5. ~~Interactive viz~~ (done, pyvis + D3 page).

## Setup
python -m venv .venv && source .venv/bin/activate   (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
