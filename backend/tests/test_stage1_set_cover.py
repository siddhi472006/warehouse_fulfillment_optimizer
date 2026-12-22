"""
test_stage1_set_cover.py
========================
Unit tests for core/stage1_set_cover.py — Greedy Weighted Set Cover.

Test IDs match SPECIFICATION.md §5.2:
  TC-SC-01 … TC-SC-06  plus additional edge-case tests.
"""
from __future__ import annotations

import math
import pytest

from core.stage1_set_cover import run_set_cover, SetCoverResult


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_request(orders, pods, stations, graph):
    return run_set_cover(orders=orders, pods=pods, stations=stations, G=graph)


# ─────────────────────────────────────────────────────────────────────────────
# TC-SC-01  Single order, single pod, full coverage
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_SC_01:
    def test_single_pod_selected(self, small_graph, simple_stations):
        orders = [{"order_id": "O1", "items": ["SKU-A", "SKU-B"]}]
        pods   = [{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["SKU-A", "SKU-B"]}]
        result = _make_request(orders, pods, simple_stations, small_graph)
        assert result.selected_pod_ids == ["P1"]

    def test_all_items_covered(self, small_graph, simple_stations):
        orders = [{"order_id": "O1", "items": ["SKU-A"]}]
        pods   = [{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["SKU-A", "SKU-B"]}]
        result = _make_request(orders, pods, simple_stations, small_graph)
        assert result.total_items_covered == result.universe_size


# ─────────────────────────────────────────────────────────────────────────────
# TC-SC-02  Fully disjoint items — all pods selected
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_SC_02:
    def test_all_pods_selected_when_disjoint(self, small_graph, simple_stations):
        orders = [{"order_id": "O1", "items": ["A", "B", "C"]}]
        pods   = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]},
            {"pod_id": "P2", "position": {"row": 0, "col": 1}, "items": ["B"]},
            {"pod_id": "P3", "position": {"row": 0, "col": 2}, "items": ["C"]},
        ]
        result = _make_request(orders, pods, simple_stations, small_graph)
        assert set(result.selected_pod_ids) == {"P1", "P2", "P3"}


# ─────────────────────────────────────────────────────────────────────────────
# TC-SC-03  Greedy finds exact OPT on a small verifiable instance
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_SC_03:
    def test_greedy_matches_opt_simple(self, small_graph, simple_stations):
        """
        P1 covers {A, B, C} and sits at (0,0) — nearest to any station.
        P2 covers {A} only; P3 covers {B} only.
        Greedy should choose P1 alone (3 items / lowest cost = highest ratio).

        All three pods are placed at (0,0) so they have identical retrieval
        costs, making ratio = #items / cost purely item-count driven.
        P1 wins the first pivot (3 items vs 1 each for P2 and P3).
        """
        orders = [{"order_id": "O1", "items": ["A", "B", "C"]}]
        pods   = [
            # Place all pods at the same cell so cost is equal.
            # Greedy then picks the pod with the most uncovered items → P1.
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A", "B", "C"]},
            {"pod_id": "P2", "position": {"row": 0, "col": 0}, "items": ["A"]},
            {"pod_id": "P3", "position": {"row": 0, "col": 0}, "items": ["B"]},
        ]
        result = _make_request(orders, pods, simple_stations, small_graph)
        # With equal cost, P1 dominates (3 items > 1) and covers everything alone
        assert result.selected_pod_ids == ["P1"]
        assert result.total_items_covered == 3
        assert result.greedy_iterations == 1


# ─────────────────────────────────────────────────────────────────────────────
# TC-SC-04  Approximation ratio within H(|U|) bound
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_SC_04:
    def test_harmonic_bound_holds(self, small_graph, simple_stations):
        """
        Parametric test: for any run, the actual greedy cost cannot
        exceed H(|U|) times the theoretical lower-bound cost.
        We verify the stored harmonic_bound is correctly computed.
        """
        orders = [{"order_id": "O1", "items": [f"SKU-{i}" for i in range(10)]}]
        pods   = [
            {"pod_id": f"P{i}", "position": {"row": 0, "col": i % 5},
             "items": [f"SKU-{i}"]}
            for i in range(10)
        ]
        result = _make_request(orders, pods, simple_stations, small_graph)
        expected_harmonic = sum(1.0 / i for i in range(1, 11))
        assert abs(result.harmonic_bound - expected_harmonic) < 1e-6


# ─────────────────────────────────────────────────────────────────────────────
# TC-SC-05  Empty universe (no items in any order)
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_SC_05:
    def test_zero_pods_selected_for_empty_universe(self, small_graph, simple_stations):
        orders = [{"order_id": "O1", "items": []}]
        pods   = [{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]}]
        result = _make_request(orders, pods, simple_stations, small_graph)
        assert result.selected_pod_ids == []
        assert result.universe_size == 0
        assert result.total_items_covered == 0


# ─────────────────────────────────────────────────────────────────────────────
# TC-SC-06  Infeasible: required item not stocked by any pod
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_SC_06:
    def test_uncovered_items_reported(self, small_graph, simple_stations):
        orders = [{"order_id": "O1", "items": ["RARE-SKU"]}]
        pods   = [{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["OTHER-SKU"]}]
        result = _make_request(orders, pods, simple_stations, small_graph)
        assert "RARE-SKU" in result.uncovered_items
        assert result.total_items_covered == 0

    def test_partial_coverage_flagged(self, small_graph, simple_stations):
        orders = [{"order_id": "O1", "items": ["A", "MISSING"]}]
        pods   = [{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]}]
        result = _make_request(orders, pods, simple_stations, small_graph)
        assert "MISSING" in result.uncovered_items
        assert "P1" in result.selected_pod_ids


# ─────────────────────────────────────────────────────────────────────────────
# Additional: coverage_map correctness
# ─────────────────────────────────────────────────────────────────────────────

class TestCoverageMap:
    def test_coverage_map_keys_match_orders(self, small_graph, simple_stations,
                                             simple_pods, simple_orders):
        result = run_set_cover(simple_orders, simple_pods, simple_stations, small_graph)
        assert set(result.coverage_map.keys()) == {"O1", "O2"}

    def test_coverage_map_values_are_subsets_of_selected(self, small_graph,
                                                           simple_stations,
                                                           simple_pods,
                                                           simple_orders):
        result = run_set_cover(simple_orders, simple_pods, simple_stations, small_graph)
        selected_set = set(result.selected_pod_ids)
        for order_id, covering_pods in result.coverage_map.items():
            assert set(covering_pods).issubset(selected_set)

    def test_greedy_iterations_equals_pods_selected(self, small_graph,
                                                     simple_stations,
                                                     simple_pods,
                                                     simple_orders):
        result = run_set_cover(simple_orders, simple_pods, simple_stations, small_graph)
        assert result.greedy_iterations == len(result.selected_pod_ids)
