"""
models/request_models.py
=========================
Pydantic v2 request schema for POST /api/v1/optimize-fulfillment.
Mirrors the JSON Schema in SPECIFICATION.md §4.2.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator


# ─────────────────────────────────────────────────────────────────────────────
# Primitive building blocks
# ─────────────────────────────────────────────────────────────────────────────

class GridCell(BaseModel):
    row: int = Field(..., ge=0)
    col: int = Field(..., ge=0)


class NarrowAisle(BaseModel):
    """
    Uses alias ``from`` for the JSON key because ``from`` is a Python keyword.
    ``model_config`` enables both alias and field-name population.
    """
    model_config = ConfigDict(populate_by_name=True)

    from_: GridCell = Field(..., alias="from")
    to: GridCell


# ─────────────────────────────────────────────────────────────────────────────
# Top-level request sections
# ─────────────────────────────────────────────────────────────────────────────

class GridSchema(BaseModel):
    rows: int = Field(..., ge=2, le=200)
    cols: int = Field(..., ge=2, le=200)
    obstacles:    list[GridCell]  = Field(default_factory=list)
    narrow_aisles: list[NarrowAisle] = Field(default_factory=list)


class OrderSchema(BaseModel):
    order_id: str
    items: list[str] = Field(..., min_length=1)
    priority: int    = Field(default=2, ge=1, le=3)
    deadline_seconds: float = Field(default=300.0, gt=0)


class PodSchema(BaseModel):
    pod_id:   str
    position: GridCell
    items:    list[str] = Field(default_factory=list)


class StationSchema(BaseModel):
    station_id: str
    position:   GridCell
    capacity:   int = Field(default=1, ge=1)


class RobotSchema(BaseModel):
    robot_id:               str
    start_position:         GridCell
    speed_cells_per_second: float = Field(default=1.0, gt=0, le=10.0)


class AlgorithmConfig(BaseModel):
    coloring_heuristic:  str  = Field(default="dsatur", pattern="^(dsatur|welsh_powell)$")
    priority_strategy:   str  = Field(default="fifo",   pattern="^(fifo|sjf|deadline|conflict_guided)$")
    max_time_steps:      int  = Field(default=500, ge=10, le=10_000)
    allow_robot_waiting: bool = True


# ─────────────────────────────────────────────────────────────────────────────
# Root request model
# ─────────────────────────────────────────────────────────────────────────────

class FulfillmentRequest(BaseModel):
    grid:     GridSchema
    orders:   list[OrderSchema]   = Field(default_factory=list)
    pods:     list[PodSchema]     = Field(..., min_length=0)
    stations: list[StationSchema] = Field(..., min_length=1)
    robots:   list[RobotSchema]   = Field(..., min_length=1)
    config:   AlgorithmConfig     = Field(default_factory=AlgorithmConfig)

    @model_validator(mode="after")
    def _validate_grid_positions(self) -> "FulfillmentRequest":
        """Ensure all positions are within grid bounds."""
        rows, cols = self.grid.rows, self.grid.cols
        all_positions = (
            [(p.position, f"pod {p.pod_id}") for p in self.pods]
            + [(s.position, f"station {s.station_id}") for s in self.stations]
            + [(r.start_position, f"robot {r.robot_id}") for r in self.robots]
        )
        for cell, label in all_positions:
            if not (0 <= cell.row < rows and 0 <= cell.col < cols):
                raise ValueError(
                    f"{label} position ({cell.row},{cell.col}) is outside "
                    f"the {rows}×{cols} grid."
                )
        return self

    def to_pipeline_dict(self) -> dict:
        """
        Convert to the plain-dict format expected by core/orchestrator.py.
        Handles the ``from`` alias on NarrowAisle.
        """
        d = self.model_dump(by_alias=True)
        # Pydantic serialises NarrowAisle.from_ back to "from" via by_alias=True
        return d
