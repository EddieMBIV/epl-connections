"""
build_graph.py: turn player_club_season.csv into a teammate graph.

Node = player (Transfermarkt id). Edge = the two players were registered at the
same club in the same Premier League season. Each edge stores every club-season
they shared, so a pair who were together at two clubs keeps both.

Overlap rule: from 2024-25 on, player_club_season.csv has from_date/to_date
for players who arrived or left mid-season. Two players only become teammates
if their date ranges overlap (e.g. someone who left in September and someone
who arrived in January were never at the club together). Blank dates mean the
whole season, which is always the case before 2024-25.

Speed: instead of looping over every club-season in Python, the table is joined
to itself on (club_id, season_start). That produces every teammate pair at once
(about 900k pairings) in vectorised pandas. Pairs are then grouped so each
player pair becomes a single edge.

Outputs (git-ignored, in data/):
  teammate_edges.csv  one row per player pair, with weight and shared seasons
  players.csv         one row per player (node attributes)
  graph.pkl           the networkx Graph (pickle; load with load_graph())

Run from the project root:  python src/build_graph.py
"""

import pickle
from pathlib import Path

import networkx as nx
import pandas as pd

INPUT = Path("player_club_season.csv")
OUT_DIR = Path("data")


def load_rows() -> pd.DataFrame:
    cols = ["player_id", "player", "club_id", "club", "season", "season_start", "position",
            "from_date", "to_date"]
    df = pd.read_csv(INPUT, usecols=cols, parse_dates=["from_date", "to_date"])
    df = df.drop_duplicates(["player_id", "club_id", "season_start"])
    # Blank dates = whole season. Season runs 1 Jul -> 1 Jul.
    df["from_date"] = df["from_date"].fillna(pd.to_datetime(df.season_start.astype(str) + "-07-01"))
    df["to_date"] = df["to_date"].fillna(pd.to_datetime((df.season_start + 1).astype(str) + "-07-01"))
    return df


def teammate_edges(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """One row per player pair (a < b): weight = club-seasons shared, plus their labels.
    Also returns how many club-season pairings were dropped for not overlapping."""
    keys = df[["player_id", "club_id", "season_start", "club", "season", "from_date", "to_date"]]
    pairs = keys.merge(keys[["player_id", "club_id", "season_start", "from_date", "to_date"]],
                       on=["club_id", "season_start"], suffixes=("_a", "_b"))
    pairs = pairs[pairs.player_id_a < pairs.player_id_b]  # each pair once, no self-pairs
    overlap = (pairs.from_date_a <= pairs.to_date_b) & (pairs.from_date_b <= pairs.to_date_a)
    n_dropped = int((~overlap).sum())
    pairs = pairs[overlap]

    pairs = pairs.sort_values("season_start")
    pairs["stint"] = pairs["club"] + " " + pairs["season"]
    edges = (pairs.groupby(["player_id_a", "player_id_b"], sort=False)
                  .agg(weight=("stint", "size"),
                       first_season=("season_start", "min"),
                       last_season=("season_start", "max"),
                       clubs=("club", lambda s: "|".join(dict.fromkeys(s))),
                       shared=("stint", "|".join))
                  .reset_index())
    return edges, n_dropped


def player_table(df: pd.DataFrame) -> pd.DataFrame:
    """Node attributes: name, PL seasons, clubs, career span, most common position."""
    df = df.sort_values("season_start")
    return (df.groupby("player_id")
              .agg(player=("player", "last"),
                   position=("position", lambda s: s.mode().iat[0] if s.notna().any() else ""),
                   first_season=("season_start", "min"),
                   last_season=("season_start", "max"),
                   pl_seasons=("season_start", "nunique"),
                   clubs=("club", lambda s: "|".join(dict.fromkeys(s))))
              .reset_index())


def build_graph(edges: pd.DataFrame, players: pd.DataFrame) -> nx.Graph:
    G = nx.from_pandas_edgelist(edges, "player_id_a", "player_id_b",
                                edge_attr=["weight", "first_season", "last_season", "clubs", "shared"])
    # Players with no teammates would be missing from the edge list; add every player.
    G.add_nodes_from(players.player_id)
    nx.set_node_attributes(G, players.set_index("player_id").to_dict("index"))
    return G


def load_graph(path: Path = OUT_DIR / "graph.pkl") -> nx.Graph:
    with open(path, "rb") as f:
        return pickle.load(f)


def summarize(G: nx.Graph, edges: pd.DataFrame) -> None:
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    deg = pd.Series(dict(G.degree()), name="teammates")
    names = nx.get_node_attributes(G, "player")
    print(f"Nodes (players):        {G.number_of_nodes():,}")
    print(f"Edges (teammate pairs): {G.number_of_edges():,}")
    print(f"Density:                {nx.density(G):.4f}")
    print(f"Connected components:   {len(comps)} (largest: {len(comps[0]):,} players)")
    print(f"Teammates per player:   median {deg.median():.0f}, mean {deg.mean():.0f}, max {deg.max():,}")
    print(f"Pairs together 2+ club-seasons: {(edges.weight >= 2).sum():,} ({(edges.weight >= 2).mean():.0%})")

    print("\nMost teammates (degree):")
    for pid, d in deg.nlargest(10).items():
        n = G.nodes[pid]
        print(f"  {names[pid]:<24} {d:>5,}  {n['pl_seasons']:>2} seasons  {n['clubs'].replace('|', ', ')}")

    print("\nLongest-running teammate pairs (most club-seasons shared):")
    for r in edges.nlargest(5, "weight").itertuples():
        print(f"  {names[r.player_id_a]} & {names[r.player_id_b]}: {r.weight} ({r.clubs}, "
              f"{r.first_season}-{r.last_season + 1})")


if __name__ == "__main__":
    df = load_rows()
    edges, n_dropped = teammate_edges(df)
    print(f"Skipped {n_dropped:,} same-club-season pairings whose dates never overlapped\n")
    players = player_table(df)
    G = build_graph(edges, players)

    OUT_DIR.mkdir(exist_ok=True)
    edges.to_csv(OUT_DIR / "teammate_edges.csv", index=False)
    players.to_csv(OUT_DIR / "players.csv", index=False)
    with open(OUT_DIR / "graph.pkl", "wb") as f:
        pickle.dump(G, f, protocol=pickle.HIGHEST_PROTOCOL)

    summarize(G, edges)
