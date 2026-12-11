"""
stats.py: summary statistics for the site's Statistics tab.

    python src/stats.py      -> data/stats.json   (run after build_graph.py)

Steps between players are exact, over every pair: A is the teammate matrix, and
the pairs within k steps are the non-zero cells of A multiplied by itself k times.
That takes seconds with numpy, against minutes for one search per player.
"""

import json
from collections import Counter
from itertools import combinations

import networkx as nx
import numpy as np
import pandas as pd

from build_graph import OUT_DIR, load_graph, load_rows

OUTPUT = OUT_DIR / "stats.json"
BIN = 25          # width of the teammate-count bars
LAST_SEASONS = 15  # players with this many seasons or more share one bar
TOP = 10


def step_counts(G: nx.Graph) -> tuple[list[int], list[int]]:
    """(pairs exactly 1, 2, 3... steps apart, one pair of player ids at the longest distance)."""
    ids = sorted(G)
    A = nx.to_numpy_array(G, nodelist=ids, weight=None, dtype=np.float32)
    np.fill_diagonal(A, 1)
    reach, counts, total, example = A > 0, [], 0, None
    all_pairs = len(ids) * (len(ids) - 1) // 2
    while True:
        now = (int(reach.sum()) - len(ids)) // 2
        if now == total:
            raise SystemExit("Graph is not fully connected; steps between players would be wrong.")
        counts.append(now - total)
        total = now
        if total == all_pairs:
            return counts, example
        # Cells still unreached; the last one filled in is as far apart as players get.
        far = np.argwhere(~reach)
        example = max(((ids[a], ids[b]) for a, b in far if a < b),
                      key=lambda p: (min(G.nodes[q]["pl_seasons"] for q in p), sum(p))) \
            if len(far) < 200_000 else None  # only worth listing once few are left
        reach = (reach.astype(np.float32) @ A) > 0


def build_stats() -> dict:
    G, df = load_graph(), load_rows()
    degree = pd.Series(dict(G.degree()))
    seasons = pd.Series({p: n["pl_seasons"] for p, n in G.nodes(data=True)})
    counts, example = step_counts(G)
    pairs = sum(counts)

    by_seasons = degree.groupby(seasons.clip(upper=LAST_SEASONS)).agg(["size", "mean"])
    bins = (degree // BIN).value_counts().reindex(range(int(degree.max() // BIN) + 1), fill_value=0)

    squad = df.groupby(["season_start", "club_id"]).size()
    n_clubs = df.groupby("player_id")["club_id"].nunique()
    order = pd.DataFrame({"clubs": n_clubs, "degree": degree}).sort_values(["clubs", "degree"], ascending=False)

    # Players that each pair, and each trio, of clubs has in common.
    careers = [sorted(map(int, c)) for c in df.groupby("player_id")["club_id"].unique()]

    def shared_players(k: int) -> list:
        found = Counter(combo for c in careers for combo in combinations(c, k))
        top = sorted(found.items(), key=lambda x: (-x[1], x[0]))[:TOP]
        return [[list(combo), n] for combo, n in top]

    clubs = []
    for cid, g in df.groupby("club_id"):
        players = g.player_id.unique()
        clubs.append({
            "club_id": int(cid),
            "seasons": int(g.season_start.nunique()),
            "players": len(players),
            "squad": round(float(g.groupby("season_start").size().mean()), 1),
            "degree": round(float(degree[players].mean()), 1),
            "top": int(degree[players].idxmax()),
        })

    strongest = sorted(G.edges(data="weight"), key=lambda e: (-e[2], e[0], e[1]))[:TOP]
    return {
        "players": len(G),
        "pairs": G.number_of_edges(),
        "mean_degree": round(float(degree.mean()), 1),
        "median_degree": float(degree.median()),
        "avg_steps": round(sum(k * n for k, n in enumerate(counts, 1)) / pairs, 2),
        "steps": counts,
        "furthest": list(example) if example else None,
        "one_season": int((seasons == 1).sum()),
        "bin": BIN,
        "degree_bins": bins.tolist(),
        "by_seasons": [[int(k), int(r["size"]), round(float(r["mean"]), 1)] for k, r in by_seasons.iterrows()],
        "last_seasons": LAST_SEASONS,
        "squad_size": [[int(y), round(float(v), 1)] for y, v in squad.groupby("season_start").mean().items()],
        "most_connected": [int(p) for p in degree.sort_index(ascending=False).sort_values(ascending=False, kind="stable").head(TOP).index],
        "most_clubs": [[int(p), int(n_clubs[p])] for p in order.head(TOP).index],
        "longest_pairs": [[int(a), int(b), int(w)] for a, b, w in strongest],
        "club_groups": {k: shared_players(k) for k in (2, 3)},
        "clubs": clubs,
    }


if __name__ == "__main__":
    stats = build_stats()
    OUTPUT.write_text(json.dumps(stats), encoding="utf-8")
    print(f"Saved {OUTPUT}")
    total = sum(stats["steps"])
    for k, n in enumerate(stats["steps"], 1):
        print(f"  {k} steps: {n:>12,} pairs ({n / total:.2%})")
    print({k: stats[k] for k in ("mean_degree", "median_degree", "avg_steps", "furthest", "one_season")})
