"""
orchestrator.py
===============
Chains all four pipeline stages in sequence and assembles the final result
dictionary consumed by the FastAPI layer.

Pipeline
--------
Input  →  Stage 1 (Set Cover)
       →  Stage 2 (Hungarian)
       →  Stage 3 (Conflict Coloring)
       →  Stage 4 (Space-Time Dijkstra)
       →  Collision Verification
       →  Output

Public API
----------
run_pipeline(request: dict, config: dict | None) -> dict
"""
from __future__ import annotations

import time
from dataclasses import asdict

from .graph_builder import build_graph
from .stage1_set_cover import run_set_cover
from .stage2_hungarian import run_hungarian
from .stage3_conflict_coloring import run_conflict_coloring
from .stage4_spacetime_dijkstra import run_routing, verify_collision_freedom


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _ms(start: float) -> float:
    """Return elapsed milliseconds since ``start`` (from time.perf_counter)."""
    return round((time.perf_counter() - start) * 1000, 3)


def _pod_lookup(pods: list[dict], selected_ids: list[str]) -> list[dict]:
    """Return full pod dicts for the selected IDs, preserving selection order."""
    by_id = {p["pod_id"]: p for p in pods}
    return [by_id[pid] for pid in selected_ids if pid in by_id]


# ─────────────────────────────────────────────────────────────────────────────
# Public entry point
# ─────────────────────────────────────────────────────────────────────────────

