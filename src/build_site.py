"""
build_site.py: build the interactive D3 page from web/template.html.

    python src/build_site.py      -> data/epl_connections.html  (open in a browser)

The page gets club-season squad lists (~25k memberships) rather than the ~259k
teammate links. The browser works the links out from the squads with the same
overlap rule as build_graph.py, which keeps the file small.
"""

import json
from pathlib import Path

import pandas as pd

from build_graph import INPUT, OUT_DIR

TEMPLATE = Path("web/template.html")
OUTPUT = OUT_DIR / "epl_connections.html"

SHORT_NAMES = {
    "Brighton and Hove Albion": "Brighton",
    "Manchester City": "Man City",
    "Manchester United": "Man United",
    "Queens Park Rangers": "QPR",
    "Sheffield Wednesday": "Sheffield Wed",
    "Sheffield United": "Sheffield Utd",
    "Tottenham Hotspur": "Tottenham",
    "West Bromwich Albion": "West Brom",
    "West Ham United": "West Ham",
    "Wolverhampton Wanderers": "Wolves",
}


def short_club(name: str) -> str:
    return SHORT_NAMES.get(name) or name.removeprefix("AFC ").removesuffix(" AFC").removesuffix(" FC")


def site_data() -> dict:
    df = pd.read_csv(INPUT).drop_duplicates(["player_id", "club_id", "season_start"])
    names = df.sort_values("season_start").groupby("player_id")["player"].last()
    index = {pid: i for i, pid in enumerate(names.index)}
    clubs = df.drop_duplicates("club_id").set_index("club_id")["club"].map(short_club)
    club_index = {cid: i for i, cid in enumerate(clubs.index)}

    squads, dates = [], {}
    for (cid, year), g in df.groupby(["club_id", "season_start"]):
        s = len(squads)
        squads.append([club_index[cid], int(year), [index[p] for p in g.player_id]])
        for r in g[g.from_date.notna() | g.to_date.notna()].itertuples():
            dates[f"{s}:{index[r.player_id]}"] = [
                r.from_date if pd.notna(r.from_date) else "",
                r.to_date if pd.notna(r.to_date) else "",
            ]
    return {
        "players": [[int(pid), name] for pid, name in names.items()],
        "clubs": clubs.tolist(),
        "squads": squads,   # [club, season start year, [player indexes]]
        "dates": dates,     # "squad:player" -> [arrived, left], mid-season moves only
    }


if __name__ == "__main__":
    data = site_data()
    # "<" is escaped so no name could close the <script> tag early.
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", blob)
    OUT_DIR.mkdir(exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8")
    print(f"Saved {OUTPUT} ({OUTPUT.stat().st_size / 1e6:.1f} MB, {len(data['players']):,} players)")
