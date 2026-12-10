"""
wikipedia_transfers.py: collect dated transfer and loan moves (in and out) from
Wikipedia club-season pages, keyed by Transfermarkt player id.

Used to fix the 2024-25+ Kaggle snapshots (see kaggle_squads.py). Steps:
  1. Download each club's season page through the MediaWiki API, cached under
     raw/wikipedia/<season>/ (skipped if already there). Max 1 request every 3 seconds.
  2. Parse every table that has a Date column, a Player column and a
     To/From-style column. Tables use rowspan (one date shared by several rows),
     so they are expanded into a full grid first.
  3. Map each player's Wikipedia article to their Transfermarkt id through
     Wikidata (property P2446). Players without one are reported and skipped,
     never matched by name.
"""

import json
import re
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

RAW_DIR = Path("raw/wikipedia")
ID_CACHE = RAW_DIR / "_tm_ids.json"
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
DELAY_SECONDS = 3.0  # Wikipedia throttled us at ~1 request/2s without contact info

session = requests.Session()
session.headers["User-Agent"] = ("epl-connections/0.1 (https://github.com/EddieMBIV/epl-connections; student project) "
                             f"python-requests/{requests.__version__}")

# Kaggle club name -> English Wikipedia club article.
CLUB_ARTICLES = {
    "AFC Bournemouth": "AFC Bournemouth",
    "Arsenal FC": "Arsenal F.C.",
    "Aston Villa": "Aston Villa F.C.",
    "Brentford FC": "Brentford F.C.",
    "Brighton and Hove Albion": "Brighton & Hove Albion F.C.",
    "Burnley FC": "Burnley F.C.",
    "Chelsea FC": "Chelsea F.C.",
    "Coventry City": "Coventry City F.C.",
    "Crystal Palace": "Crystal Palace F.C.",
    "Everton FC": "Everton F.C.",
    "Fulham FC": "Fulham F.C.",
    "Hull City": "Hull City A.F.C.",
    "Ipswich Town": "Ipswich Town F.C.",
    "Leeds United": "Leeds United F.C.",
    "Leicester City": "Leicester City F.C.",
    "Liverpool FC": "Liverpool F.C.",
    "Manchester City": "Manchester City F.C.",
    "Manchester United": "Manchester United F.C.",
    "Newcastle United": "Newcastle United F.C.",
    "Nottingham Forest": "Nottingham Forest F.C.",
    "Southampton FC": "Southampton F.C.",
    "Sunderland AFC": "Sunderland A.F.C.",
    "Tottenham Hotspur": "Tottenham Hotspur F.C.",
    "West Ham United": "West Ham United F.C.",
    "Wolverhampton Wanderers": "Wolverhampton Wanderers F.C.",
}

OUT_HEADERS = {"to", "transferred to", "loaned to", "destination", "new club", "to club"}
IN_HEADERS = {"from", "transferred from", "loaned from", "previous club", "from club"}
DATE_RE = re.compile(r"(\d{1,2})\s+([A-Z][a-z]+)\s+(\d{4})")


def season_title(start_year: int, article: str) -> str:
    """2024, 'Arsenal F.C.' -> '2024–25 Arsenal F.C. season' (en dash, as Wikipedia uses)."""
    return f"{start_year}–{str(start_year + 1)[-2:]} {article} season"


def _api_get(url: str, params: dict) -> dict:
    resp = session.get(url, params={**params, "format": "json"}, timeout=30)
    if resp.status_code in (403, 429):
        raise SystemExit(f"Got {resp.status_code} from {url}. Stop and try again later.")
    resp.raise_for_status()
    time.sleep(DELAY_SECONDS)
    return resp.json()


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def fetch_season_page(start_year: int, club: str) -> str | None:
    """Return the page HTML (cached), or None if Wikipedia has no such page."""
    title = season_title(start_year, CLUB_ARTICLES[club])
    path = RAW_DIR / f"{start_year}-{start_year + 1}" / (title.replace(" ", "_") + ".html")
    missing = path.with_suffix(".missing")
    if path.exists():
        return path.read_text(encoding="utf-8")
    if missing.exists():
        return None

    data = _api_get(WIKI_API, {"action": "parse", "page": title, "prop": "text", "redirects": 1})
    path.parent.mkdir(parents=True, exist_ok=True)
    if "error" in data:
        missing.write_text(data["error"].get("code", "error"), encoding="utf-8")
        return None
    html = data["parse"]["text"]["*"]
    path.write_text(html, encoding="utf-8")
    return html


# ---------------------------------------------------------------------------
# Parse
# ---------------------------------------------------------------------------
def _table_grid(table) -> list[list]:
    """Expand a table into rows of cells, copying rowspan/colspan cells into every slot they cover."""
    grid, pending = [], {}  # pending: col -> (cell, rows_left)
    for tr in table.find_all("tr"):
        row, col = [], 0
        cells = iter(tr.find_all(["th", "td"], recursive=False))
        while True:
            if col in pending:
                cell, left = pending[col]
                row.append(cell)
                pending[col] = (cell, left - 1) if left > 1 else None
                if pending[col] is None:
                    del pending[col]
                col += 1
                continue
            cell = next(cells, None)
            if cell is None:
                break
            span = int(re.sub(r"\D", "", cell.get("colspan", "1")) or 1)
            rows = int(re.sub(r"\D", "", cell.get("rowspan", "1")) or 1)
            for _ in range(span):
                row.append(cell)
                if rows > 1:
                    pending[col] = (cell, rows - 1)
                col += 1
        grid.append(row)
    return grid


