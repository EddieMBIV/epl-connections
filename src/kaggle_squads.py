"""
kaggle_squads.py: load the Kaggle "All Premier League Team And Players (1992-2024)"
dataset (samoilovmikhail) into one tidy table.

The data is Transfermarkt squad lists: one CSV per club per season, named
<Club_Name>_<team_id>_<start_year>.csv. Every player registered with the club is
listed, including ones who never played. Player and team ids are Transfermarkt ids.

Folder Season_1992 = the 1992-93 season (named by start year).

Known quality issue (checked Dec 2026): seasons up to 2023-24 are complete
full-season squads. From 2024-25 on, each file is a snapshot of the squad at one
moment: players who left mid-season are missing, and some players who joined
*after* the season are wrongly included. wikipedia_transfers.py and
build_dataset.py correct this.
"""

import re
from pathlib import Path

import kagglehub
import pandas as pd

# Pin the version so the build is reproducible. kagglehub caches the download
# under ~/.cache/kagglehub and won't download it again.
DATASET = "samoilovmikhail/all-premier-league-team-and-players-1992-2024/versions/5"

FILE_RE = re.compile(r"^(?P<club>.+)_(?P<club_id>\d+)_(?P<year>\d{4})\.csv$")


def dataset_dir() -> Path:
    return Path(kagglehub.dataset_download(DATASET))


def club_display_name(raw: str) -> str:
    """'Wimbledon_FC_(-_2004)' -> 'Wimbledon FC'; 'Brighton_and_Hove_Albion' -> 'Brighton and Hove Albion'."""
    name = re.sub(r"_\(.*\)$", "", raw)
    return name.replace("_", " ")


def load_kaggle() -> pd.DataFrame:
    """One row per player per club per season, straight from the Kaggle CSVs."""
    frames = []
    for path in sorted((dataset_dir() / "DATA_CSV").glob("Season_*/*.csv")):
        m = FILE_RE.match(path.name)
        if not m:
            raise ValueError(f"Unexpected file name: {path.name}")
        year = int(m["year"])
        df = pd.read_csv(path, dtype={"id": "Int64"})
        frames.append(pd.DataFrame({
            "player_id": df["id"],
            "player": df["name"],
            "club_id": int(m["club_id"]),
            "club": club_display_name(m["club"]),
            "season_start": year,
            "position": df["position"],
            "joined_on": pd.to_datetime(df["joinedOn"], errors="coerce"),
        }))
    out = pd.concat(frames, ignore_index=True)
    if out["player_id"].isna().any():
        raise ValueError("Kaggle rows without a player id")
    out["player_id"] = out["player_id"].astype(int)
    return out


if __name__ == "__main__":
    df = load_kaggle()
    print(df.groupby("season_start").agg(clubs=("club_id", "nunique"), rows=("player_id", "size")).to_string())
