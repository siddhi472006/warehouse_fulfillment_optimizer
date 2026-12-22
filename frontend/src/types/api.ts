// ─────────────────────────────────────────────────────────────────────────────
// API Types — mirrors SPECIFICATION.md §4.2 and §4.3
// ─────────────────────────────────────────────────────────────────────────────

export interface GridCell { row: number; col: number }

export interface NarrowAisle { from: GridCell; to: GridCell }

export interface GridSchema {
  rows: number
  cols: number
  obstacles: GridCell[]
  narrow_aisles: NarrowAisle[]
}

export interface OrderSchema {
  order_id: string
  items: string[]
  priority: 1 | 2 | 3
  deadline_seconds: number
}

export interface PodSchema {
  pod_id: string
  position: GridCell
  items: string[]
}

export interface StationSchema {
  station_id: string
  position: GridCell
  capacity: number
}

export interface RobotSchema {
  robot_id: string
  start_position: GridCell
  speed_cells_per_second: number
}

export interface AlgorithmConfig {
  coloring_heuristic: 'dsatur' | 'welsh_powell'
  priority_strategy:  'fifo' | 'sjf' | 'deadline' | 'conflict_guided'
  max_time_steps: number
  allow_robot_waiting: boolean
}

export interface FulfillmentRequest {
  grid: GridSchema
  orders: OrderSchema[]
  pods: PodSchema[]
  stations: StationSchema[]
  robots: RobotSchema[]
  config: AlgorithmConfig
}

// ─────────────────────────────────────────────────────────────────────────────
// Response types
// ─────────────────────────────────────────────────────────────────────────────

export type WaypointAction = 'start' | 'move' | 'wait' | 'pickup_pod' | 'deliver_pod'

export interface Waypoint {
  timestep: number
  row: number
  col: number
  action: WaypointAction
}

export interface RobotTrajectory {
  robot_id: string
  pod_id: string
  station_id: string
  trajectory: Waypoint[]
  total_steps: number
  completion_time: number
}

export interface Stage1Result {
  selected_pod_ids: string[]
  total_items_covered: number
  universe_size: number
  greedy_iterations: number
  approximation_ratio: number
  harmonic_bound: number
  coverage_map: Record<string, string[]>
  uncovered_items: string[]
}

export interface AssignmentEntry {
  pod_id: string
  station_id: string
  travel_distance: number
}

export interface Stage2Result {
  assignment: AssignmentEntry[]
  total_travel_cost: number
  algorithm: string
}

export interface ConflictEdge { pod_a: string; pod_b: string }

export interface TimeSlotGroup { time_slot: number; pod_ids: string[] }

export interface Stage3Result {
  conflict_edges: ConflictEdge[]
  coloring: Record<string, number>
  chromatic_number_used: number
  heuristic_used: string
  time_slot_groups: TimeSlotGroup[]
}

export interface Stage4Result {
  planning_order: string[]
  total_timesteps_used: number
  robots_failed: string[]
}

export interface PipelineStages {
  stage1_set_cover: Stage1Result
  stage2_hungarian:  Stage2Result
  stage3_coloring:   Stage3Result
  stage4_routing:    Stage4Result
}

export interface StageTimes { stage1: number; stage2: number; stage3: number; stage4: number }

export interface Metrics {
  makespan_seconds: number
  total_travel_distance: number
  orders_fulfilled: number
  orders_total: number
  pods_selected: number
  coloring_time_slots: number
  collision_checks_passed: boolean
  collision_violations: string[]
  collisions_avoided: number
  solve_time_ms: number
  stage_times_ms: StageTimes
}

export interface FulfillmentResponse {
  status: 'success' | 'partial' | 'infeasible'
  pipeline_stages: PipelineStages
  robot_trajectories: RobotTrajectory[]
  metrics: Metrics
}

export interface Preset {
  id: string
  name: string
  description: string
  request: FulfillmentRequest
}
