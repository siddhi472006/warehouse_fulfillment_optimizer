"""
stage4_spacetime_dijkstra.py
=============================
Stage 4 of the fulfillment pipeline: **Collision-Free Robot Routing** via
Space-Time Prioritized Dijkstra with 3D reservation tables.

Space-Time Graph
----------------
Expand the warehouse graph G = (V, E) to G_ST = (V_ST, E_ST):
  V_ST  = { (row, col, t)  |  (row, col) ∈ V,  t ∈ [0, T_max] }
  E_ST  = move-edges  ((u, t) → (v, t+1))  for every (u,v) ∈ E
        ∪ wait-edges  ((v, t) → (v, t+1))  for every v ∈ V

Reservation Tables
------------------
VRT[(row, col, t)] = robot_id   — vertex occupied by robot at time t
ERT[(r1, c1, r2, c2, t)] = robot_id  — edge traversal direction at time t

Collision invariants (verified post-solve by verify_collision_freedom):
  1. Vertex: ∀ r_i ≠ r_j, t:  v_i(t) ≠ v_j(t)
  2. Edge-swap: ∀ r_i ≠ r_j, t:  ¬(v_i(t)=v_j(t+1) ∧ v_j(t)=v_i(t+1))

Priority Strategy
-----------------
Phase-1 default: **FIFO / task-index** — robot i plans before robot i+1.

Each robot journey has two legs:
  Leg 1 : robot.start  →  pod.position   (ends with action="pickup_pod")
  Leg 2 : pod.position →  station.position (ends with action="deliver_pod")

Public API
----------
run_routing(robots, assignment, pods, stations, G, max_time_steps) -> RoutingResult
verify_collision_freedom(trajectories) -> CollisionReport
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Optional

import networkx as nx

from .graph_builder import Position
from .stage2_hungarian import AssignmentEntry


# ─────────────────────────────────────────────────────────────────────────────
# Type aliases
# ─────────────────────────────────────────────────────────────────────────────
# VRT key: (row, col, timestep)
VRTKey = tuple[int, int, int]
# ERT key: (from_row, from_col, to_row, to_col, timestep)
ERTKey = tuple[int, int, int, int, int]


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclasses
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Waypoint:
    """A single step in a robot's trajectory."""

    timestep: int
    row: int
    col: int
    action: str  # "start" | "move" | "wait" | "pickup_pod" | "deliver_pod"


@dataclass
class RobotTrajectory:
    """Full trajectory for one robot through its pod-retrieval task."""

    robot_id: str
    pod_id: str
    station_id: str
    trajectory: list[Waypoint]
    total_steps: int            # last timestep value
    completion_time: float      # total_steps / speed_cells_per_second


@dataclass
class RoutingResult:
    """Output of the space-time Dijkstra routing stage."""

    robot_trajectories: list[RobotTrajectory]
    planning_order: list[str]        # robot IDs in the order they were planned
    total_timesteps_used: int        # max timestep across all trajectories
    robots_failed: list[str]         # robot IDs for which no path was found
    # Reservation tables (exposed for testing and verification)
    vrt: dict[VRTKey, str]
    ert: dict[ERTKey, str]


@dataclass
class CollisionReport:
    """Result of the post-solve collision invariance check."""

    passed: bool
    vertex_checks: int
    edge_checks: int
    violations: list[str]   # human-readable descriptions of any collisions


# ─────────────────────────────────────────────────────────────────────────────
# Space-Time Dijkstra (single-robot, single-leg)
# ─────────────────────────────────────────────────────────────────────────────

