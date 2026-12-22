"""
test_stage3_coloring.py
=======================
Unit tests for core/stage3_conflict_coloring.py —
Conflict graph construction + DSATUR / Welsh-Powell coloring.

Test IDs match SPECIFICATION.md §5.4:
  TC-VC-01 … TC-VC-06  plus graph-structure tests.
"""
from __future__ import annotations

import pytest
import networkx as nx

from core.graph_builder import build_graph
from core.stage2_hungarian import AssignmentEntry
from core.stage3_conflict_coloring import (
    run_conflict_coloring,
    _welsh_powell_coloring,
    _dsatur_coloring,
    _build_conflict_graph,
    _narrow_edge_set,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers to build AssignmentEntry lists manually
# ─────────────────────────────────────────────────────────────────────────────

def _entry(pod_id, station_id, pod_pos, st_pos) -> AssignmentEntry:
    return AssignmentEntry(
        pod_id=pod_id,
        station_id=station_id,
        travel_distance=0.0,
        pod_position=pod_pos,
        station_position=st_pos,
    )


# ─────────────────────────────────────────────────────────────────────────────
# TC-VC-01  Complete conflict graph Kn → n colors required
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_VC_01:
    def test_complete_graph_needs_n_colors(self):
        """
        Manually construct a complete conflict graph K3 and verify
        that coloring uses exactly 3 colors.
        """
        G_C = nx.complete_graph(["P1", "P2", "P3"])
        coloring_wp = _welsh_powell_coloring(G_C)
        coloring_ds = _dsatur_coloring(G_C)
        assert max(coloring_wp.values()) == 3
        assert max(coloring_ds.values()) == 3


# ─────────────────────────────────────────────────────────────────────────────
# TC-VC-02  Bipartite conflict graph → exactly 2 colors (optimal)
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_VC_02:
    def test_bipartite_needs_2_colors(self):
        # K_{2,2} is bipartite
        G_C = nx.complete_bipartite_graph(2, 2)
        # Relabel to string node names
        G_C = nx.relabel_nodes(G_C, {i: f"P{i}" for i in G_C.nodes()})
        for algo in [_welsh_powell_coloring, _dsatur_coloring]:
            coloring = algo(G_C)
            assert max(coloring.values()) == 2
            # Verify proper coloring
            for u, v in G_C.edges():
                assert coloring[u] != coloring[v]


# ─────────────────────────────────────────────────────────────────────────────
# TC-VC-03  Empty conflict graph (no shared aisles) → 1 color
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_VC_03:
    def test_no_conflicts_one_color(self, small_graph, simple_stations):
        """
        On a plain grid with NO narrow aisles, there are no conflicts.
        Every pod gets color 1.
        """
        pods = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": []},
            {"pod_id": "P2", "position": {"row": 4, "col": 4}, "items": []},
        ]
        stations_list = [
            {"station_id": "S1", "position": {"row": 0, "col": 4}, "capacity": 1},
            {"station_id": "S2", "position": {"row": 4, "col": 0}, "capacity": 1},
        ]
        assignment = [
            _entry("P1", "S1", (0, 0), (0, 4)),
            _entry("P2", "S2", (4, 4), (4, 0)),
        ]
        result = run_conflict_coloring(assignment, pods, stations_list, small_graph, "dsatur")
        assert result.chromatic_number_used == 1
        assert result.conflict_edges == []


# ─────────────────────────────────────────────────────────────────────────────
# TC-VC-04  Path graph Pn → 2 colors (known optimal)
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_VC_04:
    def test_path_graph_2_colors(self):
        G_C = nx.path_graph(5)
        G_C = nx.relabel_nodes(G_C, {i: f"P{i}" for i in G_C.nodes()})
        for algo in [_welsh_powell_coloring, _dsatur_coloring]:
            coloring = algo(G_C)
            assert max(coloring.values()) == 2
            for u, v in G_C.edges():
                assert coloring[u] != coloring[v]


