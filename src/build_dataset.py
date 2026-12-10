"""
build_dataset.py: build player_club_season.csv (one row per player per club per
Premier League season) from the Kaggle squad lists, with the 2024-25+ seasons
corrected using Wikipedia transfer tables.

Why the correction (see kaggle_squads.py): from 2024-25 on, Kaggle has a snapshot
of each squad, not the full season. So for those seasons only:
  * DROP players listed as joining after the season ended (joined after 1 June),
    unless there's other evidence they were there that season: in the club's
    squad the season before, or Wikipedia shows them arriving during the season.
  * ADD players who left during the season (15 Aug to 1 Jul) according to
    Wikipedia, if the same evidence holds. That evidence check keeps out academy
    players loaned to lower-league clubs, who were never in the first-team squad.

Players are keyed by Transfermarkt id. Run from the project root:
    python src/build_dataset.py
"""

from datetime import date

import pandas as pd

from kaggle_squads import load_kaggle
from wikipedia_transfers import collect_moves

FILL_SEASONS = (2024, 2025, 2026)  # start years of the snapshot seasons
OUTPUT = "player_club_season.csv"


def departure_season(d: date) -> int | None:
    """Season a departure belongs to. 15 Aug-31 Dec -> that season; 1 Jan-1 Jul -> the
    season ending that year. Departures 2 Jul-14 Aug are pre-season: no season."""
    if (d.month, d.day) >= (8, 15):
        return d.year
    if (d.month, d.day) <= (7, 1):
        return d.year - 1
    return None


def arrival_season(d: date) -> int:
    """Season an arrival belongs to. 1 Jun onwards counts as the next season."""
    return d.year if d.month >= 6 else d.year - 1


def wikipedia_pages(kg: pd.DataFrame) -> list[tuple[int, str]]:
    """Season pages to read: each club's page for every fill season, plus the next
    season's page (end-of-contract departures dated 30 Jun/1 Jul are listed there)."""
    last = kg["season_start"].max()
    pages = set()
    for s in FILL_SEASONS:
        for club in kg.loc[kg.season_start == s, "club"].unique():
            pages.add((s, club))
            if s + 1 <= last:
                pages.add((s + 1, club))
    return sorted(pages)


def add_tenure_dates(df: pd.DataFrame, moves: pd.DataFrame) -> pd.DataFrame:
    """Add from_date / to_date: when the player was at the club within the season.

    Only for FILL_SEASONS, where Wikipedia gives dated moves: from_date = arrival
    date if they arrived during the season, to_date = departure date if they left
    during it. Blank means "whole season" (always the case before 2024-25, where
    there are no reliable dates). If the dates contradict each other (e.g. loaned
    out in August and recalled in January), both are left blank: whole season.
    """
    key = ["player_id", "club_id", "season_start"]
    m = moves[moves.season_start.isin(FILL_SEASONS)]
    arr = m[m.direction == "in"].groupby(key)["date"].min().rename("from_date")
    dep = m[m.direction == "out"].groupby(key)["date"].max().rename("to_date")
    df = df.merge(arr, on=key, how="left").merge(dep, on=key, how="left")

    # Arrivals before the season started (e.g. 1 July signings) are just "whole season".
    season_start = pd.to_datetime(df.season_start.astype(str) + "-08-01").dt.date
    df.loc[df.from_date.notna() & (df.from_date <= season_start), "from_date"] = None
    bad = df.from_date.notna() & df.to_date.notna() & (df.to_date < df.from_date)
    df.loc[bad, ["from_date", "to_date"]] = None
    return df


def build() -> tuple[pd.DataFrame, dict]:
    kg = load_kaggle()
    club_ids = kg.drop_duplicates("club").set_index("club")["club_id"]

    moves = collect_moves(wikipedia_pages(kg))
    moves = moves.dropna(subset=["player_id", "date"]).copy()
    moves["player_id"] = moves["player_id"].astype(int)
    moves["club_id"] = moves["club"].map(club_ids)
    moves["season_start"] = [
        departure_season(d) if dr == "out" else arrival_season(d)
        for d, dr in zip(moves["date"], moves["direction"])
    ]
    moves = moves.dropna(subset=["season_start"]).astype({"season_start": int})

    present = set(zip(kg.player_id, kg.club_id, kg.season_start))
    arrived = set(zip(*moves.loc[moves.direction == "in", ["player_id", "club_id", "season_start"]].T.values))

    def has_evidence(p, c, s):
        return (p, c, s - 1) in present or (p, c, s) in arrived

    # 1. Drop wrongly included late joiners (fill seasons only).
    season_end = pd.to_datetime((kg["season_start"] + 1).astype(str) + "-06-01")
    late = kg["season_start"].isin(FILL_SEASONS) & (kg["joined_on"] >= season_end)
    keep_late = [has_evidence(p, c, s) for p, c, s in zip(kg.player_id, kg.club_id, kg.season_start)]
    drop_mask = late & ~pd.Series(keep_late, index=kg.index)
    dropped = kg[drop_mask]
    rows = kg[~drop_mask].assign(source="kaggle")

    # 2. Add mid-season and end-of-season leavers missing from the snapshot.
    # Only club-seasons that were in the Premier League (a relegated club's later
    # departures happened in the Championship).
    pl = set(zip(kg.club_id, kg.season_start))
    out = moves[(moves.direction == "out") & moves.season_start.isin(FILL_SEASONS)]
    out = out[[(c, s) in pl for c, s in zip(out.club_id, out.season_start)]]
    out = out.drop_duplicates(["player_id", "club_id", "season_start"])
    have = set(zip(rows.player_id, rows.club_id, rows.season_start))
    add = out[[(p, c, s) not in have and has_evidence(p, c, s)
               for p, c, s in zip(out.player_id, out.club_id, out.season_start)]]

    # Name and position for added players: from their most recent Kaggle row.
    latest = kg.sort_values("season_start").drop_duplicates("player_id", keep="last").set_index("player_id")
    added = pd.DataFrame({
        "player_id": add["player_id"].values,
        "player": add["player_id"].map(latest["player"]).fillna(add["name"]).values,
        "club_id": add["club_id"].values,
        "club": add["club"].values,
        "season_start": add["season_start"].values,
        "position": add["player_id"].map(latest["position"]).values,
        "source": "wikipedia",
    })

    df = pd.concat([rows.drop(columns="joined_on"), added], ignore_index=True)
    df = df.drop_duplicates(["player_id", "club_id", "season_start"])
    df = add_tenure_dates(df, moves)
    df.insert(4, "season", df["season_start"].astype(str) + "-" + (df["season_start"] + 1).astype(str))
    df = df.sort_values(["season_start", "club", "player"]).reset_index(drop=True)

    report = {"dropped": dropped, "added": added, "moves": moves}
    return df, report


if __name__ == "__main__":
    df, report = build()
    df.to_csv(OUTPUT, index=False)
    print(f"Saved {len(df):,} rows, {df.player_id.nunique():,} unique players -> {OUTPUT}")
    for s in FILL_SEASONS:
        d = (report["dropped"].season_start == s).sum()
        a = (report["added"].season_start == s).sum()
        print(f"  {s}-{s + 1}: dropped {d} late joiners, added {a} leavers from Wikipedia")
