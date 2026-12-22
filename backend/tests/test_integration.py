"""
test_integration.py
===================
End-to-end integration tests for the full four-stage pipeline
via core/orchestrator.py.

Test IDs match SPECIFICATION.md §5.6:
  TC-INT-01 … TC-INT-05
"""
from __future__ import annotations

import time
import pytest

from core.orchestrator import run_pipeline
from core.stage4_spacetime_dijkstra import verify_collision_freedom, RobotTrajectory, Waypoint


# ─────────────────────────────────────────────────────────────────────────────
# Shared minimal request builder
# ─────────────────────────────────────────────────────────────────────────────

def _base_request(
    rows=10, cols=10,
    n_robots=2,
    orders=None,
    pods=None,
    stations=None,
    robots=None,
    narrow_aisles=None,
    obstacles=None,
) -> dict:
    return {
        "grid": {
            "rows": rows,
            "cols": cols,
            "obstacles": obstacles or [],
            "narrow_aisles": narrow_aisles or [],
        },
        "orders":   orders   or [],
        "pods":     pods     or [],
        "stations": stations or [],
        "robots":   robots   or [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# TC-INT-01  5 orders, 10 pods, 4 robots, 15×15 grid → success
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_INT_01:
    def test_full_pipeline_success(self):
        orders = [
            {"order_id": f"O{i}", "items": [f"SKU-{i*2}", f"SKU-{i*2+1}"],
             "priority": 1, "deadline_seconds": 300}
            for i in range(5)
        ]
        pods = [
            {"pod_id": f"P{j}", "position": {"row": j, "col": 1},
             "items": [f"SKU-{j}"]}
            for j in range(10)
        ]
        stations = [
            {"station_id": f"S{k}", "position": {"row": k * 3, "col": 14}, "capacity": 2}
            for k in range(4)
        ]
        robots = [
            {"robot_id": f"R{r}", "start_position": {"row": r * 3, "col": 0},
             "speed_cells_per_second": 1.0}
            for r in range(4)
        ]
        request = _base_request(
            rows=15, cols=15,
            orders=orders, pods=pods, stations=stations, robots=robots
        )
        result = run_pipeline(request)
        assert result["status"] in ("success", "partial")
        assert result["metrics"]["orders_fulfilled"] > 0
        assert result["metrics"]["collision_checks_passed"] is True

    def test_collision_invariant_on_full_pipeline(self):
        """The collision checker must pass for every integration test."""
        orders = [
            {"order_id": "O1", "items": ["A", "B"], "priority": 1, "deadline_seconds": 120},
            {"order_id": "O2", "items": ["C", "D"], "priority": 2, "deadline_seconds": 180},
        ]
        pods = [
            {"pod_id": "P1", "position": {"row": 2, "col": 0}, "items": ["A", "B"]},
            {"pod_id": "P2", "position": {"row": 7, "col": 0}, "items": ["C", "D"]},
        ]
        stations = [
            {"station_id": "S1", "position": {"row": 0, "col": 9}, "capacity": 2},
            {"station_id": "S2", "position": {"row": 9, "col": 9}, "capacity": 2},
        ]
        robots = [
            {"robot_id": "R1", "start_position": {"row": 0, "col": 0}, "speed_cells_per_second": 1.0},
            {"robot_id": "R2", "start_position": {"row": 9, "col": 0}, "speed_cells_per_second": 1.0},
        ]
        result = run_pipeline(
            _base_request(rows=10, cols=10, orders=orders, pods=pods,
                          stations=stations, robots=robots)
        )
        assert result["metrics"]["collision_checks_passed"] is True


# ─────────────────────────────────────────────────────────────────────────────
# TC-INT-02  Partial fulfillment — some items unavailable
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_INT_02:
    def test_partial_fulfillment_flagged(self):
        orders = [
            {"order_id": "O1", "items": ["A", "GHOST"], "priority": 1, "deadline_seconds": 120},
        ]
        pods = [
            {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]},
        ]
        stations = [{"station_id": "S1", "position": {"row": 0, "col": 4}, "capacity": 1}]
        robots   = [{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                     "speed_cells_per_second": 1.0}]
        result = run_pipeline(
            _base_request(rows=5, cols=5, orders=orders, pods=pods,
                          stations=stations, robots=robots)
        )
        # GHOST item cannot be covered
        assert result["pipeline_stages"]["stage1_set_cover"]["uncovered_items"] == ["GHOST"]
        assert result["status"] in ("partial", "infeasible")


# ─────────────────────────────────────────────────────────────────────────────
# TC-INT-03  Mid-scale: 10 orders, 10 pods, 5 robots, 20×20 grid
#            (Full 50×50 benchmark is marked @slow and skipped by default;
#             run with:  pytest -m slow)
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_INT_03:
    def test_mid_scale_completes_under_5s(self):
        """10 robots on 20×20 grid — verifiable in < 5 s on any machine."""
        rows, cols = 20, 20
        n = 10
        orders = [
            {"order_id": f"O{i}", "items": [f"SKU-{i}"],
             "priority": 1, "deadline_seconds": 300}
            for i in range(n)
        ]
        pods = [
            {"pod_id": f"P{j}",
             "position": {"row": j * 2, "col": 3},
             "items": [f"SKU-{j}"]}
            for j in range(n)
        ]
        stations = [
            {"station_id": f"S{k}",
             "position": {"row": k * 2, "col": cols - 1},
             "capacity": 2}
            for k in range(n)
        ]
        robots = [
            {"robot_id": f"R{r}",
             "start_position": {"row": r * 2, "col": 0},
             "speed_cells_per_second": 1.0}
            for r in range(n)
        ]
        request = _base_request(
            rows=rows, cols=cols,
            orders=orders, pods=pods, stations=stations, robots=robots
        )
        t0 = time.perf_counter()
        result = run_pipeline(request, config={"max_time_steps": 100})
        elapsed = time.perf_counter() - t0

        assert elapsed < 5.0, f"Pipeline took {elapsed:.2f}s — exceeds 5s SLA"
        assert result["metrics"]["collision_checks_passed"] is True

    @pytest.mark.slow
    def test_large_scale_50x50(self):
        """Full 50×50 grid with 20 robots. Run with: pytest -m slow."""
        rows, cols = 50, 50
        n = 20
        orders   = [{"order_id": f"O{i}", "items": [f"SKU-{i}"],
                     "priority": 1, "deadline_seconds": 600} for i in range(n)]
        pods     = [{"pod_id": f"P{j}", "position": {"row": j * 2, "col": 5},
                     "items": [f"SKU-{j}"]} for j in range(n)]
        stations = [{"station_id": f"S{k}", "position": {"row": k * 2, "col": cols - 1},
                     "capacity": 3} for k in range(n)]
        robots   = [{"robot_id": f"R{r}", "start_position": {"row": r * 2, "col": 0},
                     "speed_cells_per_second": 1.0} for r in range(n)]
        result = run_pipeline(
            _base_request(rows=rows, cols=cols,
                          orders=orders, pods=pods, stations=stations, robots=robots),
            config={"max_time_steps": 200},
        )
        assert result["metrics"]["collision_checks_passed"] is True


# ─────────────────────────────────────────────────────────────────────────────
# TC-INT-04  API schema: empty pods list → graceful empty response
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_INT_04:
    def test_empty_pods_graceful(self):
        orders   = [{"order_id": "O1", "items": ["A"], "priority": 1, "deadline_seconds": 60}]
        stations = [{"station_id": "S1", "position": {"row": 0, "col": 4}, "capacity": 1}]
        robots   = [{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                     "speed_cells_per_second": 1.0}]
        result = run_pipeline(
            _base_request(rows=5, cols=5, orders=orders, pods=[], stations=stations, robots=robots)
        )
        assert result["status"] in ("partial", "infeasible")
        assert result["pipeline_stages"]["stage1_set_cover"]["selected_pod_ids"] == []
        assert result["pipeline_stages"]["stage2_hungarian"]["assignment"] == []

    def test_empty_orders_zero_pods_selected(self):
        pods     = [{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]}]
        stations = [{"station_id": "S1", "position": {"row": 0, "col": 4}, "capacity": 1}]
        robots   = [{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                     "speed_cells_per_second": 1.0}]
        result = run_pipeline(
            _base_request(rows=5, cols=5, orders=[], pods=pods,
                          stations=stations, robots=robots)
        )
        assert result["pipeline_stages"]["stage1_set_cover"]["selected_pod_ids"] == []


