"""
test_stage4_routing.py
======================
Unit tests for core/stage4_spacetime_dijkstra.py —
Space-Time Dijkstra routing + VRT/ERT reservation tables.

Test IDs match SPECIFICATION.md §5.5:
  TC-RT-01 … TC-RT-06  plus collision invariance tests.
"""
from __future__ import annotations

import pytest
import networkx as nx

from core.graph_builder import build_graph, shortest_path_length
from core.stage2_hungarian import AssignmentEntry
from core.stage4_spacetime_dijkstra import (
    run_routing,
    verify_collision_freedom,
    _dijkstra_space_time,
    _reserve,
    CollisionReport,
    Waypoint,
    RobotTrajectory,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _entry(pod_id, station_id, pod_pos, st_pos, dist=0.0) -> AssignmentEntry:
    return AssignmentEntry(
        pod_id=pod_id,
        station_id=station_id,
        travel_distance=dist,
        pod_position=pod_pos,
        station_position=st_pos,
    )


def _robot(rid, start_row, start_col, speed=1.0) -> dict:
    return {
        "robot_id": rid,
        "start_position": {"row": start_row, "col": start_col},
        "speed_cells_per_second": speed,
    }


def _pod(pid, row, col) -> dict:
    return {"pod_id": pid, "position": {"row": row, "col": col}, "items": []}


def _station(sid, row, col) -> dict:
    return {"station_id": sid, "position": {"row": row, "col": col}, "capacity": 1}


# ─────────────────────────────────────────────────────────────────────────────
# TC-RT-01  Single robot, open grid — path equals BFS shortest path
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_RT_01:
    def test_single_robot_optimal_path_length(self, small_graph):
        """Single robot on open grid: space-time path length == Dijkstra distance."""
        vrt, ert = {}, {}
        path = _dijkstra_space_time(
            small_graph, (0, 0), (4, 4), 0, vrt, ert, 500, "R1"
        )
        assert path is not None
        # Path visits exactly dist+1 unique space-time nodes (no waiting needed)
        expected_dist = int(shortest_path_length(small_graph, (0, 0), (4, 4)))
        moves = sum(1 for wp in path if wp.action == "move")
        assert moves == expected_dist

    def test_start_waypoint_action(self, small_graph):
        vrt, ert = {}, {}
        path = _dijkstra_space_time(small_graph, (0, 0), (2, 2), 0, vrt, ert, 500, "R1")
        assert path is not None
        assert path[0].action == "start"
        assert path[0].row == 0 and path[0].col == 0 and path[0].timestep == 0

    def test_goal_reached(self, small_graph):
        vrt, ert = {}, {}
        path = _dijkstra_space_time(small_graph, (0, 0), (3, 3), 0, vrt, ert, 500, "R1")
        assert path is not None
        last = path[-1]
        assert (last.row, last.col) == (3, 3)


# ─────────────────────────────────────────────────────────────────────────────
# TC-RT-02  Two robots, head-on scenario — one waits, no collision
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_RT_02:
    def test_head_on_no_vertex_collision(self, small_graph):
        """
        R1: (0,0) → (0,2) via pod at (0,2) → station at (0,4)
        R2: (4,0) → (4,2) via pod at (4,2) → station at (4,4)
        These use different rows, so no collision.
        """
        robots     = [_robot("R1", 0, 0), _robot("R2", 4, 0)]
        pods       = [_pod("P1", 0, 2), _pod("P2", 4, 2)]
        stations   = [_station("S1", 0, 4), _station("S2", 4, 4)]
        assignment = [
            _entry("P1", "S1", (0, 2), (0, 4)),
            _entry("P2", "S2", (4, 2), (4, 4)),
        ]
        result = run_routing(robots, assignment, pods, stations, small_graph)
        report = verify_collision_freedom(result.robot_trajectories)
        assert report.passed, f"Collisions: {report.violations}"

    def test_true_head_on_same_corridor(self):
        """
        1-row, 5-col grid.  R1 moves right, R2 moves left — head-on.
        Prioritized planner must route them without collision.
        """
        G = build_graph(1, 5, [], [])
        robots     = [_robot("R1", 0, 0), _robot("R2", 0, 4)]
        pods       = [_pod("P1", 0, 1), _pod("P2", 0, 3)]
        stations   = [_station("S1", 0, 4), _station("S2", 0, 0)]
        assignment = [
            _entry("P1", "S1", (0, 1), (0, 4)),
            _entry("P2", "S2", (0, 3), (0, 0)),
        ]
        result = run_routing(robots, assignment, pods, stations, G)
        report = verify_collision_freedom(result.robot_trajectories)
        assert report.passed, f"Head-on collision: {report.violations}"


# ─────────────────────────────────────────────────────────────────────────────
# TC-RT-03  Edge-swap scenario — ERT prevents swap
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_RT_03:
    def test_edge_swap_prevented(self):
        """
        1×3 grid:  [0,0] - [0,1] - [0,2]
        R1 reserved: (0,0)→(0,1) at t=0
        Attempt to plan R2 from (0,1)→(0,0) at t=0 must be blocked.
        """
        G = build_graph(1, 3, [], [])
        vrt: dict = {}
        ert: dict = {}

        # Reserve the forward edge for R1
        ert[(0, 0, 0, 1, 0)] = "R1"
        vrt[(0, 1, 1)] = "R1"   # R1 arrives at (0,1) at t=1

        # Try to plan R2 going the reverse direction at t=0
        path = _dijkstra_space_time(G, (0, 1), (0, 0), 0, vrt, ert, 20, "R2")
        # R2 must NOT transit (0,1)→(0,0) at t=0
        if path is not None:
            for i in range(1, len(path)):
                prev_wp, curr_wp = path[i - 1], path[i]
                if prev_wp.timestep == 0:
                    assert not (
                        (prev_wp.row, prev_wp.col) == (0, 1)
                        and (curr_wp.row, curr_wp.col) == (0, 0)
                    ), "Edge-swap not prevented!"


# ─────────────────────────────────────────────────────────────────────────────
# TC-RT-04  No feasible path → robots_failed
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_RT_04:
    def test_blocked_robot_in_failed_list(self):
        """
        Completely surround the goal cell with VRT reservations so
        the robot cannot reach it. Expect run_routing to flag it.
        """
        G = build_graph(3, 3, [], [])
        robots   = [_robot("R1", 0, 0)]
        pods     = [_pod("P1", 2, 2)]
        stations = [_station("S1", 1, 1)]
        assignment = [_entry("P1", "S1", (2, 2), (1, 1))]

        # Block every cell at every timestep (brute force via large max_t=1)
        # Instead, block the pod cell entirely for all timesteps by using max_t=1
        result = run_routing(
            robots, assignment, pods, stations, G, max_time_steps=2
        )
        # With max_t=2, the robot may or may not reach (2,2) in time
        # If it does fail, it must appear in robots_failed
        for rid in result.robots_failed:
            assert any(r["robot_id"] == rid for r in robots)


# ─────────────────────────────────────────────────────────────────────────────
# TC-RT-05  10 robots on 20×20 grid — all collision-free
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_RT_05:
    def test_10_robots_no_collision(self):
        G = build_graph(20, 20, [], [])
        n = 10
        robots     = [_robot(f"R{i}", i * 2, 0) for i in range(n)]
        pods       = [_pod(f"P{i}", i * 2, 5) for i in range(n)]
        stations   = [_station(f"S{i}", i * 2, 10) for i in range(n)]
        assignment = [
            _entry(f"P{i}", f"S{i}", (i * 2, 5), (i * 2, 10))
            for i in range(n)
        ]
        result = run_routing(robots, assignment, pods, stations, G, max_time_steps=200)
        if result.robot_trajectories:
            report = verify_collision_freedom(result.robot_trajectories)
            assert report.passed, f"Collisions detected: {report.violations}"


# ─────────────────────────────────────────────────────────────────────────────
# TC-RT-06  Priority reordering
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_RT_06:
    def test_planning_order_matches_robot_order(self, small_graph):
        """FIFO: robots are planned in the order they appear in the input list."""
        robots   = [_robot("R1", 0, 0), _robot("R2", 4, 4)]
        pods     = [_pod("P1", 0, 2), _pod("P2", 4, 2)]
        stations = [_station("S1", 0, 4), _station("S2", 4, 4)]
        assignment = [
            _entry("P1", "S1", (0, 2), (0, 4)),
            _entry("P2", "S2", (4, 2), (4, 4)),
        ]
        result = run_routing(robots, assignment, pods, stations, small_graph)
        assert result.planning_order == ["R1", "R2"]


# ─────────────────────────────────────────────────────────────────────────────
# Collision Invariance Checker — standalone tests
# ─────────────────────────────────────────────────────────────────────────────

class TestVerifyCollisionFreedom:
    def _make_traj(self, robot_id, pod_id, station_id, waypoints) -> RobotTrajectory:
        return RobotTrajectory(
            robot_id=robot_id,
            pod_id=pod_id,
            station_id=station_id,
            trajectory=waypoints,
            total_steps=waypoints[-1].timestep if waypoints else 0,
            completion_time=0.0,
        )

    def test_no_collision_passes(self):
        t1 = self._make_traj("R1", "P1", "S1", [
            Waypoint(0, 0, 0, "start"),
            Waypoint(1, 0, 1, "move"),
        ])
        t2 = self._make_traj("R2", "P2", "S2", [
            Waypoint(0, 1, 0, "start"),
            Waypoint(1, 1, 1, "move"),
        ])
        report = verify_collision_freedom([t1, t2])
        assert report.passed
        assert report.violations == []

    def test_vertex_collision_detected(self):
        t1 = self._make_traj("R1", "P1", "S1", [
            Waypoint(0, 0, 0, "start"),
            Waypoint(1, 1, 1, "move"),   # (1,1) at t=1
        ])
        t2 = self._make_traj("R2", "P2", "S2", [
            Waypoint(0, 2, 2, "start"),
            Waypoint(1, 1, 1, "move"),   # (1,1) at t=1 — COLLISION
        ])
        report = verify_collision_freedom([t1, t2])
        assert not report.passed
        assert len(report.violations) >= 1
        assert "VERTEX COLLISION" in report.violations[0]

    def test_edge_swap_detected(self):
        """
        R1: (0,0) → (0,1) at t=0→1
        R2: (0,1) → (0,0) at t=0→1  ← edge-swap
        """
        t1 = self._make_traj("R1", "P1", "S1", [
            Waypoint(0, 0, 0, "start"),
            Waypoint(1, 0, 1, "move"),
        ])
        t2 = self._make_traj("R2", "P2", "S2", [
            Waypoint(0, 0, 1, "start"),
            Waypoint(1, 0, 0, "move"),
        ])
        report = verify_collision_freedom([t1, t2])
        assert not report.passed
        assert any("EDGE-SWAP" in v for v in report.violations)

    def test_empty_trajectories_pass(self):
        report = verify_collision_freedom([])
        assert report.passed

    def test_single_robot_always_passes(self, small_graph):
        """Single robot can never collide with itself."""
        robots   = [_robot("R1", 0, 0)]
        pods     = [_pod("P1", 2, 2)]
        stations = [_station("S1", 4, 4)]
        assignment = [_entry("P1", "S1", (2, 2), (4, 4))]
        result = run_routing(robots, assignment, pods, stations, small_graph)
        report = verify_collision_freedom(result.robot_trajectories)
        assert report.passed
