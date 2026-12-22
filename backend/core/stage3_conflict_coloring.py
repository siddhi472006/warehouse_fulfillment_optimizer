"""
stage3_conflict_coloring.py
============================
Stage 3 of the fulfillment pipeline: **Aisle Conflict Graph + Vertex Coloring**.

Workflow
--------
1. For every selected pod, compute its warehouse route (Dijkstra) to its
   assigned pick station (from Stage 2).
2. Build a **conflict graph** G_C = (P*, E_C) where an edge (p_j, p_k) ∈ E_C
   iff the two pods' routes share at least one narrow-aisle edge.
3. Color G_C using either DSATUR (default) or Welsh-Powell so that every pair
   of conflicting pods receives a different color (time-slot).
4. Pods sharing a color may move simultaneously without aisle conflict.

Chromatic number bounds
-----------------------
  ω(G_C) ≤ χ(G_C) ≤ Δ(G_C) + 1

DSATUR is provably optimal for bipartite and chordal graphs and empirically
outperforms Welsh-Powell on general sparse graphs.

Public API
----------
run_conflict_coloring(assignment, pods, stations, G, heuristic) -> ColoringResult
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import networkx as nx

from .graph_builder import shortest_path, Position
from .stage2_hungarian import AssignmentEntry


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ConflictEdge:
    pod_a: str
    pod_b: str
    shared_aisles: list[tuple[Position, Position]]


@dataclass
class TimeSlotGroup:
    time_slot: int
    pod_ids: list[str]


@dataclass
class ColoringResult:
    """Output of the conflict-graph coloring stage."""

    conflict_edges: list[ConflictEdge]
    """Pairs of pods that share at least one narrow-aisle segment."""

    coloring: dict[str, int]
    """Maps pod_id → assigned color (1-indexed time-slot)."""

    chromatic_number_used: int
    """Number of distinct colors used (= number of time slots required)."""

    heuristic_used: str
    """'dsatur' or 'welsh_powell'."""

    time_slot_groups: list[TimeSlotGroup]
    """Groups of pods that may move simultaneously (same color)."""

    pod_routes: dict[str, list[Position]]
    """Full warehouse route per pod (pod_pos → station_pos)."""


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _narrow_edge_set(G: nx.Graph) -> set[frozenset[Position]]:
    """Return all narrow-aisle edges as frozensets (order-independent)."""
    return {
        frozenset({u, v})
        for u, v, data in G.edges(data=True)
        if data.get("narrow", False)
    }


def _build_conflict_graph(
    pod_routes: dict[str, list[Position]],
    narrow_edges: set[frozenset[Position]],
) -> nx.Graph:
    """
    Construct G_C.

    Two pods are adjacent iff their routes share ≥ 1 narrow-aisle edge.
    The edge attribute ``shared_aisles`` carries the conflicting edge list.
    """
    G_C: nx.Graph = nx.Graph()
    pod_ids = list(pod_routes.keys())
    G_C.add_nodes_from(pod_ids)

    # Pre-compute the set of narrow edges each pod traverses
    pod_narrow: dict[str, set[frozenset[Position]]] = {}
    for pid, route in pod_routes.items():
        traversed: set[frozenset[Position]] = set()
        for i in range(len(route) - 1):
            e = frozenset({route[i], route[i + 1]})
            if e in narrow_edges:
                traversed.add(e)
        pod_narrow[pid] = traversed

    for i in range(len(pod_ids)):
        for j in range(i + 1, len(pod_ids)):
            a, b = pod_ids[i], pod_ids[j]
            shared = pod_narrow[a] & pod_narrow[b]
            if shared:
                # Store as sorted tuples for determinism
                shared_list = [tuple(sorted(e)) for e in shared]
                G_C.add_edge(a, b, shared_aisles=shared_list)

    return G_C


# ─────────────────────────────────────────────────────────────────────────────
# Coloring heuristics
# ─────────────────────────────────────────────────────────────────────────────

def _welsh_powell_coloring(G_C: nx.Graph) -> dict[str, int]:
    """
    Welsh-Powell greedy graph coloring.

    1. Sort nodes in descending degree order.
    2. Assign each node the smallest positive integer not used by
       any already-colored neighbor.

    Complexity : O(V² + E)
    Bound      : uses ≤ Δ(G_C) + 1 colors
    """
    # Stable sort: by degree descending, then node id for determinism
    nodes = sorted(G_C.nodes(), key=lambda n: (-G_C.degree(n), n))
    color: dict[str, int] = {}

    for node in nodes:
        neighbor_colors = {color[nb] for nb in G_C.neighbors(node) if nb in color}
        c = 1
        while c in neighbor_colors:
            c += 1
        color[node] = c

    return color


def _dsatur_coloring(G_C: nx.Graph) -> dict[str, int]:
    """
    DSATUR (Degree of SATURation) coloring heuristic.

    At each step selects the uncolored vertex with the highest saturation
    (number of distinct colors already seen in its neighborhood).
    Ties broken by: graph degree (desc), then node id (asc) for determinism.

    Complexity : O(V² + E)
    Optimal for bipartite and chordal graphs.
    """
    nodes = list(G_C.nodes())
    color: dict[str, int] = {}
    saturation: dict[str, set[int]] = {n: set() for n in nodes}

    for _ in range(len(nodes)):
        # Choose uncolored node with max saturation; break ties
        uncolored = [n for n in nodes if n not in color]
        v = max(
            uncolored,
            key=lambda n: (len(saturation[n]), G_C.degree(n), [-ord(ch) for ch in str(n)]),
        )

        neighbor_colors = {color[nb] for nb in G_C.neighbors(v) if nb in color}
        c = 1
        while c in neighbor_colors:
            c += 1
        color[v] = c

        # Update saturation of uncolored neighbors
        for nb in G_C.neighbors(v):
            if nb not in color:
                saturation[nb].add(c)

    return color


# ─────────────────────────────────────────────────────────────────────────────
# Public entry point
# ─────────────────────────────────────────────────────────────────────────────

def run_conflict_coloring(
    assignment: list[AssignmentEntry],
    pods: list[dict],
    stations: list[dict],
    G: nx.Graph,
    heuristic: str = "dsatur",
) -> ColoringResult:
    """
    Build the conflict graph and color it.

    Parameters
    ----------
    assignment : Stage-2 output — list of AssignmentEntry with
                 ``pod_id``, ``station_id``, ``pod_position``, ``station_position``.
    pods       : Full pod list (for position lookup fallback).
    stations   : Full station list (for position lookup fallback).
    G          : Warehouse graph.
    heuristic  : ``"dsatur"`` (default) or ``"welsh_powell"``.

    Returns
    -------
    ColoringResult
    """
    # ── Build lookup tables ───────────────────────────────────────────────────
    pod_by_id:     dict[str, dict] = {p["pod_id"]: p for p in pods}
    station_by_id: dict[str, dict] = {s["station_id"]: s for s in stations}

    # ── Compute routes for each assigned pod ──────────────────────────────────
    pod_routes: dict[str, list[Position]] = {}

    for entry in assignment:
        pod = pod_by_id.get(entry.pod_id)
        if pod is None:
            continue

        # Pod position — prefer AssignmentEntry attribute (already computed)
        if entry.pod_position is not None:
            pod_pos = entry.pod_position
        else:
            pod_pos = (int(pod["position"]["row"]), int(pod["position"]["col"]))

        # Station position
        if entry.station_position is not None:
            st_pos = entry.station_position
        else:
            station = station_by_id.get(entry.station_id)
            if station is None:
                pod_routes[entry.pod_id] = [pod_pos]
                continue
            st_pos = (int(station["position"]["row"]), int(station["position"]["col"]))

        route = shortest_path(G, pod_pos, st_pos)
        pod_routes[entry.pod_id] = route if route else [pod_pos]

    # ── Narrow edges ──────────────────────────────────────────────────────────
    narrow_edges = _narrow_edge_set(G)

    # ── Build conflict graph ──────────────────────────────────────────────────
    G_C = _build_conflict_graph(pod_routes, narrow_edges)

    # ── Color ─────────────────────────────────────────────────────────────────
    if heuristic == "welsh_powell":
        coloring = _welsh_powell_coloring(G_C)
        heuristic_used = "welsh_powell"
    else:
        coloring = _dsatur_coloring(G_C)
        heuristic_used = "dsatur"

    # ── Package conflict edges ────────────────────────────────────────────────
    conflict_edges: list[ConflictEdge] = []
    for a, b, data in G_C.edges(data=True):
        shared_raw = data.get("shared_aisles", [])
        # Each element is a tuple of two positions
        shared: list[tuple[Position, Position]] = [
            (tuple(e[0]), tuple(e[1])) if len(e) == 2 else tuple(e)  # type: ignore[arg-type]
            for e in shared_raw
        ]
        conflict_edges.append(ConflictEdge(pod_a=a, pod_b=b, shared_aisles=shared))

    # ── Build time-slot groups ────────────────────────────────────────────────
    slot_map: dict[int, list[str]] = defaultdict(list)
    for pid, c in coloring.items():
        slot_map[c].append(pid)

    time_slot_groups = [
        TimeSlotGroup(time_slot=slot, pod_ids=sorted(pids))
        for slot, pids in sorted(slot_map.items())
    ]

    chromatic_num = max(coloring.values(), default=0)

    return ColoringResult(
        conflict_edges=conflict_edges,
        coloring=coloring,
        chromatic_number_used=chromatic_num,
        heuristic_used=heuristic_used,
        time_slot_groups=time_slot_groups,
        pod_routes=pod_routes,
    )