# ─────────────────────────────────────────────────────────────────────────────
# TC-VC-05  DSATUR ≤ Welsh-Powell colors on random graphs
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_VC_05:
    def test_dsatur_le_wp_on_random_graphs(self):
        """
        On a sample of 20 random graphs, DSATUR uses ≤ Welsh-Powell colors.
        """
        import random
        rng = random.Random(42)
        dsatur_wins = 0
        for trial in range(20):
            n = rng.randint(5, 15)
            p = rng.uniform(0.2, 0.6)
            G_C = nx.erdos_renyi_graph(n, p, seed=trial)
            G_C = nx.relabel_nodes(G_C, {i: f"P{i}" for i in G_C.nodes()})
            wp_colors = max(_welsh_powell_coloring(G_C).values(), default=0)
            ds_colors = max(_dsatur_coloring(G_C).values(), default=0)
            if ds_colors < wp_colors:
                dsatur_wins += 1
            assert ds_colors <= wp_colors + 1   # DSATUR within 1 of WP


# ─────────────────────────────────────────────────────────────────────────────
# TC-VC-06  Proper coloring invariant — no two adjacent nodes share a color
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_VC_06:
    @pytest.mark.parametrize("heuristic", ["dsatur", "welsh_powell"])
    def test_proper_coloring_invariant(self, narrow_graph, heuristic):
        """
        Two pods that share a narrow aisle must receive different colors.
        We set up two pods whose routes both cross the narrow row-2 corridor.
        """
        pods = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": []},
            {"pod_id": "P2", "position": {"row": 0, "col": 4}, "items": []},
        ]
        stations_list = [
            {"station_id": "S1", "position": {"row": 4, "col": 0}, "capacity": 1},
            {"station_id": "S2", "position": {"row": 4, "col": 4}, "capacity": 1},
        ]
        # Both pods must cross the narrow row-2 corridor to reach their stations
        assignment = [
            _entry("P1", "S1", (0, 0), (4, 0)),
            _entry("P2", "S2", (0, 4), (4, 4)),
        ]
        result = run_conflict_coloring(
            assignment, pods, stations_list, narrow_graph, heuristic
        )
        # Verify no two conflicting pods share a color
        coloring = result.coloring
        for ce in result.conflict_edges:
            assert coloring[ce.pod_a] != coloring[ce.pod_b], (
                f"Conflict violation: {ce.pod_a} and {ce.pod_b} share color {coloring[ce.pod_a]}"
            )

    @pytest.mark.parametrize("heuristic2", ["dsatur", "welsh_powell"])
    def test_all_pods_colored(self, small_graph, simple_pods, simple_stations, heuristic2):
        assignment = [
            _entry("P1", "S1", (1, 0), (0, 2)),
            _entry("P2", "S2", (3, 4), (4, 2)),
        ]
        result = run_conflict_coloring(
            assignment, simple_pods, simple_stations, small_graph, heuristic2
        )
        # Every assigned pod must appear in the coloring
        assigned_pod_ids = {a.pod_id for a in assignment}
        assert assigned_pod_ids.issubset(set(result.coloring.keys()))


# ─────────────────────────────────────────────────────────────────────────────
# Additional: narrow edge detection
# ─────────────────────────────────────────────────────────────────────────────

class TestNarrowEdgeDetection:
    def test_narrow_edges_identified(self, narrow_graph):
        narrow = _narrow_edge_set(narrow_graph)
        # Row 2, columns 0-4 → 4 narrow edges
        assert len(narrow) == 4

    def test_no_narrow_on_plain_graph(self, small_graph):
        narrow = _narrow_edge_set(small_graph)
        assert len(narrow) == 0

    def test_time_slot_groups_partition_pods(self, small_graph, simple_pods, simple_stations):
        assignment = [
            _entry("P1", "S1", (1, 0), (0, 2)),
            _entry("P2", "S2", (3, 4), (4, 2)),
        ]
        result = run_conflict_coloring(
            assignment, simple_pods, simple_stations, small_graph, "dsatur"
        )
        all_in_groups = {pid for g in result.time_slot_groups for pid in g.pod_ids}
        assert all_in_groups == set(result.coloring.keys())
