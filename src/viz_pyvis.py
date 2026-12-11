"""
viz_pyvis.py: quick interactive network of one player and their closest teammates.

    python src/viz_pyvis.py "James Milner"      -> data/viz_<player_id>.html

Shows the TOP_N teammates with the most shared club-seasons, and the links among
them. (The whole graph has ~259k links, far too many for pyvis; the full map is
built by build_site.py.)
"""

import html
import sys

from pyvis.network import Network

from build_graph import OUT_DIR, load_graph
from paths import AmbiguousName, PlayerIndex, explain_link

TOP_N = 30
MIN_SHARED = 3  # only draw teammate-teammate links this strong, to limit clutter


def ego_network(G, pid: int) -> Network:
    mates = sorted(G[pid], key=lambda q: (-G[pid][q]["weight"], q))[:TOP_N]
    net = Network(height="90vh", width="100%", cdn_resources="remote")
    for q in [pid, *mates]:
        n = G.nodes[q]
        center = q == pid
        # vis.js may render titles as HTML, so escape the text.
        net.add_node(q, label=n["player"], size=28 if center else 12,
                     font={"size": 34 if center else 24, "strokeWidth": 5, "strokeColor": "#ffffff"},
                     color="#f47230" if center else "#257de0",
                     title=html.escape(n["clubs"].replace("|", ", ")))
    for i, u in enumerate([pid, *mates]):
        for v in [pid, *mates][i + 1:]:
            if G.has_edge(u, v) and (u == pid or G[u][v]["weight"] >= MIN_SHARED):
                net.add_edge(u, v, value=G[u][v]["weight"], title=html.escape(explain_link(G, u, v)),
                             color="#f4a77c" if u == pid else "#dddddd")
    net.barnes_hut(gravity=-6000, central_gravity=0.6, spring_length=140)
    net.set_edge_smooth("continuous")
    return net


if __name__ == "__main__":
    G = load_graph()
    try:
        pid = PlayerIndex(G).find(sys.argv[1] if len(sys.argv) > 1 else "James Milner")
    except (AmbiguousName, KeyError) as e:
        raise SystemExit(e.args[0])
    out = OUT_DIR / f"viz_{pid}.html"
    # pyvis's own save uses the Windows default encoding, which breaks accented names.
    out.write_text(ego_network(G, pid).generate_html(), encoding="utf-8")
    print(f"Saved {out}")
