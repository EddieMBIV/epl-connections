"""
paths.py: "six degrees" between two Premier League players.

    python src/paths.py "Alan Shearer" "Erling Haaland"

Name lookup: case- and accent-insensitive ("Aït-Nouri" == "ait-nouri"). If a name
matches several players (e.g. "Gabriel"), you get a numbered list with their clubs
and years. Pass the player_id instead (python src/paths.py 3332 418560) to pick one.
Close misspellings are suggested via difflib.

Which path: there are often thousands of equally short chains. Among the shortest
ones we pick the chain whose links are strongest: the most club-seasons shared in
total. That is done with dynamic programming over the "shortest-path layers"
(players at distance k from A and d-k from B), so we never list every path.
"""

import difflib
import sys
import unicodedata
from collections import defaultdict

import networkx as nx

from build_graph import load_graph


def normalize(name: str) -> str:
    """'Aït-Nouri' -> 'ait-nouri' (drop accents, lowercase, collapse spaces)."""
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(s.lower().replace("ø", "o").replace("ß", "ss").split())


class AmbiguousName(LookupError):
    pass


class PlayerIndex:
    def __init__(self, G: nx.Graph):
        self.G = G
        self.by_name = defaultdict(list)
        for pid, attrs in G.nodes(data=True):
            self.by_name[normalize(attrs["player"])].append(pid)

    def describe(self, pid) -> str:
        n = self.G.nodes[pid]
        clubs = n["clubs"].replace("|", ", ")
        return f"{n['player']} (id {pid}; {n['first_season']}-{n['last_season'] + 1}; {clubs})"

    def _word_matches(self, key: str) -> list[str]:
        """Names containing the query as whole words in order: 'gabriel' -> 'gabriel jesus', ..."""
        q = key.replace("-", " ").split()
        out = []
        for name in self.by_name:
            words = name.replace("-", " ").split()
            if any(words[i:i + len(q)] == q for i in range(len(words) - len(q) + 1)):
                out.append(name)
        return out

    def _options(self, names) -> str:
        ids = [p for n in names for p in self.by_name[n]]
        ids.sort(key=lambda p: self.G.nodes[p]["first_season"])
        return "\n".join(f"  {self.describe(p)}" for p in ids)

    def find(self, query) -> int:
        """player_id for a name or id. Raises AmbiguousName/KeyError with suggestions.

        Exact full name wins only if no other player has it as part of their name
        ('Gabriel' also matches Gabriel Jesus and Gabriel Martinelli, so it's ambiguous).
        A unique surname or partial name ('ait-nouri') is accepted."""
        if str(query).isdigit() and int(query) in self.G:
            return int(query)
        key = normalize(str(query))
        words = self._word_matches(key)
        ids = [p for n in words for p in self.by_name[n]]
        if len(ids) == 1:
            return ids[0]
        if len(ids) > 1:
            raise AmbiguousName(f"'{query}' matches {len(ids)} players; pass the id instead:\n{self._options(words)}")
        close = difflib.get_close_matches(key, self.by_name.keys(), n=8, cutoff=0.75)
        hint = self._options(close)
        raise KeyError(f"No player called '{query}'." + (f" Did you mean:\n{hint}" if hint else ""))


def strongest_shortest_path(G: nx.Graph, a: int, b: int) -> list[int]:
    """Shortest path from a to b; ties broken by the largest total edge weight."""
    if a == b:
        return [a]
    da = nx.single_source_shortest_path_length(G, a)
    if b not in da:
        raise nx.NetworkXNoPath(f"No path between {a} and {b}")
    db = nx.single_source_shortest_path_length(G, b, cutoff=da[b])
    d = da[b]

    # layers[k] = players exactly k steps from a and d-k from b (they lie on some shortest path)
    layers = [[a]] + [[] for _ in range(d)]
    for u, k in da.items():
        if 0 < k < d and db.get(u) == d - k:
            layers[k].append(u)
    layers[d] = [b]

    best = {a: (0, None)}  # node -> (total weight so far, previous node)
    for k in range(1, d + 1):
        prev = set(layers[k - 1])
        for u in layers[k]:
            options = [(best[v][0] + G[u][v]["weight"], v) for v in G[u] if v in prev]
            best[u] = max(options)

    path = [b]
    while path[-1] != a:
        path.append(best[path[-1]][1])
    return path[::-1]


def _season_ranges(starts: list[int]) -> str:
    """Season start years -> calendar spans: [2003, 2004, 2005, 2008] -> '2003-2006, 2008-2009'."""
    starts = sorted(set(starts))
    runs, lo = [], starts[0]
    for prev, cur in zip(starts, starts[1:] + [None]):
        if cur != prev + 1:
            runs.append(f"{lo}-{prev + 1}")
            if cur is not None:
                lo = cur
    return ", ".join(runs)


def explain_link(G: nx.Graph, u: int, v: int) -> str:
    """What two players shared, e.g. 'Manchester United 1999-2004' (= seasons 1999-00 to 2003-04)."""
    by_club = defaultdict(list)
    for stint in G[u][v]["shared"].split("|"):
        club, season = stint.rsplit(" ", 1)
        by_club[club].append(int(season[:4]))
    return "; ".join(f"{club} {_season_ranges(s)}" for club, s in by_club.items())


def explain_path(G: nx.Graph, path: list[int]) -> str:
    name = lambda p: G.nodes[p]["player"]
    lines = [f"{name(path[0])} -> {name(path[-1])}: {len(path) - 1} step(s)"]
    for u, v in zip(path, path[1:]):
        lines.append(f"  {name(u)} & {name(v)}: {explain_link(G, u, v)}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[2].strip())
        return 2
    G = load_graph()
    idx = PlayerIndex(G)
    try:
        a, b = idx.find(argv[1]), idx.find(argv[2])
    except (AmbiguousName, KeyError) as e:
        print(e.args[0])
        return 1
    print(explain_path(G, strongest_shortest_path(G, a, b)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