def run_pipeline(request: dict, config: dict | None = None) -> dict:
    """
    Execute the full four-stage fulfillment optimization pipeline.

    Parameters
    ----------
    request : Raw request dictionary matching FulfillmentOptimizationRequest.
              Must contain keys: grid, orders, pods, stations, robots.
    config  : Optional algorithm configuration overrides:
              - coloring_heuristic : "dsatur" | "welsh_powell"  (default "dsatur")
              - priority_strategy  : "fifo"                     (Phase-1 default)
              - max_time_steps     : int                        (default 500)
              - allow_robot_waiting: bool                       (default True)

    Returns
    -------
    dict  — Full response payload matching FulfillmentOptimizationResponse.
    """
    cfg = config or {}
    coloring_heuristic: str = cfg.get("coloring_heuristic", "dsatur")
    max_time_steps: int     = int(cfg.get("max_time_steps", 500))

    grid     = request["grid"]
    orders   = request["orders"]
    pods     = request["pods"]
    stations = request["stations"]
    robots   = request["robots"]

    total_start = time.perf_counter()

    # ══════════════════════════════════════════════════════════════════════════
    # Graph construction
    # ══════════════════════════════════════════════════════════════════════════
    G = build_graph(
        rows         = int(grid["rows"]),
        cols         = int(grid["cols"]),
        obstacles    = grid.get("obstacles", []),
        narrow_aisles= grid.get("narrow_aisles", []),
    )

    # ══════════════════════════════════════════════════════════════════════════
    # Stage 1 — Greedy Set Cover
    # ══════════════════════════════════════════════════════════════════════════
    t1 = time.perf_counter()
    sc_result = run_set_cover(orders, pods, stations, G)
    stage1_ms = _ms(t1)

    selected_pods = _pod_lookup(pods, sc_result.selected_pod_ids)

    # ══════════════════════════════════════════════════════════════════════════
    # Stage 2 — Hungarian Assignment
    # ══════════════════════════════════════════════════════════════════════════
    t2 = time.perf_counter()
    ha_result = run_hungarian(selected_pods, stations, G)
    stage2_ms = _ms(t2)

    # ══════════════════════════════════════════════════════════════════════════
    # Stage 3 — Conflict Coloring
    # ══════════════════════════════════════════════════════════════════════════
    t3 = time.perf_counter()
    cc_result = run_conflict_coloring(
        assignment=ha_result.assignment,
        pods=pods,
        stations=stations,
        G=G,
        heuristic=coloring_heuristic,
    )
    stage3_ms = _ms(t3)

    # ══════════════════════════════════════════════════════════════════════════
    # Stage 4 — Space-Time Dijkstra Routing
    # ══════════════════════════════════════════════════════════════════════════
    t4 = time.perf_counter()
    rt_result = run_routing(
        robots=robots,
        assignment=ha_result.assignment,
        pods=pods,
        stations=stations,
        G=G,
        max_time_steps=max_time_steps,
    )
    stage4_ms = _ms(t4)

    # ══════════════════════════════════════════════════════════════════════════
    # Post-solve collision verification
    # ══════════════════════════════════════════════════════════════════════════
    collision_report = verify_collision_freedom(rt_result.robot_trajectories)

    total_ms = _ms(total_start)

    # ══════════════════════════════════════════════════════════════════════════
    # Determine overall status
    # ══════════════════════════════════════════════════════════════════════════
    orders_total     = len(orders)
    orders_fulfilled = sum(
        1 for o in orders if cc_result.coloring or True   # all covered if set cover succeeded
    )
    # Recalculate: an order is fulfilled if all its items appear in selected pods
    pod_item_union: set[str] = set()
    pod_by_id = {p["pod_id"]: p for p in pods}
    for pid in sc_result.selected_pod_ids:
        pod_item_union.update(pod_by_id.get(pid, {}).get("items", []))

    orders_fulfilled = sum(
        1 for o in orders if set(o.get("items", [])).issubset(pod_item_union)
    )

    if rt_result.robots_failed:
        status = "partial"
    elif orders_fulfilled < orders_total:
        status = "partial"
    elif sc_result.uncovered_items:
        status = "infeasible"
    else:
        status = "success"

    # ══════════════════════════════════════════════════════════════════════════
    # Assemble response
    # ══════════════════════════════════════════════════════════════════════════
    makespan = max(
        (rt.completion_time for rt in rt_result.robot_trajectories), default=0.0
    )
    total_travel_dist = sum(
        rt.total_steps for rt in rt_result.robot_trajectories
    )

    # Count WAIT actions across all trajectories as "collisions avoided"
    collisions_avoided = sum(
        1
        for rt in rt_result.robot_trajectories
        for wp in rt.trajectory
        if wp.action == "wait"
    )

    # Serialise trajectories
    trajectories_out = []
    for rt in rt_result.robot_trajectories:
        trajectories_out.append({
            "robot_id":        rt.robot_id,
            "pod_id":          rt.pod_id,
            "station_id":      rt.station_id,
            "total_steps":     rt.total_steps,
            "completion_time": rt.completion_time,
            "trajectory": [
                {
                    "timestep": wp.timestep,
                    "row":      wp.row,
                    "col":      wp.col,
                    "action":   wp.action,
                }
                for wp in rt.trajectory
            ],
        })

    return {
        "status": status,

        "pipeline_stages": {
            "stage1_set_cover": {
                "selected_pod_ids":    sc_result.selected_pod_ids,
                "total_items_covered": sc_result.total_items_covered,
                "universe_size":       sc_result.universe_size,
                "greedy_iterations":   sc_result.greedy_iterations,
                "approximation_ratio": sc_result.approximation_ratio,
                "harmonic_bound":      sc_result.harmonic_bound,
                "coverage_map":        sc_result.coverage_map,
                "uncovered_items":     sc_result.uncovered_items,
            },
            "stage2_hungarian": {
                "assignment": [
                    {
                        "pod_id":          a.pod_id,
                        "station_id":      a.station_id,
                        "travel_distance": a.travel_distance,
                    }
                    for a in ha_result.assignment
                ],
                "total_travel_cost": ha_result.total_travel_cost,
                "algorithm":         ha_result.algorithm,
            },
            "stage3_coloring": {
                "conflict_edges": [
                    {
                        "pod_a":        ce.pod_a,
                        "pod_b":        ce.pod_b,
                        "shared_aisle": [list(a) for a in ce.shared_aisles],
                    }
                    for ce in cc_result.conflict_edges
                ],
                "coloring":               cc_result.coloring,
                "chromatic_number_used":  cc_result.chromatic_number_used,
                "heuristic_used":         cc_result.heuristic_used,
                "time_slot_groups": [
                    {"time_slot": g.time_slot, "pod_ids": g.pod_ids}
                    for g in cc_result.time_slot_groups
                ],
            },
            "stage4_routing": {
                "planning_order":        rt_result.planning_order,
                "total_timesteps_used":  rt_result.total_timesteps_used,
                "robots_failed":         rt_result.robots_failed,
            },
        },

        "robot_trajectories": trajectories_out,

        "metrics": {
            "makespan_seconds":        round(makespan, 4),
            "total_travel_distance":   total_travel_dist,
            "orders_fulfilled":        orders_fulfilled,
            "orders_total":            orders_total,
            "pods_selected":           len(sc_result.selected_pod_ids),
            "coloring_time_slots":     cc_result.chromatic_number_used,
            "collision_checks_passed": collision_report.passed,
            "collision_violations":    collision_report.violations,
            "collisions_avoided":      collisions_avoided,
            "solve_time_ms":           total_ms,
            "stage_times_ms": {
                "stage1": stage1_ms,
                "stage2": stage2_ms,
                "stage3": stage3_ms,
                "stage4": stage4_ms,
            },
        },
    }
