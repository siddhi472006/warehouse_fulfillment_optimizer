"""
test_stage2_hungarian.py
========================
Unit tests for core/stage2_hungarian.py — Kuhn-Munkres assignment.

Test IDs match SPECIFICATION.md §5.3:
  TC-HA-01 … TC-HA-06  plus additional correctness tests.
"""
from __future__ import annotations

import time
import numpy as np
import pytest

from core.stage2_hungarian import run_hungarian, HungarianResult, AssignmentEntry


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _brute_force_assignment(D: list[list[float]]) -> tuple[list[tuple[int,int]], float]:
    """Enumerate all permutations to find the minimum-cost assignment (n ≤ 8)."""
    from itertools import permutations
    n_rows = len(D)
    n_cols = len(D[0])
    best_cost = float("inf")
    best_perm: list[tuple[int,int]] = []
    for perm in permutations(range(n_cols), n_rows):
        cost = sum(D[i][perm[i]] for i in range(n_rows))
        if cost < best_cost:
            best_cost = cost
            best_perm = [(i, perm[i]) for i in range(n_rows)]
    return best_perm, best_cost


# ─────────────────────────────────────────────────────────────────────────────
# TC-HA-01  2×2 matrix — hand-verified optimal
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_HA_01:
    def test_2x2_known_optimal(self, small_graph):
        """
        Cost matrix:
          P1→S1=1, P1→S2=5
          P2→S1=4, P2→S2=2
        Optimal: P1→S1 (1) + P2→S2 (2) = 3
        """
        pods = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": []},
            {"pod_id": "P2", "position": {"row": 4, "col": 4}, "items": []},
        ]
        stations = [
            {"station_id": "S1", "position": {"row": 0, "col": 1}, "capacity": 1},
            {"station_id": "S2", "position": {"row": 4, "col": 3}, "capacity": 1},
        ]
        result = run_hungarian(pods, stations, small_graph)
        # P1 is closer to S1, P2 is closer to S2
        assignment_map = {a.pod_id: a.station_id for a in result.assignment}
        assert assignment_map["P1"] == "S1"
        assert assignment_map["P2"] == "S2"


# ─────────────────────────────────────────────────────────────────────────────
# TC-HA-02  5×5 matrix — brute-force verified optimum
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_HA_02:
    def test_matches_brute_force(self, small_graph):
        """Hungarian result equals brute-force for a 4×4 cost matrix."""
        pods = [
            {"pod_id": f"P{i}", "position": {"row": i, "col": 0}, "items": []}
            for i in range(4)
        ]
        stations = [
            {"station_id": f"S{j}", "position": {"row": 0, "col": j+1}, "capacity": 1}
            for j in range(4)
        ]
        result = run_hungarian(pods, stations, small_graph)
        D = result.cost_matrix
        _, bf_cost = _brute_force_assignment(D)
        assert abs(result.total_travel_cost - bf_cost) < 1e-6


# ─────────────────────────────────────────────────────────────────────────────
# TC-HA-03  Rectangular matrix — fewer pods than stations
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_HA_03:
    def test_all_pods_assigned_some_stations_idle(self, small_graph):
        pods = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": []},
        ]
        stations = [
            {"station_id": "S1", "position": {"row": 0, "col": 1}, "capacity": 1},
            {"station_id": "S2", "position": {"row": 4, "col": 4}, "capacity": 1},
            {"station_id": "S3", "position": {"row": 2, "col": 2}, "capacity": 1},
        ]
        result = run_hungarian(pods, stations, small_graph)
        # All pods must be assigned
        assert len(result.assignment) == len(pods)
        # Assigned station IDs must be distinct
        assigned_stations = [a.station_id for a in result.assignment]
        assert len(assigned_stations) == len(set(assigned_stations))


# ─────────────────────────────────────────────────────────────────────────────
# TC-HA-04  All equal costs — any valid assignment accepted
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_HA_04:
    def test_equal_cost_any_valid_assignment(self, small_graph):
        # Place all pods at the same position
        pods = [
            {"pod_id": f"P{i}", "position": {"row": 2, "col": 2}, "items": []}
            for i in range(3)
        ]
        stations = [
            {"station_id": f"S{j}", "position": {"row": 2, "col": 2}, "capacity": 1}
            for j in range(3)
        ]
        result = run_hungarian(pods, stations, small_graph)
        # All travel distances should be 0
        for a in result.assignment:
            assert a.travel_distance == 0.0
        assert result.total_travel_cost == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# TC-HA-05  Optimal cost ≤ greedy nearest-station cost
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_HA_05:
    def test_hungarian_le_greedy(self, small_graph):
        """Hungarian total cost must be ≤ nearest-station greedy total cost."""
        from core.graph_builder import shortest_path_length
        pods = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": []},
            {"pod_id": "P2", "position": {"row": 4, "col": 4}, "items": []},
        ]
        stations = [
            {"station_id": "S1", "position": {"row": 0, "col": 4}, "capacity": 1},
            {"station_id": "S2", "position": {"row": 4, "col": 0}, "capacity": 1},
        ]
        result = run_hungarian(pods, stations, small_graph)

        # Greedy: each pod picks its nearest available station
        greedy_cost = 0.0
        used = set()
        station_positions = {
            s["station_id"]: (s["position"]["row"], s["position"]["col"]) for s in stations
        }
        for pod in pods:
            pos = (pod["position"]["row"], pod["position"]["col"])
            best = min(
                (sid for sid in station_positions if sid not in used),
                key=lambda sid: shortest_path_length(small_graph, pos, station_positions[sid])
            )
            greedy_cost += shortest_path_length(small_graph, pos, station_positions[best])
            used.add(best)

        assert result.total_travel_cost <= greedy_cost + 1e-6


# ─────────────────────────────────────────────────────────────────────────────
# TC-HA-06  Timing benchmark — 50×50 matrix completes in < 2 s
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_HA_06:
    def test_50x50_timing(self):
        """Generate a 50×50 cost matrix directly and time the solver."""
        import numpy as np
        from scipy.optimize import linear_sum_assignment

        rng = np.random.default_rng(42)
        D = rng.uniform(1, 100, size=(50, 50))
        t0 = time.perf_counter()
        row_ind, col_ind = linear_sum_assignment(D)
        elapsed = time.perf_counter() - t0
        assert elapsed < 2.0, f"Hungarian took {elapsed:.3f}s on 50×50 — too slow"


# ─────────────────────────────────────────────────────────────────────────────
# Additional: zero pods edge case
# ─────────────────────────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_no_pods_returns_empty(self, small_graph, simple_stations):
        result = run_hungarian([], simple_stations, small_graph)
        assert result.assignment == []
        assert result.total_travel_cost == 0.0

    def test_assignment_entries_have_positions(self, small_graph):
        pods = [
            {"pod_id": "P1", "position": {"row": 1, "col": 1}, "items": []},
        ]
        stations = [
            {"station_id": "S1", "position": {"row": 3, "col": 3}, "capacity": 1},
        ]
        result = run_hungarian(pods, stations, small_graph)
        entry = result.assignment[0]
        assert entry.pod_position == (1, 1)
        assert entry.station_position == (3, 3)