def _dijkstra_space_time(
    G: nx.Graph,
    start: Position,
    goal: Position,
    t_start: int,
    vrt: dict[VRTKey, str],
    ert: dict[ERTKey, str],
    max_t: int,
    robot_id: str,
) -> Optional[list[Waypoint]]:
    """
    Single-leg space-time Dijkstra from (start, t_start) to (goal, any_t).

    The robot may:
      • Move to an adjacent cell  (cost = edge weight, time += 1)
      • Wait in place             (cost = 0,           time += 1)

    A cell (v, t) is *accessible* iff:
      • VRT[v, t] is empty  OR  already owned by this robot (safe re-entry)
      • No edge-swap: ERT[goal→current, t] must be empty

    Parameters
    ----------
    G        : Warehouse graph (undirected).
    start    : Starting (row, col).
    goal     : Target  (row, col).
    t_start  : Timestep at which planning begins.
    vrt, ert : Shared reservation tables (read-only during this call).
    max_t    : Hard horizon — planning aborts beyond this timestep.
    robot_id : Identity of the robot being planned (for self-reservation skip).

    Returns
    -------
    List of Waypoint objects, or None if no feasible path found.
    """

    # heap entries: (cost, row, col, timestep)
    INF = float("inf")
    start_node: tuple[int, int, int] = (start[0], start[1], t_start)

    dist: dict[tuple[int, int, int], float] = {start_node: 0.0}
    came_from: dict[tuple[int, int, int], Optional[tuple[int, int, int]]] = {
        start_node: None
    }

    heap: list[tuple[float, int, int, int]] = [(0.0, start[0], start[1], t_start)]

    while heap:
        cost, r, c, t = heapq.heappop(heap)

        # Stale entry guard
        if cost > dist.get((r, c, t), INF):
            continue

        # Goal reached — reconstruct path
        if (r, c) == goal:
            return _reconstruct(came_from, (r, c, t))

        if t >= max_t:
            continue

        next_t = t + 1

        # ── Option 1: Wait in place ───────────────────────────────────────
        vrt_key: VRTKey = (r, c, next_t)
        occupant = vrt.get(vrt_key)
        if occupant is None or occupant == robot_id:
            new_cost = cost          # waiting is "free" in distance units
            node_next: tuple[int, int, int] = (r, c, next_t)
            if new_cost < dist.get(node_next, INF):
                dist[node_next] = new_cost
                came_from[node_next] = (r, c, t)
                heapq.heappush(heap, (new_cost, r, c, next_t))

        # ── Option 2: Move to a neighbour ────────────────────────────────
        for nb in G.neighbors((r, c)):
            nr, nc = nb

            # Vertex reservation check
            vrt_nb: VRTKey = (nr, nc, next_t)
            occupant_nb = vrt.get(vrt_nb)
            if occupant_nb is not None and occupant_nb != robot_id:
                continue   # cell occupied by another robot

            # Edge-swap check: block if another robot will traverse the reverse edge at t
            swap_key: ERTKey = (nr, nc, r, c, t)
            if ert.get(swap_key) is not None and ert[swap_key] != robot_id:
                continue

            # Forward edge already claimed (another robot uses same edge same direction same t)
            fwd_key: ERTKey = (r, c, nr, nc, t)
            if ert.get(fwd_key) is not None and ert[fwd_key] != robot_id:
                continue

            edge_w = G[r, c][nr, nc].get("weight", 1)
            new_cost = cost + edge_w
            node_nb: tuple[int, int, int] = (nr, nc, next_t)
            if new_cost < dist.get(node_nb, INF):
                dist[node_nb] = new_cost
                came_from[node_nb] = (r, c, t)
                heapq.heappush(heap, (new_cost, nr, nc, next_t))

    return None   # exhausted search, no path found


def _reconstruct(
    came_from: dict[tuple[int, int, int], Optional[tuple[int, int, int]]],
    end: tuple[int, int, int],
) -> list[Waypoint]:
    """Reconstruct the waypoint sequence from the came_from table."""
    path: list[Waypoint] = []
    node: Optional[tuple[int, int, int]] = end

    while node is not None:
        r, c, t = node
        prev = came_from[node]

        if prev is None:
            action = "start"
        elif (r, c) == (prev[0], prev[1]):
            action = "wait"
        else:
            action = "move"

        path.append(Waypoint(timestep=t, row=r, col=c, action=action))
        node = prev

    path.reverse()
    return path


# ─────────────────────────────────────────────────────────────────────────────
# Reservation table management
# ─────────────────────────────────────────────────────────────────────────────