def _parse_date(text: str):
    m = DATE_RE.search(text)
    if not m:
        return None
    try:
        return datetime.strptime(" ".join(m.groups()), "%d %B %Y").date()
    except ValueError:
        return None


def _player_link(cell) -> str | None:
    """Wikipedia article title of the player in a cell (ignoring flag icons and red links)."""
    for a in cell.find_all("a", href=True):
        if a.find_parent(class_="flagicon") or not a["href"].startswith("/wiki/"):
            continue
        title = a.get("title") or a["href"][6:].replace("_", " ")
        if ":" in a["href"][6:]:  # File:, Help: etc.
            continue
        return title
    return None


def parse_transfer_tables(html: str) -> list[dict]:
    """Every dated player move on the page: direction ('in'/'out'), date, wiki title, name."""
    soup = BeautifulSoup(html, "lxml")
    moves = []
    for table in soup.find_all("table"):
        grid = _table_grid(table)
        if not grid:
            continue
        header = [c.get_text(" ", strip=True).lower().rstrip(".") for c in grid[0]]
        # Clubs label columns differently: "Date"/"Date from", "Player"/"Name".
        i_date = next((i for i, h in enumerate(header) if h in ("date", "date from")), None)
        i_player = next((i for i, h in enumerate(header) if h in ("player", "name")), None)
        if i_date is None or i_player is None:
            continue
        if any(h in OUT_HEADERS or h == "subsequent club" for h in header):
            direction = "out"
        elif any(h in IN_HEADERS for h in header):
            direction = "in"
        elif "club" in header:
            # Neutral "Club" column (e.g. Southampton): use the section heading instead.
            heading = table.find_previous(["h2", "h3", "h4"])
            words = set(re.findall(r"[a-z]+", heading.get_text(" ", strip=True).lower())) if heading else set()
            if words & {"out", "released", "departures", "outgoing"}:
                direction = "out"
            elif words & {"in", "arrivals", "incoming"}:
                direction = "in"
            else:
                continue
        else:
            continue
        for row in grid[1:]:
            if len(row) <= max(i_date, i_player):
                continue
            date = _parse_date(row[i_date].get_text(" ", strip=True))
            title = _player_link(row[i_player])
            name = row[i_player].get_text(" ", strip=True)
            moves.append({"direction": direction, "date": date, "wiki_title": title, "name": name})
    return moves


# ---------------------------------------------------------------------------
# Wikipedia title -> Transfermarkt id
# ---------------------------------------------------------------------------
def resolve_tm_ids(titles: set[str]) -> dict[str, int | None]:
    """Map Wikipedia article titles to Transfermarkt player ids via Wikidata (cached)."""
    cache = json.loads(ID_CACHE.read_text(encoding="utf-8")) if ID_CACHE.exists() else {}
    todo = sorted(t for t in titles if t not in cache)

    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        data = _api_get(WIKI_API, {"action": "query", "prop": "pageprops", "ppprop": "wikibase_item",
                                   "titles": "|".join(batch), "redirects": 1})["query"]
        # Follow normalisation and redirects back to the title we asked about.
        alias = {t: t for t in batch}
        for key in ("normalized", "redirects"):
            for r in data.get(key, []):
                for orig, cur in list(alias.items()):
                    if cur == r["from"]:
                        alias[orig] = r["to"]
        qid_of = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in data["pages"].values()}
        qids = {t: qid_of.get(alias[t]) for t in batch}

        wanted = sorted({q for q in qids.values() if q})
        claims = {}
        if wanted:
            ents = _api_get(WIKIDATA_API, {"action": "wbgetentities", "ids": "|".join(wanted),
                                           "props": "claims"})["entities"]
            for q, ent in ents.items():
                tm = ent.get("claims", {}).get("P2446", [])
                vals = [c["mainsnak"].get("datavalue", {}).get("value") for c in tm]
                vals = [int(v) for v in vals if v and str(v).isdigit()]
                claims[q] = vals[0] if len(set(vals)) == 1 else None  # 0 or several ids -> unknown
        for t in batch:
            cache[t] = claims.get(qids[t]) if qids[t] else None
        ID_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")

    return {t: cache.get(t) for t in titles}


# ---------------------------------------------------------------------------
# All moves for a set of (season, club) pages
# ---------------------------------------------------------------------------
def collect_moves(pages: list[tuple[int, str]]) -> pd.DataFrame:
    """Moves from the given (start_year, club) pages, with Transfermarkt ids attached."""
    rows, missing_pages = [], []
    for year, club in pages:
        html = fetch_season_page(year, club)
        if html is None:
            missing_pages.append(season_title(year, CLUB_ARTICLES[club]))
            continue
        for mv in parse_transfer_tables(html):
            rows.append({**mv, "page_season": year, "club": club})
    if missing_pages:
        print(f"  No Wikipedia page for: {missing_pages}")

    moves = pd.DataFrame(rows)
    titles = set(moves["wiki_title"].dropna())
    ids = resolve_tm_ids(titles)
    moves["player_id"] = moves["wiki_title"].map(ids).astype("Int64")
    return moves
