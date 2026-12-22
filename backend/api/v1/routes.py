"""
api/v1/routes.py
=================
FastAPI router for /api/v1 — the core fulfillment optimization endpoints.

Endpoints
---------
POST  /api/v1/optimize-fulfillment   Run the 4-stage pipeline
GET   /api/v1/health                 Liveness probe
GET   /api/v1/presets                Return built-in demo configurations
"""
from __future__ import annotations

import sys
import os
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

# Allow running from backend/ root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from models.request_models import FulfillmentRequest
from core.orchestrator import run_pipeline

router = APIRouter(prefix="/api/v1")


# ─────────────────────────────────────────────────────────────────────────────
# Preset demo configurations
# ─────────────────────────────────────────────────────────────────────────────

PRESETS: list[dict] = [
    {
        "id": "small_contention",
        "name": "Small Contention Grid",
        "description": "8×8 grid with a narrow-aisle choke-point. 3 orders, 4 pods, 2 stations, 2 robots. Tests conflict-coloring.",
        "request": {
            "grid": {
                "rows": 8, "cols": 8,
                "obstacles": [{"row": 3, "col": 3}, {"row": 3, "col": 4}],
                "narrow_aisles": [
                    {"from": {"row": 2, "col": 1}, "to": {"row": 2, "col": 2}},
                    {"from": {"row": 2, "col": 2}, "to": {"row": 2, "col": 3}},
                    {"from": {"row": 2, "col": 3}, "to": {"row": 2, "col": 4}},
                    {"from": {"row": 2, "col": 4}, "to": {"row": 2, "col": 5}},
                ],
            },
            "orders": [
                {"order_id": "O1", "items": ["SKU-A", "SKU-B"], "priority": 1, "deadline_seconds": 120},
                {"order_id": "O2", "items": ["SKU-B", "SKU-C"], "priority": 2, "deadline_seconds": 180},
                {"order_id": "O3", "items": ["SKU-C", "SKU-D"], "priority": 2, "deadline_seconds": 200},
            ],
            "pods": [
                {"pod_id": "P1", "position": {"row": 0, "col": 0}, "items": ["SKU-A", "SKU-B"]},
                {"pod_id": "P2", "position": {"row": 0, "col": 7}, "items": ["SKU-B", "SKU-C"]},
                {"pod_id": "P3", "position": {"row": 7, "col": 0}, "items": ["SKU-C", "SKU-D"]},
                {"pod_id": "P4", "position": {"row": 7, "col": 7}, "items": ["SKU-D", "SKU-E"]},
            ],
            "stations": [
                {"station_id": "S1", "position": {"row": 1, "col": 3}, "capacity": 2},
                {"station_id": "S2", "position": {"row": 6, "col": 4}, "capacity": 2},
            ],
            "robots": [
                {"robot_id": "R1", "start_position": {"row": 0, "col": 3}, "speed_cells_per_second": 1.0},
                {"robot_id": "R2", "start_position": {"row": 7, "col": 3}, "speed_cells_per_second": 1.0},
            ],
            "config": {"coloring_heuristic": "dsatur", "priority_strategy": "fifo", "max_time_steps": 200},
        },
    },
    {
        "id": "standard_12x12",
        "name": "Standard 12×12 Warehouse",
        "description": "12×12 grid with a column of obstacles forming two aisles. 5 orders, 8 pods, 3 stations, 4 robots.",
        "request": {
            "grid": {
                "rows": 12, "cols": 12,
                "obstacles": [
                    {"row": r, "col": 5} for r in range(2, 10)
                ],
                "narrow_aisles": [
                    {"from": {"row": 5, "col": 2}, "to": {"row": 5, "col": 3}},
                    {"from": {"row": 5, "col": 3}, "to": {"row": 5, "col": 4}},
                    {"from": {"row": 6, "col": 7}, "to": {"row": 6, "col": 8}},
                    {"from": {"row": 6, "col": 8}, "to": {"row": 6, "col": 9}},
                ],
            },
            "orders": [
                {"order_id": "O1", "items": ["SKU-A", "SKU-B"], "priority": 1, "deadline_seconds": 150},
                {"order_id": "O2", "items": ["SKU-C", "SKU-D"], "priority": 1, "deadline_seconds": 160},
                {"order_id": "O3", "items": ["SKU-E", "SKU-F"], "priority": 2, "deadline_seconds": 200},
                {"order_id": "O4", "items": ["SKU-B", "SKU-G"], "priority": 2, "deadline_seconds": 220},
                {"order_id": "O5", "items": ["SKU-H"],           "priority": 3, "deadline_seconds": 300},
            ],
            "pods": [
                {"pod_id": "P1", "position": {"row": 1,  "col": 1},  "items": ["SKU-A", "SKU-B"]},
                {"pod_id": "P2", "position": {"row": 1,  "col": 3},  "items": ["SKU-C", "SKU-D"]},
                {"pod_id": "P3", "position": {"row": 3,  "col": 1},  "items": ["SKU-E", "SKU-F"]},
                {"pod_id": "P4", "position": {"row": 3,  "col": 3},  "items": ["SKU-G", "SKU-H"]},
                {"pod_id": "P5", "position": {"row": 8,  "col": 7},  "items": ["SKU-A", "SKU-C"]},
                {"pod_id": "P6", "position": {"row": 8,  "col": 9},  "items": ["SKU-B", "SKU-D"]},
                {"pod_id": "P7", "position": {"row": 10, "col": 7},  "items": ["SKU-E", "SKU-G"]},
                {"pod_id": "P8", "position": {"row": 10, "col": 9},  "items": ["SKU-F", "SKU-H"]},
            ],
            "stations": [
                {"station_id": "S1", "position": {"row": 0,  "col": 2},  "capacity": 2},
                {"station_id": "S2", "position": {"row": 0,  "col": 9},  "capacity": 2},
                {"station_id": "S3", "position": {"row": 11, "col": 5},  "capacity": 2},
            ],
            "robots": [
                {"robot_id": "R1", "start_position": {"row": 0,  "col": 0},  "speed_cells_per_second": 1.0},
                {"robot_id": "R2", "start_position": {"row": 0,  "col": 11}, "speed_cells_per_second": 1.0},
                {"robot_id": "R3", "start_position": {"row": 11, "col": 0},  "speed_cells_per_second": 1.0},
                {"robot_id": "R4", "start_position": {"row": 11, "col": 11}, "speed_cells_per_second": 1.0},
            ],
            "config": {"coloring_heuristic": "dsatur", "priority_strategy": "fifo", "max_time_steps": 300},
        },
    },
    {
        "id": "narrow_aisle_collision_test",
        "name": "Narrow Aisle Collision Test",
        "description": (
            "6×7 grid with a single-cell-wide corridor at col 3. "
            "R1 (top-left) and R2 (top-right) must cross head-on through the bottleneck "
            "to reach opposite stations — forcing Space-Time Dijkstra to execute a visible "
            "WAIT / detour maneuver."
        ),
        "request": {
            "grid": {
                "rows": 6, "cols": 7,
                # Wall on both sides of the corridor except the single gap at row 2 col 3
                "obstacles": [
                    {"row": 0, "col": 3},
                    {"row": 1, "col": 3},
                    # gap at row 2 col 3  ← the single-cell corridor
                    {"row": 3, "col": 3},
                    {"row": 4, "col": 3},
                    {"row": 5, "col": 3},
                ],
                "narrow_aisles": [
                    # the corridor segment itself is a narrow aisle
                    {"from": {"row": 2, "col": 2}, "to": {"row": 2, "col": 3}},
                    {"from": {"row": 2, "col": 3}, "to": {"row": 2, "col": 4}},
                ],
            },
            "orders": [
                {"order_id": "O1", "items": ["SKU-A"], "priority": 1, "deadline_seconds": 60},
                {"order_id": "O2", "items": ["SKU-B"], "priority": 1, "deadline_seconds": 60},
            ],
            "pods": [
                # Pod for R1 is on the RIGHT side so R1 must cross the corridor
                {"pod_id": "P1", "position": {"row": 2, "col": 5}, "items": ["SKU-A"]},
                # Pod for R2 is on the LEFT side so R2 must also cross
                {"pod_id": "P2", "position": {"row": 2, "col": 1}, "items": ["SKU-B"]},
            ],
            "stations": [
                # S1 is on the right — R1 delivers here (but starts left, must cross)
                {"station_id": "S1", "position": {"row": 0, "col": 6}, "capacity": 2},
                # S2 is on the left — R2 delivers here (but starts right, must cross)
                {"station_id": "S2", "position": {"row": 0, "col": 0}, "capacity": 2},
            ],
            "robots": [
                # R1 starts top-left, needs to reach P1 (right) → S1 (right)
                {"robot_id": "R1", "start_position": {"row": 0, "col": 0}, "speed_cells_per_second": 1.0},
                # R2 starts top-right, needs to reach P2 (left) → S2 (left)
                {"robot_id": "R2", "start_position": {"row": 0, "col": 6}, "speed_cells_per_second": 1.0},
            ],
            "config": {
                "coloring_heuristic": "dsatur",
                "priority_strategy": "fifo",
                "max_time_steps": 100,
            },
        },
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/health")
def health() -> dict:
    """Liveness probe."""
    return {"status": "ok", "service": "warehouse-fulfillment-optimizer", "timestamp": time.time()}


@router.get("/presets")
def get_presets() -> dict:
    """Return all built-in demo configurations."""
    return {"presets": PRESETS}


@router.post("/optimize-fulfillment")
def optimize_fulfillment(body: FulfillmentRequest) -> JSONResponse:
    """
    Run the four-stage fulfillment optimization pipeline.

    Returns a full FulfillmentOptimizationResponse as defined in
    SPECIFICATION.md §4.3.

    HTTP status codes:
      200  — pipeline completed (status may be 'success', 'partial', 'infeasible')
      422  — invalid request payload (Pydantic validation error)
      500  — unexpected server-side error
    """
    try:
        pipeline_input = body.to_pipeline_dict()
        cfg = pipeline_input.pop("config", {})
        pipeline_input["config"] = cfg          # re-attach under expected key
        result = run_pipeline(pipeline_input, cfg)
        return JSONResponse(content=result, status_code=200)

    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"error": "validation_error", "message": str(exc)})
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": "pipeline_error", "message": str(exc)},
        )
