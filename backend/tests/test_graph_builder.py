"""
test_graph_builder.py
=====================
Unit tests for core/graph_builder.py.
"""
from __future__ import annotations

import pytest
import networkx as nx

from core.graph_builder import build_graph, shortest_path_length, shortest_path


class TestBuildGraph:

    def test_node_count_no_obstacles(self):
        G = build_graph(4, 4, [], [])
        assert G.number_of_nodes() == 16

    def test_obstacle_removes_nodes(self):
        G = build_graph(4, 4, [{"row": 0, "col": 0}, {"row": 1, "col": 1}], [])
        assert G.number_of_nodes() == 14
        assert (0, 0) not in G
        assert (1, 1) not in G

    def test_edges_are_weight_1(self, small_graph):
        for u, v, data in small_graph.edges(data=True):
            assert data["weight"] == 1

    def test_narrow_aisle_marked(self):
        G = build_graph(
            3, 3, [],
            [{"from": {"row": 1, "col": 0}, "to": {"row": 1, "col": 1}}],
        )
        assert G[(1, 0)][(1, 1)]["narrow"] is True
        # Symmetric
        assert G[(1, 1)][(1, 0)]["narrow"] is True

    def test_non_narrow_edges_default_false(self, narrow_graph):
        for u, v, data in narrow_graph.edges(data=True):
            # Vertical edges should not be narrow
            if u[1] == v[1]:   # same column ⟹ vertical
                assert data.get("narrow", False) is False

    def test_obstacle_cell_has_no_edges(self):
        G = build_graph(3, 3, [{"row": 1, "col": 1}], [])
        assert (1, 1) not in G

    def test_disconnected_graph_possible_with_obstacles(self):
        # Block the centre column entirely → left and right halves disconnected
        obs = [{"row": r, "col": 1} for r in range(3)]
        G = build_graph(3, 3, obs, [])
        assert not nx.is_connected(G)

    def test_4_connectivity(self, small_graph):
        # Corner node (0,0) should have exactly 2 neighbours
        assert len(list(small_graph.neighbors((0, 0)))) == 2
        # Centre node (2,2) should have exactly 4 neighbours
        assert len(list(small_graph.neighbors((2, 2)))) == 4


class TestShortestPath:

    def test_adjacent_cells(self, small_graph):
        assert shortest_path_length(small_graph, (0, 0), (0, 1)) == 1.0

    def test_diagonal_cells(self, small_graph):
        # Manhattan distance in a grid
        assert shortest_path_length(small_graph, (0, 0), (4, 4)) == 8.0

    def test_unreachable_returns_inf(self, obstacle_graph):
        # (2,2) is an obstacle — node not in graph
        assert shortest_path_length(obstacle_graph, (0, 0), (2, 2)) == float("inf")

    def test_same_node(self, small_graph):
        assert shortest_path_length(small_graph, (2, 2), (2, 2)) == 0.0

    def test_path_length_matches_sequence(self, small_graph):
        path = shortest_path(small_graph, (0, 0), (2, 3))
        length = shortest_path_length(small_graph, (0, 0), (2, 3))
        assert len(path) - 1 == int(length)

    def test_no_path_returns_empty_list(self, obstacle_graph):
        path = shortest_path(obstacle_graph, (0, 0), (2, 2))
        assert path == []
