"""
fbref_scrape.py — Build a player/club/season table for every Premier League season.

Stage 1 (download): fetch each league-season page and each club-season page from
FBref, caching raw HTML under raw/. Already-cached pages are skipped, so the
script can be stopped and restarted at any time.

Stage 2 (parse): read the cached HTML and write player_club_season.csv with one
row per player per club per season.

FBref allows max 10 requests/minute; we sleep 7s between requests to stay safe.
"""

import re
import time
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

BASE = "https://fbref.com"
RAW_DIR = Path("raw")
DELAY_SECONDS = 7          # 60 / 7 ≈ 8.5 requests per minute
FIRST_SEASON = 1992        # 1992-1993 was the first PL season
LAST_SEASON = 2025         # 2025-2026 (latest completed / in-progress season)

session = requests.Session()
session.headers["User-Agent"] = "EPL-connections student project (contact: your-email)"


def season_str(start_year: int) -> str:
    """1992 -> '1992-1993'."""
    return f"{start_year}-{start_year + 1}"


def fetch(url: str, path: Path) -> str:
    """Return HTML for url, downloading only if it's not already cached at path."""
    if path.exists():
        return path.read_text(encoding="utf-8")

    resp = session.get(url, timeout=30)
    if resp.status_code in (403, 429):
        # Rate-limited or blocked: stop rather than hammer the site.
        raise SystemExit(f"Got {resp.status_code} on {url}. Stop and try again later.")
    resp.raise_for_status()

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(resp.text, encoding="utf-8")
    time.sleep(DELAY_SECONDS)  # be polite only after a real network request
    return resp.text


# ---------------------------------------------------------------------------
# Stage 1: download
# ---------------------------------------------------------------------------
def download_all() -> None:
    for year in range(FIRST_SEASON, LAST_SEASON + 1):
        season = season_str(year)
        league_url = f"{BASE}/en/comps/9/{season}/{season}-Premier-League-Stats"
        league_html = fetch(league_url, RAW_DIR / season / "_league.html")

        # Squad links look like /en/squads/<8-char id>/<season>/<Club-Name>-Stats
        pattern = rf'href="(/en/squads/([0-9a-f]{{8}})/{season}/[^"]+)"'
        club_links = dict()  # club_id -> url (dict removes duplicate links)
        for href, club_id in re.findall(pattern, league_html):
            club_links.setdefault(club_id, BASE + href)

        print(f"{season}: {len(club_links)} clubs")
        for club_id, url in club_links.items():
            fetch(url, RAW_DIR / season / f"{club_id}.html")


# ---------------------------------------------------------------------------
# Stage 2: parse
# ---------------------------------------------------------------------------
def parse_club_page(html: str, season: str, club_id: str) -> list[dict]:
    """Extract one row per player from the 'Standard Stats' table."""
    # FBref hides some tables inside HTML comments; strip the markers first.
    html = html.replace("<!--", "").replace("-->", "")
    soup = BeautifulSoup(html, "lxml")

    # Club name is in the page title, e.g. "1992-1993 Coventry City Stats, ..."
    title = soup.title.get_text() if soup.title else ""
    club = re.sub(rf"^{season}\s+", "", title.split(" Stats")[0]).strip()

    # Table id is usually 'stats_standard_9' (9 = Premier League comp id).
    table = soup.find("table", id=re.compile(r"^stats_standard"))
    if table is None:
        print(f"  WARNING: no standard stats table for {season} {club_id}")
        return []

    rows = []
    for tr in table.select("tbody tr"):
        th = tr.find("th", attrs={"data-stat": "player"})
        if th is None or not th.get("data-append-csv"):
            continue  # skips header rows repeated mid-table and squad totals

        def cell(stat):
            td = tr.find("td", attrs={"data-stat": stat})
            return td.get_text(strip=True) if td else ""

        rows.append({
            "player_id": th["data-append-csv"],   # stable FBref player id
            "player": th.get_text(strip=True),
            "club_id": club_id,
            "club": club,
            "season": season,
            "position": cell("position"),
            "minutes": cell("minutes").replace(",", ""),
        })
    return rows


def parse_all() -> pd.DataFrame:
    rows = []
    for path in sorted(RAW_DIR.glob("*/*.html")):
        if path.name == "_league.html":
            continue
        season, club_id = path.parent.name, path.stem
        rows.extend(parse_club_page(path.read_text(encoding="utf-8"), season, club_id))

    df = pd.DataFrame(rows)
    df["minutes"] = pd.to_numeric(df["minutes"], errors="coerce").fillna(0).astype(int)
    return df


if __name__ == "__main__":
    download_all()
    df = parse_all()
    df.to_csv("player_club_season.csv", index=False)
    print(f"Saved {len(df):,} rows, {df.player_id.nunique():,} unique players")
