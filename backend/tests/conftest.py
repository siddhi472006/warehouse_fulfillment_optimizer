"""
conftest.py
===========
Shared pytest fixtures used across all test modules.

Fixtures
--------
small_graph      : 5×5 open grid (no obstacles, no narrow aisles)
narrow_graph     : 5×5 grid with a horizontal narrow-aisle strip
simple_pods      : Three pods covering disjoint item sets
simple_orders    : Two orders covering subsets of pod items
simple_stations  : Two pick stations at top and bottom rows
simple_robots    : Two robots at opposite corners
"""
from __future__ import annotations

import sys
import os

# Allow direct imports of backend.core regardless of install
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import networkx as nx

from core.graph_builder import build_graph


# ─────────────────────────────────────────────────────────────────────────────
# Graph fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def small_graph() -> nx.Graph:
    """Plain 5×5 grid — no obstacles, no narrow aisles."""
    return build_graph(
        rows=5, cols=5,
        obstacles=[],
        narrow_aisles=[],
    )


@pytest.fixture
def narrow_graph() -> nx.Graph:
    """
    5×5 grid where the entire row-2 horizontal corridor is narrow.
    Narrow edges: (2,0)-(2,1), (2,1)-(2,2), (2,2)-(2,3), (2,3)-(2,4).
    """
    narrow_aisles = [
        {"from": {"row": 2, "col": c}, "to": {"row": 2, "col": c + 1}}
        for c in range(4)
    ]
    return build_graph(
        rows=5, cols=5,
        obstacles=[],
        narrow_aisles=narrow_aisles,
    )


@pytest.fixture
def obstacle_graph() -> nx.Graph:
    """5×5 grid with two obstacle cells blocking the centre column."""
    return build_graph(
        rows=5, cols=5,
        obstacles=[{"row": 2, "col": 2}, {"row": 1, "col": 2}],
        narrow_aisles=[],
    )


# ─────────────────────────────────────────────────────────────────────────────
# Domain-object fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def simple_pods() -> list[dict]:
    return [
        {"pod_id": "P1", "position": {"row": 1, "col": 0}, "items": ["SKU-A", "SKU-B"]},
        {"pod_id": "P2", "position": {"row": 3, "col": 4}, "items": ["SKU-B", "SKU-C"]},
        {"pod_id": "P3", "position": {"row": 0, "col": 4}, "items": ["SKU-C", "SKU-D"]},
    ]


@pytest.fixture
def simple_orders() -> list[dict]:
    return [
        {"order_id": "O1", "items": ["SKU-A", "SKU-B"], "priority": 1, "deadline_seconds": 120},
        {"order_id": "O2", "items": ["SKU-B", "SKU-C"], "priority": 2, "deadline_seconds": 180},
    ]


@pytest.fixture
def simple_stations() -> list[dict]:
    return [
        {"station_id": "S1", "position": {"row": 0, "col": 2}, "capacity": 2},
        {"station_id": "S2", "position": {"row": 4, "col": 2}, "capacity": 2},
    ]


@pytest.fixture
def simple_robots() -> list[dict]:
    return [
        {"robot_id": "R1", "start_position": {"row": 0, "col": 0}, "speed_cells_per_second": 1.0},
        {"robot_id": "R2", "start_position": {"row": 4, "col": 4}, "speed_cells_per_second": 1.0},
    ]
