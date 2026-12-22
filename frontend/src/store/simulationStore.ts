import { create } from 'zustand'
import type { FulfillmentRequest, FulfillmentResponse, Waypoint, RobotTrajectory } from '../types/api'

// Pre-computed lookup: robot_id → (timestep → Waypoint)
export type PositionLookup = Map<string, Map<number, Waypoint>>

function buildLookup(trajectories: RobotTrajectory[]): PositionLookup {
  const lookup: PositionLookup = new Map()
  for (const traj of trajectories) {
    const tMap = new Map<number, Waypoint>()
    for (const wp of traj.trajectory) tMap.set(wp.timestep, wp)
    lookup.set(traj.robot_id, tMap)
  }
  return lookup
}

interface SimulationState {
  // ── Input ────────────────────────────────────────────────────────────────
  selectedPresetId: string | null
  request: FulfillmentRequest | null

  // ── Result ───────────────────────────────────────────────────────────────
  result:        FulfillmentResponse | null
  positionLookup: PositionLookup
  isLoading:     boolean
  error:         string | null

  // ── Playback ─────────────────────────────────────────────────────────────
  currentTimestep: number
  maxTimestep:     number
  isPlaying:       boolean
  speed:           number   // timesteps per second during playback

  // ── Actions ──────────────────────────────────────────────────────────────
  setPresetId:  (id: string | null) => void
  setRequest:   (req: FulfillmentRequest) => void
  setResult:    (res: FulfillmentResponse) => void
  setLoading:   (v: boolean) => void
  setError:     (e: string | null) => void
  setTimestep:  (t: number) => void
  stepForward:  () => void
  stepBack:     () => void
  setPlaying:   (v: boolean) => void
  setSpeed:     (v: number)  => void
  reset:        () => void
}

export const useSimStore = create<SimulationState>((set, get) => ({
  selectedPresetId: null,
  request:   null,
  result:    null,
  positionLookup: new Map(),
  isLoading: false,
  error:     null,

  currentTimestep: 0,
  maxTimestep:     0,
  isPlaying:       false,
  speed:           2,

  setPresetId: (id) => set({ selectedPresetId: id }),

  setRequest: (req) => set({ request: req }),

  setResult: (res) => {
    const max = res.pipeline_stages.stage4_routing.total_timesteps_used
    set({
      result:          res,
      positionLookup:  buildLookup(res.robot_trajectories),
      maxTimestep:     max,
      currentTimestep: 0,
      isPlaying:       false,
      error:           null,
    })
  },

  setLoading: (v) => set({ isLoading: v }),
  setError:   (e) => set({ error: e, isLoading: false }),

  setTimestep: (t) => {
    const max = get().maxTimestep
    set({ currentTimestep: Math.max(0, Math.min(t, max)) })
  },

  stepForward: () => {
    const { currentTimestep, maxTimestep } = get()
    set({ currentTimestep: Math.min(currentTimestep + 1, maxTimestep) })
  },

  stepBack: () => {
    const { currentTimestep } = get()
    set({ currentTimestep: Math.max(currentTimestep - 1, 0) })
  },

  setPlaying: (v) => set({ isPlaying: v }),
  setSpeed:   (v) => set({ speed: v }),

  reset: () =>
    set({
      result:          null,
      positionLookup:  new Map(),
      isLoading:       false,
      error:           null,
      currentTimestep: 0,
      maxTimestep:     0,
      isPlaying:       false,
    }),
}))
