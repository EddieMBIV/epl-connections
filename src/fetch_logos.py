"""
fetch_logos.py: download each club's crest from its Wikipedia article.

    python src/fetch_logos.py      -> raw/logos/<club_id>.png and premier_league.png  (skipped if present)

Crests are trademarks, and most are on Wikipedia under fair use, not a free
license. They stay in git-ignored folders: check before publishing a page with them.
"""

import time
from pathlib import Path

import pandas as pd

from build_graph import INPUT
from wikipedia_transfers import CLUB_ARTICLES, DELAY_SECONDS, WIKI_API, _api_get, session

LOGO_DIR = Path("raw/logos")
WIDTH = 250  # one of Wikimedia's standard thumbnail widths

# Clubs whose article isn't simply "<name> F.C.".
ARTICLES = {
    **CLUB_ARTICLES,
    "Wimbledon FC": "Wimbledon F.C.",
    "Cardiff City": "Cardiff City F.C.",
    "Swansea City": "Swansea City A.F.C.",
    "Huddersfield Town": "Huddersfield Town A.F.C.",
    "Bradford City": "Bradford City A.F.C.",
    "Oldham Athletic": "Oldham Athletic A.F.C.",
}


def article(club: str) -> str:
    return ARTICLES.get(club) or club.removesuffix(" FC") + " F.C."


if __name__ == "__main__":
    clubs = pd.read_csv(INPUT).drop_duplicates("club_id").set_index("club_id")["club"]
    LOGO_DIR.mkdir(parents=True, exist_ok=True)
    todo = {cid: article(c) for cid, c in clubs.items() if not (LOGO_DIR / f"{cid}.png").exists()}

    if not (LOGO_DIR / "premier_league.png").exists():
        todo["premier_league"] = "Premier League"

    titles, urls = sorted(set(todo.values())), {}
    for i in range(0, len(titles), 50):
        q = _api_get(WIKI_API, {"action": "query", "prop": "pageimages", "piprop": "thumbnail", "pilimit": 50,
                                "pithumbsize": WIDTH, "pilicense": "any", "redirects": 1,
                                "titles": "|".join(titles[i:i + 50])})["query"]
        back = {r["to"]: r["from"] for r in q.get("redirects", [])}
        for p in q["pages"].values():
            if "thumbnail" in p:
                urls[back.get(p["title"], p["title"])] = p["thumbnail"]["source"]

    for cid, title in todo.items():
        if title not in urls:
            print(f"  no image for {title}")
            continue
        resp = session.get(urls[title], timeout=30)
        if resp.status_code in (403, 429):
            raise SystemExit(f"Got {resp.status_code} on {urls[title]}. Stop and try again later.")
        resp.raise_for_status()
        (LOGO_DIR / f"{cid}.png").write_bytes(resp.content)
        print(f"  {title}: {urls[title].rsplit('/', 1)[-1]} ({len(resp.content) // 1024} KB)")
        time.sleep(DELAY_SECONDS)
