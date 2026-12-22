"""
main.py
=======
FastAPI application entry point for the Warehouse Fulfillment Optimizer backend.

Run with:
    cd backend && uvicorn main:app --reload --port 8000
"""
from __future__ import annotations

import sys
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Ensure local packages are importable when invoked from backend/ directory
sys.path.insert(0, os.path.dirname(__file__))

from api.v1.routes import router

# ─────────────────────────────────────────────────────────────────────────────
# App factory
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Warehouse Fulfillment Optimizer",
    description=(
        "Graph-Based Multi-Agent Warehouse Fulfillment Optimizer — "
        "Course 26B16CS320 (Fundamentals of Graph Theory Lab)"
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─────────────────────────────────────────────────────────────────────────────
# CORS — allow the Vite dev server on port 5173 and any localhost origin
# ─────────────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────────────────────────────────────
# Routers
# ─────────────────────────────────────────────────────────────────────────────

app.include_router(router)
