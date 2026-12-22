"""
stage1_set_cover.py
===================
Stage 1 of the fulfillment pipeline: **Greedy Weighted Set Cover**.

Problem
-------
Given
  • Universe  U  = union of all required items across every order
  • For each pod p_j, a set  S_j = Items(p_j) ∩ U
  • Cost       c(p_j) = Dijkstra distance from pod to nearest pick-station

Select the smallest-cost subset  P*  such that  ⋃_{j ∈ P*} S_j ⊇ U.

Greedy pivot at each step
  j* = argmax_j  |S_j ∩ Uncovered| / c(p_j)

Approximation guarantee
  GREEDY ≤ OPT · H(|U|)   where  H(k) = Σ_{i=1}^{k} 1/i  (harmonic number)

Public API
----------
run_set_cover(orders, pods, stations, G) -> SetCoverResult
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import networkx as nx

from .graph_builder import shortest_path_length, Position


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class SetCoverResult:
    """Output of the greedy set-cover stage."""

    selected_pod_ids: list[str]
    """Ordered list of pod IDs chosen by the greedy algorithm."""

    total_items_covered: int
    """Number of distinct items from the universe that are covered."""

    universe_size: int
    """Total number of distinct required items across all orders."""

    greedy_iterations: int
    """Number of greedy selection steps performed."""

    approximation_ratio: float
    """
    Ratio of greedy total cost to the theoretical floor (sum of individual
    selected pod costs / number of pods). Values near 1.0 mean tight coverage.
    The worst-case bound is H(|U|) = ln(|U|) + O(1).
    """

    harmonic_bound: float
    """H(|U|) — the theoretical worst-case approximation ratio ceiling."""

    coverage_map: dict[str, list[str]]
    """Maps each order_id → list of selected pod_ids that supply ≥1 of its items."""

    pod_costs: dict[str, float]
    """Retrieval cost per pod (min Dijkstra distance to any station)."""

    uncovered_items: list[str]
    """Items that could not be covered (infeasible subset — should be empty)."""


# ─────────────────────────────────────────────────────────────────────────────
# Core algorithm
# ─────────────────────────────────────────────────────────────────────────────

def run_set_cover(
    orders: list[dict],
    pods: list[dict],
    stations: list[dict],
    G: nx.Graph,
) -> SetCoverResult:
    """
    Execute the greedy weighted set cover for pod selection.

    Parameters
    ----------
    orders   : List of ``{"order_id": str, "items": [str], ...}`` dicts.
    pods     : List of ``{"pod_id": str, "position": {"row":r,"col":c},
                          "items": [str]}`` dicts.
    stations : List of ``{"station_id": str, "position": {"row":r,"col":c}}`` dicts.
    G        : Warehouse graph (from ``graph_builder.build_graph``).

    Returns
    -------
    SetCoverResult
    """
    # ── 1. Build universe ────────────────────────────────────────────────────
    universe: set[str] = set()
    for order in orders:
        universe.update(order.get("items", []))

    universe_size = len(universe)

    if universe_size == 0:
        return SetCoverResult(
            selected_pod_ids=[],
            total_items_covered=0,
            universe_size=0,
            greedy_iterations=0,
            approximation_ratio=1.0,
            harmonic_bound=1.0,
            coverage_map={o["order_id"]: [] for o in orders},
            pod_costs={},
            uncovered_items=[],
        )

    harmonic_bound = sum(1.0 / i for i in range(1, universe_size + 1))

    # ── 2. Compute pod retrieval costs (min-dist to nearest station) ─────────
    station_positions: list[Position] = [
        (int(s["position"]["row"]), int(s["position"]["col"])) for s in stations
    ]

    pod_costs: dict[str, float] = {}
    for pod in pods:
        pos: Position = (int(pod["position"]["row"]), int(pod["position"]["col"]))
        if not station_positions:
            pod_costs[pod["pod_id"]] = 1.0
        else:
            min_dist = min(
                shortest_path_length(G, pos, sp) for sp in station_positions
            )
            # Guard against unreachable pods (infinite dist) or zero-distance
            pod_costs[pod["pod_id"]] = min_dist if math.isfinite(min_dist) and min_dist > 0 else 1e-9

    # ── 3. Restrict pod item sets to the universe ────────────────────────────
    pod_items: dict[str, set[str]] = {
        pod["pod_id"]: set(pod.get("items", [])) & universe
        for pod in pods
    }

    # ── 4. Greedy selection loop ─────────────────────────────────────────────
    uncovered: set[str] = set(universe)
    selected_ids: list[str] = []
    total_greedy_cost: float = 0.0
    iterations: int = 0

    while uncovered:
        best_pid: str | None = None
        best_ratio: float = -1.0

        for pod in pods:
            pid = pod["pod_id"]
            gain = len(pod_items[pid] & uncovered)
            if gain == 0:
                continue
            ratio = gain / pod_costs[pid]
            if ratio > best_ratio or (
                ratio == best_ratio and best_pid is not None and pid < best_pid
            ):
                best_ratio = ratio
                best_pid = pid

        if best_pid is None:
            # Infeasible: remaining items cannot be covered by any pod
            break

        selected_ids.append(best_pid)
        total_greedy_cost += pod_costs[best_pid]
        uncovered -= pod_items[best_pid]
        iterations += 1

    uncovered_items = sorted(uncovered)

    # ── 5. Build coverage map ────────────────────────────────────────────────
    coverage_map: dict[str, list[str]] = {}
    for order in orders:
        required = set(order.get("items", []))
        covering = [
            pid for pid in selected_ids
            if pod_items[pid] & required
        ]
        coverage_map[order["order_id"]] = covering

    # ── 6. Compute approximation ratio ───────────────────────────────────────
    # Ratio = total greedy cost / (count * average pod cost)
    # This is an illustrative metric; the theoretical guarantee is H(|U|).
    if selected_ids:
        avg_cost = total_greedy_cost / len(selected_ids)
        min_cost = min(pod_costs[pid] for pid in selected_ids)
        approx_ratio = round(total_greedy_cost / (min_cost * len(selected_ids)), 6)
    else:
        approx_ratio = 1.0

    return SetCoverResult(
        selected_pod_ids=selected_ids,
        total_items_covered=universe_size - len(uncovered),
        universe_size=universe_size,
        greedy_iterations=iterations,
        approximation_ratio=approx_ratio,
        harmonic_bound=round(harmonic_bound, 6),
        coverage_map=coverage_map,
        pod_costs=pod_costs,
        uncovered_items=uncovered_items,
    )
