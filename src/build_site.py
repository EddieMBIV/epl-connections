"""
build_site.py: build the interactive D3 page from web/template.html.

    python src/build_site.py             -> data/epl_connections.html  (open in a browser)
    python src/build_site.py --no-logos  -> data/epl_connections_public.html, without the
                                            trademarked crests, for publishing

The page gets club-season squad lists (~25k memberships) rather than the ~259k
teammate links. The browser works the links out from the squads with the same
overlap rule as build_graph.py, which keeps the file small.
"""

import argparse
import base64
import json
from pathlib import Path

import pandas as pd

from build_graph import INPUT, OUT_DIR

TEMPLATE = Path("web/template.html")
OUTPUT = OUT_DIR / "epl_connections.html"
PUBLIC_OUTPUT = OUT_DIR / "epl_connections_public.html"  # --no-logos
STATS = OUT_DIR / "stats.json"  # from stats.py; without it the Statistics tab is hidden
LOGO_DIR = Path("raw/logos")  # from fetch_logos.py; the page works without it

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


# Club colors, lightened where needed to show up on the dark page. Keyed by short name.
COLORS = {
    "Arsenal": "#ef4444", "Aston Villa": "#b0476f", "Barnsley": "#e5484d", "Birmingham City": "#3b82f6",
    "Blackburn Rovers": "#4f8ff7", "Blackpool": "#f97316", "Bolton Wanderers": "#5b7fd6",
    "Bournemouth": "#d9363e", "Bradford City": "#c2703d", "Brentford": "#e5383b", "Brighton": "#3b8eea",
    "Burnley": "#a3476b", "Cardiff City": "#3b7de0", "Charlton Athletic": "#e0403f", "Chelsea": "#3f6ff0",
    "Coventry City": "#7cc4f0", "Crystal Palace": "#4a7be8", "Derby County": "#d4d4d4",
    "Everton": "#4169e1", "Fulham": "#e6e6e6", "Huddersfield Town": "#5aa9e6", "Hull City": "#f59e0b",
    "Ipswich Town": "#4b74e0", "Leeds United": "#f2d544", "Leicester City": "#3f7ff0",
    "Liverpool": "#dc2f3e", "Luton Town": "#f78f1e", "Man City": "#7cc3ee", "Man United": "#e0342b",
    "Middlesbrough": "#e04545", "Newcastle United": "#c9c9c9", "Norwich City": "#f5e03b",
    "Nottingham Forest": "#e53935", "Oldham Athletic": "#4a90d9", "Portsmouth": "#4a6ee0",
    "QPR": "#5b8def", "Reading": "#4f7fe0", "Sheffield Utd": "#ee4040", "Sheffield Wed": "#4f86e8",
    "Southampton": "#e8463f", "Stoke City": "#e6484f", "Sunderland": "#ec3b3f", "Swansea City": "#e8e8e8",
    "Swindon Town": "#d63c3c", "Tottenham": "#aab6d8", "Watford": "#fbe13a", "West Brom": "#6b86c9",
    "West Ham": "#b1506b", "Wigan Athletic": "#3f82e0", "Wimbledon": "#f0d23c", "Wolves": "#fdb913",
}


def short_club(name: str) -> str:
    return SHORT_NAMES.get(name) or name.removeprefix("AFC ").removesuffix(" AFC").removesuffix(" FC")


def logo(club_id) -> str:
    """The club's crest as an inline image, or "" if it hasn't been downloaded."""
    path = LOGO_DIR / f"{club_id}.png"
    if not path.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def site_data(logos: bool = True) -> dict:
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
        "clubIds": [int(c) for c in clubs.index],
        "stats": json.loads(STATS.read_text(encoding="utf-8")) if STATS.exists() else None,
        "colors": [COLORS.get(c, "#999999") for c in clubs],
        "logos": [logo(cid) if logos else "" for cid in clubs.index],
        "plLogo": logo("premier_league") if logos else "",
        "squads": squads,   # [club, season start year, [player indexes]]
        "dates": dates,     # "squad:player" -> [arrived, left], mid-season moves only
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-logos", action="store_true", help="leave out club and league logos")
    args = parser.parse_args()
    output = PUBLIC_OUTPUT if args.no_logos else OUTPUT
    data = site_data(logos=not args.no_logos)
    # "<" is escaped so no name could close the <script> tag early.
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", blob)
    OUT_DIR.mkdir(exist_ok=True)
    output.write_text(html, encoding="utf-8")
    print(f"Saved {output} ({output.stat().st_size / 1e6:.1f} MB, {len(data['players']):,} players)")