# ─────────────────────────────────────────────────────────────────────────────
# TC-INT-05  Determinism — same input → identical response
# ─────────────────────────────────────────────────────────────────────────────

class TestTC_INT_05:
    def test_deterministic_output(self):
        request = _base_request(
            rows=8, cols=8,
            orders=[
                {"order_id": "O1", "items": ["X", "Y"], "priority": 1, "deadline_seconds": 120},
            ],
            pods=[
                {"pod_id": "P1", "position": {"row": 1, "col": 1}, "items": ["X", "Y"]},
            ],
            stations=[{"station_id": "S1", "position": {"row": 7, "col": 7}, "capacity": 2}],
            robots=[{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                     "speed_cells_per_second": 1.0}],
        )
        result_a = run_pipeline(request)
        result_b = run_pipeline(request)

        assert result_a["status"] == result_b["status"]
        assert (result_a["pipeline_stages"]["stage1_set_cover"]["selected_pod_ids"]
                == result_b["pipeline_stages"]["stage1_set_cover"]["selected_pod_ids"])
        assert (result_a["pipeline_stages"]["stage2_hungarian"]["total_travel_cost"]
                == result_b["pipeline_stages"]["stage2_hungarian"]["total_travel_cost"])
        assert (result_a["pipeline_stages"]["stage3_coloring"]["chromatic_number_used"]
                == result_b["pipeline_stages"]["stage3_coloring"]["chromatic_number_used"])
        assert (result_a["metrics"]["makespan_seconds"]
                == result_b["metrics"]["makespan_seconds"])


