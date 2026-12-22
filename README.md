# Graph-Based Multi-Agent Warehouse Fulfillment Optimizer

A full-stack multi-agent robotic warehouse simulation and combinatorial optimization engine that models order fulfillment as a **4-stage graph theory pipeline**. Built with **Python (FastAPI, SciPy, NetworkX)** and **React / TypeScript (HTML5 Canvas)**, the system transforms multi-SKU customer orders into provably collision-free robot trajectories in under 200 ms.

---

## Key Features

- **4-Stage Combinatorial Optimization Pipeline**
  1. **Stage 1 — Minimum Pod Selection (Greedy Set Cover):** Minimizes total inventory pods dispatched to cover all requested SKUs, achieving an $H(\vert{}U\vert{})$ logarithmic approximation bound and reducing pod retrievals by 33%–50%.
  2. **Stage 2 — Pod-to-Station Assignment (Hungarian Algorithm):** Constructs a weighted bipartite graph between selected pods and picking stations, solved via Kuhn-Munkres (`linear_sum_assignment`) with **multi-wave station batching** when selected pods exceed available stations.
  3. **Stage 3 — Contention Scheduling (DSATUR / Welsh-Powell Coloring):** Builds an aisle-contention conflict graph and partitions overlapping tasks into conflict-free parallel execution slots bounded by $\chi(G_c)$.
  4. **Stage 4 — Collision-Free Routing (3D Space-Time Dijkstra):** Lifts the 2D warehouse grid into a 3D $(x, y, t)$ state-space graph using **Vertex Reservation Tables (VRT)** and **Edge Reservation Tables (ERT)** to prevent both vertex and head-on edge-swap collisions.
- **Interactive Simulation Dashboard:**
  - Live **Custom Order Builder** (select arbitrary combinations of `SKU-A` through `SKU-H` and priority levels `P1–P3`).
  - Preset layouts including `Small Contention Grid (8×8)`, `Standard 12×12 Warehouse`, and `Narrow Aisle Collision Test`.
  - High-DPI HTML5 Canvas playback with speed controls, timeline scrubbing, and visual **`WAIT`-state collision-avoidance indicators**.
- **Automated Verification:** Includes **70/70 passing Pytest unit and integration tests** enforcing strict post-optimization collision-freedom invariants.

---

## Architecture & Complexity

| Stage | Algorithm | Graph Abstraction | Time Complexity |
| :--- | :--- | :--- | :--- |
| **Stage 1** | Greedy Set Cover | Set System $(U, P)$ | $O(\Vert{}U\Vert{} \cdot \Vert{}P\Vert{})$ |
| **Stage 2** | Kuhn-Munkres (Hungarian) | Weighted Bipartite Graph $K_{\Vert{}P_w\Vert{},\Vert{}S\Vert{}}$ | $O(n^3)$ |
| **Stage 3** | DSATUR / Welsh-Powell | Undirected Conflict Graph $G_c$ | $O(\Vert{}V\Vert{}^2)$ |
| **Stage 4** | Space-Time Dijkstra | 3D State-Space DAG $G_{ST}$ | $O(\Vert{}E_{ST}\Vert{} \log \Vert{}V_{ST}\Vert{})$ |

---

## Benchmark Performance

| Scenario | Orders / SKUs | Pods Selected | Makespan | Solve Time | Collisions |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Small Contention Grid (8×8)** | 3 / 4 | 2 / 4 (`P1, P3`) | 8.00 s | 47.5 ms | 0 (Verified) |
| **Standard Warehouse (12×12)** | 5 / 8 | 4 / 8 (`P1, P2, P7, P8`) | 16.00 s | 186.0 ms | 0 (Verified) |
| **Full 8-SKU Multi-Wave Batch** | 8 / 8 | 4 / 8 (`P1, P2, P7, P8`) | 16.00 s | 188.3 ms | 0 (Verified) |

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, NetworkX, SciPy, NumPy
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Zustand, HTML5 2D Canvas
- **Testing:** Pytest

---

## Getting Started

### 1. Clone the Repository
```bash
git clone [https://github.com/siddhi472006/warehouse_fulfillment_optimizer.git](https://github.com/siddhi472006/warehouse_fulfillment_optimizer.git)
cd warehouse_fulfillment_optimizer


### 2. Run the Backend
cd backend
python3 -m uvicorn main:app --port 8000 --reload

### 3. Run the frontend (react + vite)
cd frontend
npm install
npm run dev

### 4. Run the automated test suite
cd backend
pytest

### Project Structure
warehouse_fulfillment_optimizer/
├── backend/
│   ├── core/                # Stage 1–4 graph algorithms & orchestrator
│   ├── tests/               # 70 unit & integration tests (Pytest)
│   └── main.py              # FastAPI server & REST endpoints
├── frontend/
│   └── src/                 # React dashboard, Canvas visualizer & Zustand store
├── SPECIFICATION.md         # System & algorithmic specification
└── .gitignore