def _reserve(
    path: list[Waypoint],
    robot_id: str,
    vrt: dict[VRTKey, str],
    ert: dict[ERTKey, str],
) -> None:
    """
    Commit a planned path to the shared reservation tables.

    For every waypoint: reserve the (row, col, t) vertex.
    For every actual move: reserve the directed edge (u→v, t).
    """
    for i, wp in enumerate(path):
        vrt[(wp.row, wp.col, wp.timestep)] = robot_id

        if i > 0:
            prev = path[i - 1]
            if (prev.row, prev.col) != (wp.row, wp.col):   # actual move, not wait
                ert[(prev.row, prev.col, wp.row, wp.col, prev.timestep)] = robot_id


# ─────────────────────────────────────────────────────────────────────────────
# Public entry point
# ─────────────────────────────────────────────────────────────────────────────

def run_routing(
    robots: list[dict],
    assignment: list[AssignmentEntry],
    pods: list[dict],
    stations: list[dict],
    G: nx.Graph,
    max_time_steps: int = 500,
) -> RoutingResult:
    """
    Plan collision-free routes for all robots using prioritized space-time Dijkstra.

    Priority strategy (Phase 1): **FIFO / task-index** — robot[0] is planned
    first, then robot[1], etc.  Each robot[i] handles assignment[i].

    Each robot's journey has two legs:
      Leg 1: robot.start → pod.position   (action = "pickup_pod" at end)
      Leg 2: pod.position → station.pos   (action = "deliver_pod" at end)

    Parameters
    ----------
    robots          : List of robot dicts with ``robot_id``, ``start_position``,
                      ``speed_cells_per_second``.
    assignment      : Stage-2 HungarianResult.assignment list.
    pods            : Full pod list.
    stations        : Full station list.
    G               : Warehouse graph.
    max_time_steps  : Hard time horizon for space-time planning.

    Returns
    -------
    RoutingResult
    """
    vrt: dict[VRTKey, str] = {}
    ert: dict[ERTKey, str] = {}

    pod_by_id:     dict[str, dict] = {p["pod_id"]: p for p in pods}
    station_by_id: dict[str, dict] = {s["station_id"]: s for s in stations}

    # Pair robots to assignments in FIFO / task-index order
    pairs = list(zip(robots, assignment))   # zip truncates to shorter list

    planning_order: list[str] = []
    trajectories: list[RobotTrajectory] = []
    robots_failed: list[str] = []

    for robot, asgn in pairs:
        rid = robot["robot_id"]
        planning_order.append(rid)

        pod     = pod_by_id.get(asgn.pod_id)
        station = station_by_id.get(asgn.station_id)

        if pod is None or station is None:
            robots_failed.append(rid)
            continue

        start_pos:  Position = (
            int(robot["start_position"]["row"]),
            int(robot["start_position"]["col"]),
        )
        pod_pos:    Position = asgn.pod_position or (
            int(pod["position"]["row"]), int(pod["position"]["col"])
        )
        station_pos: Position = asgn.station_position or (
            int(station["position"]["row"]), int(station["position"]["col"])
        )
        speed = float(robot.get("speed_cells_per_second", 1.0))

        # ── Leg 1: start → pod ────────────────────────────────────────────
        leg1 = _dijkstra_space_time(
            G, start_pos, pod_pos, 0, vrt, ert, max_time_steps, rid
        )

        if leg1 is None:
            robots_failed.append(rid)
            continue

        # Mark last waypoint as pickup action
        leg1[-1] = Waypoint(
            timestep=leg1[-1].timestep,
            row=leg1[-1].row,
            col=leg1[-1].col,
            action="pickup_pod",
        )
        _reserve(leg1, rid, vrt, ert)

        # Leg 2 starts from the same timestep as the end of Leg 1
        # (pickup is instantaneous in discrete time — the robot picks the pod
        #  and continues from the same cell at t_end).
        t_leg2_start = leg1[-1].timestep

        # ── Leg 2: pod → station ──────────────────────────────────────────
        leg2 = _dijkstra_space_time(
            G, pod_pos, station_pos, t_leg2_start, vrt, ert, max_time_steps, rid
        )

        if leg2 is None:
            robots_failed.append(rid)
            continue

        # leg2[0] is (pod_pos, t_leg2_start) — same cell/time as leg1[-1].
        # Drop the duplicate to avoid waypoint repetition.
        leg2_trimmed = leg2[1:]
        if leg2_trimmed:
            leg2_trimmed[-1] = Waypoint(
                timestep=leg2_trimmed[-1].timestep,
                row=leg2_trimmed[-1].row,
                col=leg2_trimmed[-1].col,
                action="deliver_pod",
            )
        else:
            # pod_pos == station_pos (edge case — pod is already at station)
            leg1[-1] = Waypoint(
                timestep=leg1[-1].timestep,
                row=leg1[-1].row,
                col=leg1[-1].col,
                action="deliver_pod",
            )

        _reserve(leg2_trimmed, rid, vrt, ert)

        full_path = leg1 + leg2_trimmed
        total_steps = full_path[-1].timestep
        completion_time = round(total_steps / max(speed, 1e-9), 4)

        trajectories.append(
            RobotTrajectory(
                robot_id=rid,
                pod_id=asgn.pod_id,
                station_id=asgn.station_id,
                trajectory=full_path,
                total_steps=total_steps,
                completion_time=completion_time,
            )
        )

    max_t_used = max((rt.total_steps for rt in trajectories), default=0)

    return RoutingResult(
        robot_trajectories=trajectories,
        planning_order=planning_order,
        total_timesteps_used=max_t_used,
        robots_failed=robots_failed,
        vrt=vrt,
        ert=ert,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Post-solve collision invariance checker
# ─────────────────────────────────────────────────────────────────────────────

def verify_collision_freedom(
    trajectories: list[RobotTrajectory],
) -> CollisionReport:
    """
    Independent post-solve verifier that checks all collision invariants.

    Invariant 1 (vertex): No two robots occupy the same cell at the same timestep.
    Invariant 2 (edge-swap): No two robots traverse the same edge in opposite
                             directions at the same timestep.

    Parameters
    ----------
    trajectories : List of RobotTrajectory objects from run_routing.

    Returns
    -------
    CollisionReport  — `passed=True` iff no violations are found.
    """
    # (row, col, t) → robot_id
    occupied: dict[VRTKey, str] = {}
    # (r1, c1, r2, c2, t) → robot_id
    edge_used: dict[ERTKey, str] = {}

    violations: list[str] = []

    for traj in trajectories:
        rid = traj.robot_id
        path = traj.trajectory

        for i, wp in enumerate(path):
            # ── Vertex collision check ──────────────────────────────────────
            vkey: VRTKey = (wp.row, wp.col, wp.timestep)
            if vkey in occupied:
                msg = (
                    f"VERTEX COLLISION: robots '{rid}' and '{occupied[vkey]}' "
                    f"both at ({wp.row},{wp.col}) at t={wp.timestep}"
                )
                violations.append(msg)
            else:
                occupied[vkey] = rid

            # ── Edge-swap collision check ───────────────────────────────────
            if i > 0:
                prev = path[i - 1]
                if (prev.row, prev.col) != (wp.row, wp.col):   # actual move
                    fwd: ERTKey = (prev.row, prev.col, wp.row, wp.col, prev.timestep)
                    rev: ERTKey = (wp.row, wp.col, prev.row, prev.col, prev.timestep)

                    if rev in edge_used:
                        msg = (
                            f"EDGE-SWAP COLLISION: '{rid}' moves "
                            f"({prev.row},{prev.col})→({wp.row},{wp.col}) "
                            f"while '{edge_used[rev]}' moves the reverse at t={prev.timestep}"
                        )
                        violations.append(msg)
                    else:
                        edge_used[fwd] = rid

    return CollisionReport(
        passed=len(violations) == 0,
        vertex_checks=len(occupied),
        edge_checks=len(edge_used),
        violations=violations,
    )