# ─────────────────────────────────────────────────────────────────────────────
# Pipeline response structure validation
# ─────────────────────────────────────────────────────────────────────────────

class TestResponseStructure:
    def test_response_has_required_top_level_keys(self):
        result = run_pipeline(
            _base_request(
                rows=5, cols=5,
                orders=[{"order_id": "O1", "items": ["A"], "priority": 1, "deadline_seconds": 60}],
                pods=[{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]}],
                stations=[{"station_id": "S1", "position": {"row": 4, "col": 4}, "capacity": 1}],
                robots=[{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                          "speed_cells_per_second": 1.0}],
            )
        )
        assert "status" in result
        assert "pipeline_stages" in result
        assert "robot_trajectories" in result
        assert "metrics" in result

    def test_metrics_contain_all_fields(self):
        result = run_pipeline(
            _base_request(
                rows=5, cols=5,
                orders=[{"order_id": "O1", "items": ["A"], "priority": 1, "deadline_seconds": 60}],
                pods=[{"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["A"]}],
                stations=[{"station_id": "S1", "position": {"row": 4, "col": 4}, "capacity": 1}],
                robots=[{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                          "speed_cells_per_second": 1.0}],
            )
        )
        metrics = result["metrics"]
        for key in [
            "makespan_seconds", "total_travel_distance", "orders_fulfilled",
            "orders_total", "pods_selected", "coloring_time_slots",
            "collision_checks_passed", "solve_time_ms", "stage_times_ms",
        ]:
            assert key in metrics, f"Missing metric: {key}"

    def test_trajectory_waypoints_have_required_fields(self):
        result = run_pipeline(
            _base_request(
                rows=5, cols=5,
                orders=[{"order_id": "O1", "items": ["A"], "priority": 1, "deadline_seconds": 60}],
                pods=[{"pod_id": "P1", "position": {"row": 2, "col": 0}, "items": ["A"]}],
                stations=[{"station_id": "S1", "position": {"row": 2, "col": 4}, "capacity": 1}],
                robots=[{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                          "speed_cells_per_second": 1.0}],
            )
        )
        for traj in result["robot_trajectories"]:
            assert "robot_id" in traj
            assert "trajectory" in traj
            for wp in traj["trajectory"]:
                for field in ["timestep", "row", "col", "action"]:
                    assert field in wp, f"Waypoint missing field: {field}"

    def test_actions_are_valid_enum(self):
        VALID_ACTIONS = {"start", "move", "wait", "pickup_pod", "deliver_pod"}
        result = run_pipeline(
            _base_request(
                rows=5, cols=5,
                orders=[{"order_id": "O1", "items": ["A"], "priority": 1, "deadline_seconds": 60}],
                pods=[{"pod_id": "P1", "position": {"row": 2, "col": 0}, "items": ["A"]}],
                stations=[{"station_id": "S1", "position": {"row": 2, "col": 4}, "capacity": 1}],
                robots=[{"robot_id": "R1", "start_position": {"row": 0, "col": 0},
                          "speed_cells_per_second": 1.0}],
            )
        )
        for traj in result["robot_trajectories"]:
            for wp in traj["trajectory"]:
                assert wp["action"] in VALID_ACTIONS
