"""
centrality.py: who is the most connected Premier League player?

    python src/build_graph.py      (first, if the data changed)
    python src/centrality.py       (takes a few minutes)

Measures, saved per player to data/centrality.csv:
  degree              number of distinct teammates
  established_degree  teammates with 3+ PL seasons. Squad lists include unused
                      youth players, and far more of them in recent decades, so
                      this is the fairer count for comparing eras.
  closeness           1 / average steps to every other player (higher = more central)
  avg_steps           that average number of steps
  betweenness         how often a player sits on shortest paths between others;
                      estimated from BETWEENNESS_SAMPLE random starting players,
                      because the exact version is very slow on this graph
"""

import time

import networkx as nx
import pandas as pd

from build_graph import OUT_DIR, load_graph

ESTABLISHED_SEASONS = 3
BETWEENNESS_SAMPLE = 200
SEED = 42  # fixed, so the betweenness estimate is reproducible


def centrality_table(G: nx.Graph) -> pd.DataFrame:
    df = pd.DataFrame.from_dict(dict(G.nodes(data=True)), orient="index")
    df.index.name = "player_id"
    established = {p for p, n in G.nodes(data=True) if n["pl_seasons"] >= ESTABLISHED_SEASONS}

    df["degree"] = pd.Series(dict(G.degree()))
    df["established_degree"] = pd.Series({p: sum(q in established for q in G[p]) for p in G})

    t = time.perf_counter()
    df["closeness"] = pd.Series(nx.closeness_centrality(G))
    df["avg_steps"] = 1 / df["closeness"]  # valid because the graph is fully connected
    print(f"closeness:   {time.perf_counter() - t:.0f}s", flush=True)

    t = time.perf_counter()
    # Run on a bare copy: the pickled graph's edge attributes aren't needed here.
    bare = nx.Graph(G.edges())
    df["betweenness"] = pd.Series(nx.betweenness_centrality(bare, k=BETWEENNESS_SAMPLE, seed=SEED))
    print(f"betweenness: {time.perf_counter() - t:.0f}s ({BETWEENNESS_SAMPLE} sampled starts)", flush=True)
    return df.reset_index()


def show_top(df: pd.DataFrame, col: str, title: str, fmt: str, n: int = 10) -> None:
    print(f"\n{title}")
    ascending = col == "avg_steps"
    for i, r in enumerate(df.sort_values(col, ascending=ascending).head(n).to_dict("records"), 1):
        print(f"  {i:>2}. {r['player']:<22} {format(r[col], fmt):>8}   {r['pl_seasons']} seasons, "
              f"{len(r['clubs'].split('|'))} clubs")


if __name__ == "__main__":
    G = load_graph()
    if not nx.is_connected(G):
        raise SystemExit("Graph is not fully connected; avg_steps would be wrong.")
    df = centrality_table(G)
    df.sort_values("degree", ascending=False).to_csv(OUT_DIR / "centrality.csv", index=False)

    show_top(df, "degree", "Most teammates", ",d")
    show_top(df, "established_degree", f"Most teammates with {ESTABLISHED_SEASONS}+ PL seasons", ",d")
    show_top(df, "avg_steps", "Fewest average steps to every other player (closeness)", ".3f")
    show_top(df, "betweenness", "Biggest bridges (betweenness, estimated)", ".4f")
    print(f"\nAverage steps between any two players: {df.avg_steps.mean():.2f}")
