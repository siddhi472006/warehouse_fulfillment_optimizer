"""
graph_builder.py
================
Constructs the warehouse floor as a weighted undirected NetworkX graph.

Nodes  : (row, col) integer tuples — one per non-obstacle grid cell.
Edges  : 4-connected cardinal adjacency, weight = 1 per cell.
         Narrow-aisle edges carry the attribute  narrow=True.

Public API
----------
build_graph(rows, cols, obstacles, narrow_aisles) -> nx.Graph
shortest_path_length(G, source, target) -> float
shortest_path(G, source, target) -> list[Position]
"""
from __future__ import annotations

import networkx as nx

# Type alias used throughout the backend
Position = tuple[int, int]   # (row, col)


# ─────────────────────────────────────────────────────────────────────────────
# Public builders
# ─────────────────────────────────────────────────────────────────────────────

def build_graph(
    rows: int,
    cols: int,
    obstacles: list[dict[str, int]],
    narrow_aisles: list[dict[str, dict[str, int]]],
) -> nx.Graph:
    """
    Build the warehouse graph G = (V, E, w).

    Parameters
    ----------
    rows, cols      : Grid dimensions.
    obstacles       : List of ``{"row": r, "col": c}`` dicts for blocked cells.
    narrow_aisles   : List of ``{"from": {"row":r,"col":c}, "to": {...}}``
                      dicts marking single-lane corridor edges.

    Returns
    -------
    nx.Graph with nodes as (row, col) tuples and edges carrying
    ``weight=1`` and ``narrow=True/False``.
    """
    obstacle_set: set[Position] = {
        (int(o["row"]), int(o["col"])) for o in obstacles
    }

    G: nx.Graph = nx.Graph()

    # ── Add non-obstacle nodes ──────────────────────────────────────────────
    for r in range(rows):
        for c in range(cols):
            if (r, c) not in obstacle_set:
                G.add_node((r, c))

    # ── Add 4-connected edges ───────────────────────────────────────────────
    for r in range(rows):
        for c in range(cols):
            if (r, c) in obstacle_set:
                continue
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if (
                    0 <= nr < rows
                    and 0 <= nc < cols
                    and (nr, nc) not in obstacle_set
                ):
                    # add_edge is idempotent for undirected graphs
                    G.add_edge((r, c), (nr, nc), weight=1, narrow=False)

    # ── Mark narrow-aisle edges ─────────────────────────────────────────────
    narrow_pairs: set[tuple[Position, Position]] = set()
    for aisle in narrow_aisles:
        u: Position = (int(aisle["from"]["row"]), int(aisle["from"]["col"]))
        v: Position = (int(aisle["to"]["row"]),   int(aisle["to"]["col"]))
        narrow_pairs.add((u, v))
        narrow_pairs.add((v, u))

    for u, v in narrow_pairs:
        if G.has_edge(u, v):
            G[u][v]["narrow"] = True

    return G


# ─────────────────────────────────────────────────────────────────────────────
# Path-query helpers (thin wrappers around NetworkX)
# ─────────────────────────────────────────────────────────────────────────────

def shortest_path_length(G: nx.Graph, source: Position, target: Position) -> float:
    """
    Dijkstra shortest-path **length** from *source* to *target*.

    Returns ``float('inf')`` when no path exists or either node is absent.
    """
    if source not in G or target not in G:
        return float("inf")
    try:
        return float(nx.shortest_path_length(G, source, target, weight="weight"))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return float("inf")


def shortest_path(G: nx.Graph, source: Position, target: Position) -> list[Position]:
    """
    Dijkstra shortest-path **sequence** from *source* to *target*.

    Returns an empty list when no path exists or either node is absent.
    """
    if source not in G or target not in G:
        return []
    try:
        return list(nx.shortest_path(G, source, target, weight="weight"))
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []
