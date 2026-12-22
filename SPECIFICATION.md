# Graph-Based Multi-Agent Warehouse Fulfillment Optimizer

> **Course:** 26B16CS320 — Fundamentals of Graph Theory Lab  
> **Document:** System Architectural Specification v1.0  
> **Date:** 2026-11-05  
> **Status:** Pre-Implementation (Awaiting Approval)

---

## Table of Contents

1. [Executive Summary & Problem Formulation](#1-executive-summary--problem-formulation)
2. [Four-Stage Mathematical Pipeline](#2-four-stage-mathematical-pipeline)
   - [Stage 1: Pod Selection via Greedy Set Cover](#stage-1-pod-selection-via-greedy-set-cover)
   - [Stage 2: Pod-to-Station Pairing via Hungarian Algorithm](#stage-2-pod-to-station-pairing-via-hungarian-algorithm)
   - [Stage 3: Aisle Conflict Resolution via Vertex Coloring](#stage-3-aisle-conflict-resolution-via-vertex-coloring)
   - [Stage 4: Collision-Free Routing via Space-Time Dijkstra](#stage-4-collision-free-routing-via-space-time-dijkstra)
3. [System Architecture & Tech Stack](#3-system-architecture--tech-stack)
4. [JSON API Schemas](#4-json-api-schemas)
5. [Test & Verification Plan](#5-test--verification-plan)

---

## 1. Executive Summary & Problem Formulation

### 1.1 Context

Modern Automated Robotic Fulfillment Centers (AR-FC) operate under a continuous tension between throughput maximization and resource contention. A warehouse floor is populated by:

- **Inventory Pods** — mobile shelving units that can be physically transported by robots
- **Pick Stations** — fixed workstations where human pickers or automated arms fulfill order items
- **Mobile Robots (AMRs)** — autonomous agents that carry pods from storage to stations and back
- **Aisles / Corridors** — shared navigational lanes through the warehouse grid

### 1.2 Core Bottleneck: Multi-Agent Contention

As order density increases, AR-FC systems exhibit four cascading failure modes:

| Failure Mode | Graph-Theoretic Root Cause |
|---|---|
| **Pod Redundancy** | Multiple robots retrieve overlapping item subsets; uncovered orders stall |
| **Station Imbalance** | Suboptimal pod-to-station assignment inflates total travel cost |
| **Aisle Deadlock** | Robots traversing shared narrow aisles block each other indefinitely |
| **Trajectory Collision** | Robots occupying the same cell at the same timestep cause physical conflict |

### 1.3 Formal Problem Definition

Let the warehouse be modeled as a directed graph $G = (V, E, w)$ where:

- $V = V_{\text{storage}} \cup V_{\text{station}} \cup V_{\text{aisle}}$ is the vertex set representing grid cells
- $E \subseteq V \times V$ is the edge set of navigable transitions
- $w: E \to \mathbb{R}^+$ is the traversal cost (time or distance) function

An **order set** $\mathcal{O} = \{o_1, o_2, \ldots, o_m\}$ defines $m$ customer orders, where each order $o_i \subseteq \mathcal{I}$ is a subset of required items from the item universe $\mathcal{I}$.

A **pod** $p_j$ is associated with an inventory set $\text{Items}(p_j) \subseteq \mathcal{I}$ and a storage vertex $v_j \in V_{\text{storage}}$.

A **robot fleet** $\mathcal{R} = \{r_1, r_2, \ldots, r_k\}$ operates on $G$; each robot $r_i$ has a start position $s_i \in V$.

**Objective:** Assign pods and routing paths to robots such that:
1. All orders $\mathcal{O}$ are collectively satisfiable by the selected pod set
2. Total weighted travel cost is minimized
3. No two robots occupy the same vertex at the same discrete timestep $t$
4. Aisle usage conflicts are resolved to maximize parallel throughput

This is a coupled **NP-hard** problem; we decompose it into four tractable stages.

---

## 2. Four-Stage Mathematical Pipeline

```
Orders + Grid
     │
     ▼
┌──────────────────────────┐
│  Stage 1: Greedy Set     │  → Minimal Pod Set P*
│  Cover (Pod Selection)   │
└──────────────────────────┘
     │
     ▼
┌──────────────────────────┐
│  Stage 2: Hungarian      │  → Optimal Assignment π*: P* → Stations
│  Algorithm (Pairing)     │
└──────────────────────────┘
     │
     ▼
┌──────────────────────────┐
│  Stage 3: Vertex         │  → Conflict-Free Aisle Schedule (Coloring)
│  Coloring (Conflicts)    │
└──────────────────────────┘
     │
     ▼
┌──────────────────────────┐
│  Stage 4: Space-Time     │  → Collision-Free Robot Trajectories
│  Dijkstra (Routing)      │
└──────────────────────────┘
     │
     ▼
Fulfillment Plan + Visualized Trajectories
```

---

### Stage 1: Pod Selection via Greedy Set Cover

#### 1.1 Formulation

Define the **universe** to be covered as:

$$U = \bigcup_{i=1}^{m} o_i \quad \text{(all distinct required items across all orders)}$$

Each pod $p_j$ defines a **set** $S_j = \text{Items}(p_j) \cap U$ — the subset of required items it can supply.

The **Weighted Set Cover** instance is:

$$\text{Minimize} \quad \sum_{j \in \mathcal{P}^*} c(p_j) \quad \text{subject to} \quad \bigcup_{j \in \mathcal{P}^*} S_j \supseteq U$$

where $c(p_j) = w(v_j, v_{\text{nearest\_station}})$ is the retrieval cost of pod $p_j$ and $\mathcal{P}^* \subseteq \{1, \ldots, n\}$ is the selected pod index set.

#### 1.2 Greedy Algorithm

```
GREEDY-SET-COVER(U, {S_1, ..., S_n}, {c_1, ..., c_n}):
  P* ← ∅
  Uncovered ← U
  while Uncovered ≠ ∅:
    j* ← argmax_j  |S_j ∩ Uncovered| / c(p_j)   # max coverage per unit cost
    P* ← P* ∪ {p_{j*}}
    Uncovered ← Uncovered \ S_{j*}
  return P*
```

#### 1.3 Approximation Guarantee

Let $\text{OPT}$ denote the optimal set cover cost. The greedy algorithm achieves:

$$\text{GREEDY} \leq \text{OPT} \cdot H(|U|)$$

where $H(k) = \sum_{i=1}^{k} \frac{1}{i} = \ln k + O(1)$ is the $k$-th harmonic number.

For a universe of $|U| = d$ distinct items:

$$\text{GREEDY} \leq \text{OPT} \cdot (\ln d + 1)$$

This is known to be **tight** unless $\text{P} = \text{NP}$ (Dinur & Steurer, 2014). The greedy ratio is acceptable for practical warehouse sizes ($d \leq 10{,}000$), yielding at most $\approx 10\times$ overhead — far within operational tolerance.

#### 1.4 Graph Connection

Build a **bipartite availability graph** $G_{\text{avail}} = (P \cup I, E_{\text{avail}})$ where edge $(p_j, i_k)$ exists iff $i_k \in \text{Items}(p_j)$. The greedy pivot selection operates on the neighborhood sizes $\deg(p_j)$ in this graph, constrained to uncovered items.

---

### Stage 2: Pod-to-Station Pairing via Hungarian Algorithm

#### 2.1 Formulation

After Stage 1, we have:
- Selected pod set $\mathcal{P}^* = \{p_1, \ldots, p_q\}$ (with $|\mathcal{P}^*| = q$)
- Pick station set $\mathcal{S} = \{s_1, \ldots, s_p\}$ (with $|\mathcal{S}| = p$, $p \geq q$)

Construct the **complete bipartite cost graph** $G_{\text{assign}} = (\mathcal{P}^* \cup \mathcal{S},\; E_{\text{assign}},\; d)$ where:

$$d(p_j, s_k) = \text{ShortestPath}_G(v_{p_j},\; v_{s_k})$$

computed by Dijkstra's algorithm on the warehouse graph $G$.

The **Linear Assignment Problem (LAP)** is:

$$\pi^* = \arg\min_{\pi \in \text{Perm}(q,p)} \sum_{j=1}^{q} d(p_j, s_{\pi(j)})$$

where $\text{Perm}(q, p)$ is the set of all injections from pods to stations.

Equivalently, in matrix form with cost matrix $D \in \mathbb{R}^{q \times p}$:

$$\pi^* = \arg\min_X \sum_{j,k} D_{jk} \cdot X_{jk}$$
$$\text{subject to: } X \in \{0,1\}^{q \times p},\quad \sum_k X_{jk} = 1 \;\forall j,\quad \sum_j X_{jk} \leq 1 \;\forall k$$

#### 2.2 Kuhn-Munkres (Hungarian) Algorithm

The Hungarian Algorithm solves the LAP in $O(n^3)$ time for an $n \times n$ matrix.

**Key steps:**
1. **Row reduction:** Subtract row minimum from each row
2. **Column reduction:** Subtract column minimum from each column
3. **Cover zeros:** Find minimum number of lines to cover all zeros
4. **Augmentation:** If uncovered zeros < $n$, subtract minimum uncovered value and repeat
5. **Assignment:** Extract optimal zero assignment from the reduced matrix

**Complexity:** $O(q^2 \cdot p)$ for the rectangular $(q \times p)$ case; padding to square gives $O(\max(q,p)^3)$.

**Optimality:** The Hungarian Algorithm yields the **globally optimal** assignment — unlike greedy matching. This is critical because a greedy approach can miss globally cheaper configurations due to local commitment.

#### 2.3 Graph Connection

$G_{\text{assign}}$ is a **weighted bipartite graph**. The optimal assignment $\pi^*$ corresponds to a **minimum weight perfect matching** on the left partition (pods). This connects Stage 2 directly to classical bipartite graph theory.

---

### Stage 3: Aisle Conflict Resolution via Conflict Graph Vertex Coloring

#### 3.1 Motivation

A warehouse aisle segment $a \in A$ is **narrow** if it accommodates only one robot at a time (single-lane corridor). Two pods $p_j, p_k \in \mathcal{P}^*$ **conflict** if their individually optimal routes share one or more aisle segments simultaneously.

#### 3.2 Conflict Graph Construction

Define the **conflict graph** $G_C = (\mathcal{P}^*, E_C)$ where:

$$(p_j, p_k) \in E_C \iff \text{Route}(p_j) \cap \text{Route}(p_k) \cap A_{\text{narrow}} \neq \emptyset$$

That is, two pods are adjacent in $G_C$ iff their paths share at least one narrow aisle segment.

#### 3.3 Vertex Coloring as Time-Slot Assignment

A **proper vertex coloring** $\chi: \mathcal{P}^* \to \{1, 2, \ldots, k\}$ assigns a "time slot" (color) to each pod such that conflicting pods receive different colors. The chromatic number $\chi(G_C)$ gives the minimum number of distinct time slots required.

**Semantic interpretation:** All pods assigned color $c$ may traverse aisles simultaneously without conflict; they form an **independent set** in $G_C$.

#### 3.4 Welsh-Powell Heuristic

```
WELSH-POWELL(G_C = (V, E)):
  Sort V in descending order of degree: v_1, v_2, ..., v_q  (deg(v_1) ≥ deg(v_2) ≥ ... ≥ deg(v_q))
  color[] ← {-1, -1, ..., -1}       # all uncolored
  c ← 0                              # current color
  while ∃ uncolored vertex:
    c ← c + 1
    for i = 1 to q:
      if color[v_i] == -1 and v_i has no neighbor colored c:
        color[v_i] ← c
  return color[]
```

**Bound:** Welsh-Powell uses at most $\Delta(G_C) + 1$ colors, where $\Delta$ is the maximum vertex degree.

#### 3.5 DSATUR Heuristic (Higher Quality)

DSATUR (Degree of SATURation) dynamically reorders by **saturation degree** — the number of distinct colors already used in a vertex's neighborhood:

```
DSATUR(G_C):
  color[] ← {-1, ..., -1}
  while ∃ uncolored vertex:
    v* ← vertex with max saturation degree (break ties by degree, then index)
    color[v*] ← smallest color not used by any neighbor of v*
  return color[]
```

**DSATUR** provably matches or improves upon Welsh-Powell in practice, and is optimal for bipartite and chordal graphs.

#### 3.6 Chromatic Number Bounds

For the conflict graph $G_C$:

$$\omega(G_C) \leq \chi(G_C) \leq \Delta(G_C) + 1$$

where $\omega(G_C)$ is the clique number. In sparse aisle graphs (aisles shared by at most 2–3 routes), $\omega(G_C)$ is small, ensuring tight bounds and few required time slots.

---

### Stage 4: Collision-Free Routing via Space-Time Prioritized Dijkstra

#### 4.1 Space-Time Graph Expansion

Extend the warehouse graph $G = (V, E, w)$ to the **space-time graph**:

$$G_{ST} = (V_{ST},\; E_{ST})$$

$$V_{ST} = \{(v, t) \mid v \in V,\; t \in \{0, 1, \ldots, T_{\max}\}\}$$

$$E_{ST} = \bigl\{((u, t), (v, t+1)) \mid (u,v) \in E\bigr\} \cup \bigl\{((v, t), (v, t+1)) \mid v \in V\bigr\} \quad \text{(wait-in-place edges)}$$

A **path** in $G_{ST}$ for robot $r_i$ is a sequence of space-time vertices $\pi_i = \langle (s_i, 0), (v_1, 1), \ldots, (v_{\text{goal}}, T_i) \rangle$.

#### 4.2 Reservation Tables

Two shared data structures enforce collision freedom:

**Vertex Reservation Table (VRT):**

$$\text{VRT}[v][t] = \begin{cases} r_i & \text{if robot } r_i \text{ occupies vertex } v \text{ at time } t \\ \emptyset & \text{otherwise} \end{cases}$$

**Edge Reservation Table (ERT)** — prevents **edge-swap collisions** (two robots passing through each other on opposite directions of the same edge):

$$\text{ERT}[(u,v)][t] = \begin{cases} r_i & \text{if robot } r_i \text{ traverses edge } (u \to v) \text{ at time step } t \to t+1 \\ \emptyset & \text{otherwise} \end{cases}$$

#### 4.3 Prioritized Planning Algorithm

```
SPACE-TIME-DIJKSTRA(G, robots sorted by priority, VRT, ERT):
  for each robot r_i in priority order:
    path_i ← DIJKSTRA-ST(G_ST, start=(s_i, 0), goal=g_i, VRT, ERT)
    RESERVE(path_i, VRT, ERT)   # mark all vertices and edges used by path_i

DIJKSTRA-ST(G_ST, start, goal, VRT, ERT):
  dist[(start)] ← 0
  PQ ← min-priority-queue with (0, start)
  while PQ not empty:
    (d, (v, t)) ← PQ.extract_min()
    if v == goal: return reconstruct_path()
    for each neighbor (u, t+1) reachable from (v, t):
      if VRT[u][t+1] == ∅ and ERT[(v,u)][t] == ∅ and ERT[(u,v)][t] == ∅:
        new_dist ← d + w(v, u)
        if new_dist < dist[(u, t+1)]:
          dist[(u, t+1)] ← new_dist
          PQ.decrease_key((new_dist, (u, t+1)))
  return NO_PATH_FOUND
```

#### 4.4 Priority Ordering Strategies

| Strategy | Rule | Use Case |
|---|---|---|
| **FIFO** | Earlier order timestamp → higher priority | General fairness |
| **Shortest-Job-First** | Shorter path → higher priority | Minimize completion variance |
| **Deadline-Driven** | Earlier order deadline → higher priority | SLA compliance |
| **Conflict-Graph-Guided** | Higher $\chi$-class (later color) → higher planning priority | Integrates Stage 3 output |

#### 4.5 Collision Invariant

**Theorem (Safety):** At any timestep $t$, if all robots follow paths computed by SPACE-TIME-DIJKSTRA, then:

$$\forall r_i \neq r_j,\; \forall t:\quad v_{r_i}(t) \neq v_{r_j}(t) \quad \text{(no vertex collision)}$$

$$\forall r_i \neq r_j,\; \forall t:\quad \neg\bigl(v_{r_i}(t) = v_{r_j}(t{+}1) \wedge v_{r_j}(t) = v_{r_i}(t{+}1)\bigr) \quad \text{(no edge-swap collision)}$$

*Proof sketch:* By construction, a robot only plans through (v, t) if VRT[v][t] = ∅ before path commitment. After commitment, VRT[v][t] is set. Since planning is sequential (prioritized), no two robots can claim the same (v, t) entry. The ERT check eliminates simultaneous anti-parallel edge traversals. $\square$

#### 4.6 Complexity

| Component | Complexity |
|---|---|
| Space-time graph size | $O(\|V\| \cdot T_{\max})$ vertices, $O(\|E\| \cdot T_{\max})$ edges |
| Dijkstra per robot | $O((\|V\| \cdot T_{\max}) \log(\|V\| \cdot T_{\max}))$ |
| Total for $k$ robots | $O(k \cdot \|V\| \cdot T_{\max} \cdot \log(\|V\| \cdot T_{\max}))$ |

---

## 3. System Architecture & Tech Stack

### 3.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        CLIENT LAYER                             │
│  React 18 + Vite + TypeScript                                   │
│  ┌────────────────────┐  ┌────────────────────────────────────┐ │
│  │  Control Panel UI  │  │  HTML5 Canvas Visualizer (60 FPS)  │ │
│  │  (Order/Grid Input)│  │  (Robot paths + pod animations)    │ │
│  └────────────────────┘  └────────────────────────────────────┘ │
│  Tailwind CSS v3 • Axios • Zustand (state management)           │
└──────────────────────────┬──────────────────────────────────────┘
                           │  HTTP/JSON  REST API
┌──────────────────────────▼──────────────────────────────────────┐
│                        SERVER LAYER                             │
│  FastAPI (Python 3.11+) • Pydantic v2 • Uvicorn ASGI           │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌────────────────┐  │
│  │ Stage 1  │  │ Stage 2  │  │ Stage 3  │  │   Stage 4      │  │
│  │ Set Cover│→ │ Hungarian│→ │ Coloring │→ │ ST-Dijkstra    │  │
│  │ (NetworkX│  │ (SciPy   │  │(NetworkX)│  │ (NetworkX +    │  │
│  │  graph)  │  │ linear_  │  │          │  │  custom VRT/   │  │
│  │          │  │ sum_asgn)│  │          │  │  ERT tables)   │  │
│  └──────────┘  └──────────┘  └──────────┘  └────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Backend Stack

| Component | Technology | Purpose |
|---|---|---|
| **Runtime** | Python 3.11+ | Type union syntax, tomllib, perf gains |
| **API Framework** | FastAPI 0.111+ | Async endpoints, auto OpenAPI docs |
| **Data Validation** | Pydantic v2 | Request/response schema validation & serialization |
| **Graph Library** | NetworkX 3.x | Graph construction, Dijkstra, coloring algorithms |
| **Numerical** | SciPy 1.13+ | `scipy.optimize.linear_sum_assignment` (Hungarian) |
| **Scientific Arrays** | NumPy 1.26+ | Cost matrix construction, distance arrays |
| **Server** | Uvicorn + Gunicorn | Production ASGI serving |
| **Testing** | pytest + pytest-asyncio | Unit and integration tests |

### 3.3 Frontend Stack

| Component | Technology | Purpose |
|---|---|---|
| **Framework** | React 18 + Vite 5 | Component model, fast HMR |
| **Language** | TypeScript 5.x | Type-safe API contracts |
| **Styling** | Tailwind CSS v3 | Utility-first responsive layout |
| **Visualizer** | HTML5 Canvas API | 60 FPS grid + robot trajectory animation |
| **State** | Zustand | Lightweight global state (simulation step, selections) |
| **HTTP Client** | Axios | REST calls to FastAPI |
| **Animation Loop** | `requestAnimationFrame` | Frame-locked smooth robot movement |

### 3.4 Project Directory Structure

```
warehouse-fulfillment-optimizer/
├── SPECIFICATION.md              ← This document
├── README.md
├── backend/
│   ├── main.py                   # FastAPI app entry point
│   ├── api/
│   │   └── v1/
│   │       └── routes.py         # /api/v1/optimize-fulfillment endpoint
│   ├── core/
│   │   ├── graph_builder.py      # Warehouse graph G construction
│   │   ├── stage1_set_cover.py   # Greedy Set Cover
│   │   ├── stage2_hungarian.py   # Kuhn-Munkres assignment
│   │   ├── stage3_coloring.py    # Welsh-Powell / DSATUR
│   │   └── stage4_routing.py     # Space-Time Dijkstra + VRT/ERT
│   ├── models/
│   │   ├── request_models.py     # Pydantic v2 request schemas
│   │   └── response_models.py    # Pydantic v2 response schemas
│   ├── tests/
│   │   ├── test_set_cover.py
│   │   ├── test_hungarian.py
│   │   ├── test_coloring.py
│   │   ├── test_routing.py
│   │   └── test_integration.py
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── tailwind.config.ts
│   └── src/
│       ├── App.tsx
│       ├── components/
│       │   ├── ControlPanel.tsx  # Order/grid input forms
│       │   ├── Visualizer.tsx    # Canvas 60 FPS renderer
│       │   ├── StageDebugger.tsx # Per-stage output inspector
│       │   └── Legend.tsx
│       ├── store/
│       │   └── simulationStore.ts # Zustand store
│       ├── api/
│       │   └── optimizerApi.ts   # Axios client + types
│       └── types/
│           └── api.ts            # Shared TypeScript types
└── docker-compose.yml
```

---

## 4. JSON API Schemas

### 4.1 Endpoint

```
POST /api/v1/optimize-fulfillment
Content-Type: application/json
```

### 4.2 Request Payload Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "FulfillmentOptimizationRequest",
  "type": "object",
  "required": ["grid", "orders", "robots", "pods", "stations"],
  "properties": {

    "grid": {
      "type": "object",
      "description": "Warehouse floor layout",
      "required": ["rows", "cols", "obstacles", "narrow_aisles"],
      "properties": {
        "rows": { "type": "integer", "minimum": 2, "maximum": 200 },
        "cols": { "type": "integer", "minimum": 2, "maximum": 200 },
        "obstacles": {
          "type": "array",
          "description": "Impassable cells (walls, pillars)",
          "items": {
            "type": "object",
            "required": ["row", "col"],
            "properties": {
              "row": { "type": "integer" },
              "col": { "type": "integer" }
            }
          }
        },
        "narrow_aisles": {
          "type": "array",
          "description": "Single-lane corridor edge pairs for conflict detection",
          "items": {
            "type": "object",
            "required": ["from", "to"],
            "properties": {
              "from": { "type": "object", "properties": { "row": {"type":"integer"}, "col": {"type":"integer"} } },
              "to":   { "type": "object", "properties": { "row": {"type":"integer"}, "col": {"type":"integer"} } }
            }
          }
        }
      }
    },

    "orders": {
      "type": "array",
      "description": "Customer order list",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["order_id", "items", "priority", "deadline_seconds"],
        "properties": {
          "order_id":         { "type": "string" },
          "items":            { "type": "array", "items": { "type": "string" }, "minItems": 1 },
          "priority":         { "type": "integer", "enum": [1, 2, 3], "description": "1=High, 2=Medium, 3=Low" },
          "deadline_seconds": { "type": "number", "description": "Max fulfillment time from t=0" }
        }
      }
    },

    "pods": {
      "type": "array",
      "description": "Inventory pod definitions",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["pod_id", "position", "items"],
        "properties": {
          "pod_id":   { "type": "string" },
          "position": {
            "type": "object",
            "required": ["row", "col"],
            "properties": {
              "row": { "type": "integer" },
              "col": { "type": "integer" }
            }
          },
          "items": {
            "type": "array",
            "description": "SKU identifiers stocked in this pod",
            "items": { "type": "string" }
          }
        }
      }
    },

    "stations": {
      "type": "array",
      "description": "Pick station definitions",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["station_id", "position", "capacity"],
        "properties": {
          "station_id": { "type": "string" },
          "position": {
            "type": "object",
            "required": ["row", "col"],
            "properties": {
              "row": { "type": "integer" },
              "col": { "type": "integer" }
            }
          },
          "capacity": {
            "type": "integer",
            "description": "Max simultaneous pods this station can handle",
            "minimum": 1
          }
        }
      }
    },

    "robots": {
      "type": "array",
      "description": "Mobile robot fleet",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["robot_id", "start_position", "speed_cells_per_second"],
        "properties": {
          "robot_id": { "type": "string" },
          "start_position": {
            "type": "object",
            "required": ["row", "col"],
            "properties": {
              "row": { "type": "integer" },
              "col": { "type": "integer" }
            }
          },
          "speed_cells_per_second": {
            "type": "number",
            "minimum": 0.1,
            "maximum": 10.0
          }
        }
      }
    },

    "config": {
      "type": "object",
      "description": "Algorithm configuration overrides",
      "properties": {
        "coloring_heuristic":  { "type": "string", "enum": ["welsh_powell", "dsatur"], "default": "dsatur" },
        "priority_strategy":   { "type": "string", "enum": ["fifo", "sjf", "deadline", "conflict_guided"], "default": "deadline" },
        "max_time_steps":      { "type": "integer", "minimum": 10, "maximum": 10000, "default": 500 },
        "allow_robot_waiting": { "type": "boolean", "default": true }
      }
    }
  }
}
```

### 4.3 Response Payload Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "FulfillmentOptimizationResponse",
  "type": "object",
  "required": ["status", "pipeline_stages", "robot_trajectories", "metrics"],
  "properties": {

    "status": {
      "type": "string",
      "enum": ["success", "partial", "infeasible"],
      "description": "Overall solve status"
    },

    "pipeline_stages": {
      "type": "object",
      "description": "Per-stage algorithm outputs for step-by-step inspection",
      "properties": {

        "stage1_set_cover": {
          "type": "object",
          "properties": {
            "selected_pod_ids":       { "type": "array", "items": { "type": "string" } },
            "total_items_covered":    { "type": "integer" },
            "universe_size":          { "type": "integer" },
            "greedy_iterations":      { "type": "integer" },
            "approximation_ratio":    { "type": "number", "description": "Achieved cost / lower bound estimate" },
            "coverage_map": {
              "type": "object",
              "description": "Maps each order_id to the pod_ids that fulfill it",
              "additionalProperties": { "type": "array", "items": { "type": "string" } }
            }
          }
        },

        "stage2_hungarian": {
          "type": "object",
          "properties": {
            "assignment": {
              "type": "array",
              "description": "Optimal pod-to-station mapping",
              "items": {
                "type": "object",
                "properties": {
                  "pod_id":          { "type": "string" },
                  "station_id":      { "type": "string" },
                  "travel_distance": { "type": "number" }
                }
              }
            },
            "cost_matrix":        { "type": "array", "items": { "type": "array", "items": { "type": "number" } } },
            "total_travel_cost":  { "type": "number" },
            "algorithm":          { "type": "string", "const": "kuhn_munkres" }
          }
        },

        "stage3_coloring": {
          "type": "object",
          "properties": {
            "conflict_edges": {
              "type": "array",
              "description": "Pod pairs sharing a narrow aisle",
              "items": {
                "type": "object",
                "properties": {
                  "pod_a":        { "type": "string" },
                  "pod_b":        { "type": "string" },
                  "shared_aisle": { "type": "array", "items": { "type": "object" } }
                }
              }
            },
            "coloring": {
              "type": "object",
              "description": "Maps pod_id to its assigned time-slot color (integer)",
              "additionalProperties": { "type": "integer" }
            },
            "chromatic_number_used": { "type": "integer" },
            "heuristic_used":        { "type": "string", "enum": ["welsh_powell", "dsatur"] },
            "time_slot_groups": {
              "type": "array",
              "description": "Groups of pods that may move simultaneously",
              "items": {
                "type": "object",
                "properties": {
                  "time_slot": { "type": "integer" },
                  "pod_ids":   { "type": "array", "items": { "type": "string" } }
                }
              }
            }
          }
        },

        "stage4_routing": {
          "type": "object",
          "properties": {
            "planning_order": {
              "type": "array",
              "description": "Robot IDs in the order they were planned (priority order)",
              "items": { "type": "string" }
            },
            "total_timesteps_used": { "type": "integer" },
            "robots_failed":        { "type": "array", "items": { "type": "string" }, "description": "Robot IDs for which no path was found" }
          }
        }
      }
    },

    "robot_trajectories": {
      "type": "array",
      "description": "Full step-by-step movement plan per robot",
      "items": {
        "type": "object",
        "required": ["robot_id", "trajectory", "pod_id", "station_id", "total_steps", "completion_time"],
        "properties": {
          "robot_id":        { "type": "string" },
          "pod_id":          { "type": "string", "description": "Pod being transported by this robot" },
          "station_id":      { "type": "string", "description": "Destination pick station" },
          "total_steps":     { "type": "integer" },
          "completion_time": { "type": "number", "description": "Wall-clock fulfillment time in seconds" },
          "trajectory": {
            "type": "array",
            "description": "Ordered list of space-time waypoints",
            "items": {
              "type": "object",
              "required": ["timestep", "row", "col", "action"],
              "properties": {
                "timestep": { "type": "integer", "minimum": 0 },
                "row":      { "type": "integer" },
                "col":      { "type": "integer" },
                "action": {
                  "type": "string",
                  "enum": ["move", "wait", "pickup_pod", "deliver_pod", "return_to_home"],
                  "description": "Semantic action at this waypoint"
                }
              }
            }
          }
        }
      }
    },

    "metrics": {
      "type": "object",
      "description": "Aggregate performance metrics",
      "properties": {
        "makespan_seconds":        { "type": "number", "description": "Time until last robot completes (max completion time)" },
        "total_travel_distance":   { "type": "number", "description": "Sum of all robot path lengths" },
        "orders_fulfilled":        { "type": "integer" },
        "orders_total":            { "type": "integer" },
        "pods_selected":           { "type": "integer" },
        "coloring_time_slots":     { "type": "integer" },
        "collision_checks_passed": { "type": "boolean", "description": "Post-solve verification flag" },
        "solve_time_ms":           { "type": "number", "description": "Total backend computation time" },
        "stage_times_ms": {
          "type": "object",
          "properties": {
            "stage1": { "type": "number" },
            "stage2": { "type": "number" },
            "stage3": { "type": "number" },
            "stage4": { "type": "number" }
          }
        }
      }
    }
  }
}
```

### 4.4 Minimal Working Example

**Request:**
```json
{
  "grid": {
    "rows": 10, "cols": 10,
    "obstacles": [{"row": 5, "col": 5}],
    "narrow_aisles": [
      {"from": {"row": 3, "col": 2}, "to": {"row": 3, "col": 3}},
      {"from": {"row": 3, "col": 3}, "to": {"row": 3, "col": 4}}
    ]
  },
  "orders": [
    {"order_id": "O1", "items": ["SKU-A", "SKU-B"], "priority": 1, "deadline_seconds": 120},
    {"order_id": "O2", "items": ["SKU-B", "SKU-C"], "priority": 2, "deadline_seconds": 180}
  ],
  "pods": [
    {"pod_id": "P1", "position": {"row": 2, "col": 1}, "items": ["SKU-A", "SKU-B"]},
    {"pod_id": "P2", "position": {"row": 7, "col": 8}, "items": ["SKU-B", "SKU-C"]},
    {"pod_id": "P3", "position": {"row": 1, "col": 9}, "items": ["SKU-C", "SKU-D"]}
  ],
  "stations": [
    {"station_id": "S1", "position": {"row": 0, "col": 5}, "capacity": 2},
    {"station_id": "S2", "position": {"row": 9, "col": 5}, "capacity": 2}
  ],
  "robots": [
    {"robot_id": "R1", "start_position": {"row": 0, "col": 0}, "speed_cells_per_second": 1.0},
    {"robot_id": "R2", "start_position": {"row": 9, "col": 0}, "speed_cells_per_second": 1.0}
  ],
  "config": {
    "coloring_heuristic": "dsatur",
    "priority_strategy": "deadline",
    "max_time_steps": 100
  }
}
```

---

## 5. Test & Verification Plan

### 5.1 Testing Philosophy

Each stage is tested in **isolation** (unit tests) before integration testing. Post-solve **invariant checkers** run on every result to verify collision freedom regardless of algorithm path.

### 5.2 Stage 1 — Set Cover Tests

| Test ID | Description | Oracle / Bound |
|---|---|---|
| `TC-SC-01` | Single order, single pod covers all items | Exactly 1 pod selected |
| `TC-SC-02` | Fully disjoint items across pods | All pods selected |
| `TC-SC-03` | Exact greedy cover of known minimum | Verify $|\mathcal{P}^*| = \text{OPT}$ on small instance |
| `TC-SC-04` | Approximation ratio bound on 1000-item universe | Ratio $\leq \ln(|U|) + 1$ |
| `TC-SC-05` | Empty item universe (trivial case) | 0 pods selected |
| `TC-SC-06` | Infeasible: item required but no pod stocks it | Raises `InfeasibleCoverError` |

### 5.3 Stage 2 — Hungarian Algorithm Tests

| Test ID | Description | Oracle / Bound |
|---|---|---|
| `TC-HA-01` | 2×2 cost matrix, hand-verified optimal | Exact matching |
| `TC-HA-02` | 5×5 matrix, brute-force verified optimum | $\text{HUNGARIAN} = \text{BRUTE}$ |
| `TC-HA-03` | Rectangular matrix ($q < p$) — fewer pods than stations | All pods assigned, some stations idle |
| `TC-HA-04` | All equal costs | Any valid assignment accepted |
| `TC-HA-05` | Optimal cost ≤ greedy nearest-station cost | Confirm global optimality |
| `TC-HA-06` | 50×50 matrix timing benchmark | Completes in < 100 ms |

### 5.4 Stage 3 — Vertex Coloring Tests

| Test ID | Description | Oracle / Bound |
|---|---|---|
| `TC-VC-01` | Complete graph $K_n$ conflict graph | Exactly $n$ colors required |
| `TC-VC-02` | Bipartite conflict graph | Exactly 2 colors (known optimal) |
| `TC-VC-03` | Empty conflict graph (no shared aisles) | Exactly 1 color |
| `TC-VC-04` | Path graph $P_n$ | 2 colors (known optimal) |
| `TC-VC-05` | DSATUR produces $\leq$ Welsh-Powell colors on 100 random graphs | Empirical quality comparison |
| `TC-VC-06` | Proper coloring invariant | No two adjacent nodes share a color |

### 5.5 Stage 4 — Space-Time Dijkstra Tests

| Test ID | Description | Oracle / Bound |
|---|---|---|
| `TC-RT-01` | Single robot, open grid | Path equals BFS shortest path |
| `TC-RT-02` | Two robots, head-on collision scenario | One robot waits; no collision |
| `TC-RT-03` | Edge-swap scenario (robots crossing same edge simultaneously) | ERT prevents swap; paths diverge |
| `TC-RT-04` | No feasible path (robot fully surrounded by reservations) | Returns `NO_PATH_FOUND` gracefully |
| `TC-RT-05` | 10 robots, 20×20 grid, 500 timesteps | All paths collision-free |
| `TC-RT-06` | Priority reordering changes total makespan | Deadline-driven ≤ FIFO makespan on SLA-heavy workload |

### 5.6 Integration Tests

| Test ID | Description | Acceptance Criteria |
|---|---|---|
| `TC-INT-01` | End-to-end: 5 orders, 10 pods, 4 robots, 15×15 grid | Status = "success", all orders fulfilled |
| `TC-INT-02` | Partial fulfillment: some items unavailable | Status = "partial", fulfilled orders accurate |
| `TC-INT-03` | Large scale: 50 orders, 100 pods, 20 robots, 50×50 grid | Completes in < 5 seconds |
| `TC-INT-04` | API schema validation: malformed request | HTTP 422 Unprocessable Entity returned |
| `TC-INT-05` | Determinism: same input → same output | Bit-identical responses on two runs |

### 5.7 Collision Invariance Checker

An independent post-solve verifier runs on every response:

```python
def verify_collision_freedom(trajectories: list[RobotTrajectory]) -> CollisionReport:
    occupied: dict[tuple[int, int, int], str] = {}  # (row, col, t) -> robot_id
    edge_used: dict[tuple[int,int,int,int,int], str] = {}  # (r1,c1,r2,c2,t) -> robot_id

    for traj in trajectories:
        for i, wp in enumerate(traj.trajectory):
            key = (wp.row, wp.col, wp.timestep)
            if key in occupied:
                raise CollisionError(f"Vertex collision: {traj.robot_id} vs {occupied[key]} at {key}")
            occupied[key] = traj.robot_id

            if i > 0:
                prev = traj.trajectory[i - 1]
                edge_key = (prev.row, prev.col, wp.row, wp.col, prev.timestep)
                reverse_key = (wp.row, wp.col, prev.row, prev.col, prev.timestep)
                if reverse_key in edge_used:
                    raise CollisionError(f"Edge-swap collision: {traj.robot_id} vs {edge_used[reverse_key]}")
                edge_used[edge_key] = traj.robot_id

    return CollisionReport(passed=True, vertex_checks=len(occupied), edge_checks=len(edge_used))
```

### 5.8 Optimality Benchmarks

| Benchmark | Method | Target |
|---|---|---|
| Set Cover Ratio | Compare greedy vs. ILP (small instances) | Ratio ≤ $\ln(|U|) + 1$ always |
| Assignment Optimality | Compare Hungarian vs. brute force ($n \leq 8$) | 100% match |
| Coloring Quality | Compare DSATUR vs. optimal (brute, $n \leq 12$) | DSATUR within 1 color of optimal |
| Makespan vs. Lower Bound | Compare ST-Dijkstra makespan vs. $\max_i \text{len}(p_i)$ | Within 2× lower bound |

---

## Appendix A: Symbol Reference

| Symbol | Meaning |
|---|---|
| $G = (V, E, w)$ | Weighted warehouse graph |
| $\mathcal{O}$ | Order set |
| $\mathcal{P}^*$ | Selected pod set (Stage 1 output) |
| $U$ | Item universe (union of all order items) |
| $\pi^*$ | Optimal pod-to-station assignment (Stage 2 output) |
| $G_C$ | Conflict graph (Stage 3 input) |
| $\chi(G_C)$ | Chromatic number of conflict graph |
| $G_{ST}$ | Space-time expanded graph (Stage 4) |
| $\text{VRT}[v][t]$ | Vertex reservation table entry |
| $\text{ERT}[(u,v)][t]$ | Edge reservation table entry |
| $T_{\max}$ | Maximum planning time horizon |
| $H(k)$ | $k$-th harmonic number |

---

## Appendix B: Graph Theory Connections Summary

| Stage | Graph Structure | Algorithm Class | Complexity |
|---|---|---|---|
| 1 — Pod Selection | Bipartite availability graph | Greedy approximation | $O(n \cdot |U|)$ |
| 2 — Station Pairing | Weighted complete bipartite graph | Min-weight perfect matching | $O(n^3)$ |
| 3 — Conflict Resolution | General undirected conflict graph | Graph coloring (NP-hard, heuristic) | $O(n^2)$ |
| 4 — Collision-Free Routing | Space-time directed graph | Single-source shortest path | $O(k \cdot |V| \cdot T \log(|V|T))$ |

---

*End of SPECIFICATION.md — v1.0*
