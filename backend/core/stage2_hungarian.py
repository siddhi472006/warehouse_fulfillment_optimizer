"""
stage2_hungarian.py
===================
Stage 2 of the fulfillment pipeline: **Pod-to-Station Optimal Assignment**
via the Kuhn-Munkres (Hungarian) Algorithm.

Problem
-------
Given
  • Selected pods  P* = {p_1, …, p_q}   (from Stage 1)
  • Pick stations  S  = {s_1, …, s_p}   (p ≥ q)
  • Cost matrix    D[j][k] = Dijkstra dist(pod_j.pos, station_k.pos)

Find the minimum-cost injective mapping  π*: P* → S  such that
  Σ_j D[j][π*(j)]  is minimised.

Solver
------
scipy.optimize.linear_sum_assignment  — O(n³) implementation of the
Hungarian algorithm, guaranteed globally optimal.

Public API
----------
run_hungarian(selected_pods, stations, G) -> HungarianResult
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment
import networkx as nx

from .graph_builder import shortest_path_length, Position


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclasses
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class AssignmentEntry:
    """A single pod → station pairing with associated travel distance."""

    pod_id: str
    station_id: str
    travel_distance: float
    # Convenience attributes used by downstream stages
    pod_position: Position | None = None
    station_position: Position | None = None


@dataclass
class HungarianResult:
    """Output of the Kuhn-Munkres assignment stage."""

    assignment: list[AssignmentEntry]
    """Optimal pod → station mapping, one entry per selected pod."""

    cost_matrix: list[list[float]]
    """Full D[pod_index][station_index] distance matrix (for debug / visualisation)."""

    total_travel_cost: float
    """Sum of travel distances across all assignments."""

    algorithm: str = "kuhn_munkres"


# ─────────────────────────────────────────────────────────────────────────────
# Core algorithm
# ─────────────────────────────────────────────────────────────────────────────

def run_hungarian(
    selected_pods: list[dict],
    stations: list[dict],
    G: nx.Graph,
) -> HungarianResult:
    """
    Solve the pod-to-station Linear Assignment Problem (LAP).

    Parameters
    ----------
    selected_pods : Pod dicts chosen by Stage 1.
                    Each must have ``pod_id`` and ``position: {row, col}``.
    stations      : All pick-station dicts.
                    Each must have ``station_id`` and ``position: {row, col}``.
    G             : Warehouse graph for Dijkstra distance computation.

    Returns
    -------
    HungarianResult
    """
    n_pods     = len(selected_pods)
    n_stations = len(stations)

    if n_pods == 0:
        return HungarianResult(
            assignment=[],
            cost_matrix=[],
            total_travel_cost=0.0,
        )

    # ── Build cost matrix D ──────────────────────────────────────────────────
    # Rows = pods, Columns = stations.
    # Pad with a large sentinel (1e9) for structurally infeasible (unreachable) pairs.
    SENTINEL = 1e9
    D = np.full((n_pods, n_stations), fill_value=SENTINEL, dtype=float)

    pod_positions: list[Position] = [
        (int(p["position"]["row"]), int(p["position"]["col"])) for p in selected_pods
    ]
    station_positions: list[Position] = [
        (int(s["position"]["row"]), int(s["position"]["col"])) for s in stations
    ]

    for i, pod_pos in enumerate(pod_positions):
        for j, st_pos in enumerate(station_positions):
            dist = shortest_path_length(G, pod_pos, st_pos)
            D[i][j] = dist  # may be inf if unreachable; scipy handles inf gracefully

    # ── Solve LAP ────────────────────────────────────────────────────────────
    row_ind, col_ind = linear_sum_assignment(D)

    # ── Build result ─────────────────────────────────────────────────────────
    assignment: list[AssignmentEntry] = []
    total_cost: float = 0.0

    for i, j in zip(row_ind, col_ind):
        dist = float(D[i][j])
        assignment.append(
            AssignmentEntry(
                pod_id=selected_pods[i]["pod_id"],
                station_id=stations[j]["station_id"],
                travel_distance=dist,
                pod_position=pod_positions[i],
                station_position=station_positions[j],
            )
        )
        total_cost += dist

    return HungarianResult(
        assignment=assignment,
        cost_matrix=D.tolist(),
        total_travel_cost=total_cost,
    )
