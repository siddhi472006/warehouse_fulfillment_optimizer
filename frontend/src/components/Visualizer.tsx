import { useEffect, useRef, useCallback } from 'react'
import { useSimStore } from '../store/simulationStore'
import type { FulfillmentRequest, Waypoint } from '../types/api'

// ─────────────────────────────────────────────────────────────────────────────
// Fixed per-robot colour palette (index-stable, not slot-based)
// R1=Cyan  R2=Amber  R3=Violet  R4=Emerald  R5=Pink  R6=Yellow  R7=Blue  R8=Red
// ─────────────────────────────────────────────────────────────────────────────
const ROBOT_COLORS = [
  '#38bdf8', // cyan   – R1
  '#fbbf24', // amber  – R2
  '#a78bfa', // violet – R3
  '#34d399', // emerald– R4
  '#f472b6', // pink   – R5
  '#facc15', // yellow – R6
  '#60a5fa', // blue   – R7
  '#f87171', // red    – R8
]

function robotColor(index: number): string {
  return ROBOT_COLORS[index % ROBOT_COLORS.length]
}

// ─────────────────────────────────────────────────────────────────────────────
// Safe "last known position at or before t" – works even when posMap is sparse
// ─────────────────────────────────────────────────────────────────────────────
function positionAt(posMap: Map<number, Waypoint>, t: number): Waypoint | undefined {
  const direct = posMap.get(t)
  if (direct) return direct
  let best: Waypoint | undefined
  for (const [ts, wp] of posMap) {
    if (ts <= t && (best === undefined || ts > best.timestep)) best = wp
  }
  return best
}

// ─────────────────────────────────────────────────────────────────────────────
// Is the robot carrying a pod at timestep t?
// Between pickup_pod (exclusive) and deliver_pod (inclusive).
// ─────────────────────────────────────────────────────────────────────────────
function isCarryingAt(waypoints: Waypoint[], t: number): boolean {
  let pickedUp = false
  let delivered = false
  for (const wp of waypoints) {
    if (wp.timestep > t) break
    if (wp.action === 'pickup_pod')  pickedUp  = true
    if (wp.action === 'deliver_pod') delivered = true
  }
  return pickedUp && !delivered
}

// ─────────────────────────────────────────────────────────────────────────────
interface Props { request: FulfillmentRequest | null }

export default function Visualizer({ request }: Props) {
  const canvasRef    = useRef<HTMLCanvasElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const animFrameRef = useRef<number>(0)
  const lastTickRef  = useRef<number>(0)

  const {
    result, positionLookup,
    currentTimestep, isPlaying, speed,
    stepForward, setPlaying,
  } = useSimStore()

  // ── Draw frame ──────────────────────────────────────────────────────────────
  const draw = useCallback(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const dpr = window.devicePixelRatio || 1
    // All drawing coordinates are CSS pixels (ctx is already scaled dpr→physical)
    const W   = canvas.width  / dpr
    const H   = canvas.height / dpr

    // ── Empty-state placeholder ───────────────────────────────────────────
    if (!request) {
      ctx.clearRect(0, 0, W, H)
      ctx.fillStyle = '#0f172a'
      ctx.fillRect(0, 0, W, H)
      ctx.fillStyle = '#475569'
      ctx.font = `14px JetBrains Mono, monospace`
      ctx.textAlign    = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText('Select a preset and run the optimizer', W / 2, H / 2)
      return
    }

    const rows = request.grid.rows
    const cols = request.grid.cols
    const pad  = 14                        // CSS px — ctx already scaled
    const cW   = (W - pad * 2) / cols
    const cH   = (H - pad * 2) / rows

    const cellX = (c: number) => pad + c * cW
    const cellY = (r: number) => pad + r * cH
    const cellCX = (c: number) => cellX(c) + cW / 2
    const cellCY = (r: number) => cellY(r) + cH / 2

    const obstacleSet = new Set(request.grid.obstacles.map(o => `${o.row},${o.col}`))

    // ── Background ────────────────────────────────────────────────────────
    ctx.fillStyle = '#0f172a'
    ctx.fillRect(0, 0, W, H)

    // ── Grid cells ────────────────────────────────────────────────────────
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const x  = cellX(c), y = cellY(r)
        const ob = obstacleSet.has(`${r},${c}`)
        ctx.fillStyle = ob ? '#1a2535' : 'rgba(30,58,95,0.12)'
        ctx.fillRect(x, y, cW - 1, cH - 1)

        if (ob) {
          ctx.strokeStyle = '#2d3f55'
          ctx.lineWidth   = 0.5
          ctx.beginPath()
          ctx.moveTo(x, y);         ctx.lineTo(x + cW - 1, y + cH - 1)
          ctx.moveTo(x + cW - 1, y); ctx.lineTo(x, y + cH - 1)
          ctx.stroke()
        }

        // Grid lines
        ctx.strokeStyle = '#1e293b'
        ctx.lineWidth   = 0.5
        ctx.strokeRect(x, y, cW - 1, cH - 1)
      }
    }

    // ── Narrow-aisle edge highlights (orange bar on the shared edge) ──────
    for (const na of request.grid.narrow_aisles) {
      const { from: f, to: t } = na
      ctx.strokeStyle = 'rgba(251,146,60,0.75)'
      ctx.lineWidth   = 3
      ctx.beginPath()
      if (f.row === t.row) {              // horizontal neighbour → vertical bar
        const ex = cellX(Math.max(f.col, t.col))
        ctx.moveTo(ex, cellY(f.row))
        ctx.lineTo(ex, cellY(f.row) + cH - 1)
      } else {                            // vertical neighbour   → horizontal bar
        const ey = cellY(Math.max(f.row, t.row))
        ctx.moveTo(cellX(f.col),          ey)
        ctx.lineTo(cellX(f.col) + cW - 1, ey)
      }
      ctx.stroke()
    }

    // ── Route dotted path lines (drawn before robots so robots sit on top) ─
    if (result) {
      for (let ri = 0; ri < result.robot_trajectories.length; ri++) {
        const traj  = result.robot_trajectories[ri]
        const color = robotColor(ri)
        const wps   = traj.trajectory

        if (wps.length < 2) continue

        ctx.save()
        ctx.globalAlpha  = 0.28
        ctx.strokeStyle  = color
        ctx.lineWidth    = Math.max(1.5, cW * 0.07)
        ctx.setLineDash([Math.max(2, cW * 0.12), Math.max(3, cW * 0.18)])
        ctx.lineCap      = 'round'
        ctx.lineJoin     = 'round'

        ctx.beginPath()
        ctx.moveTo(cellCX(wps[0].col), cellCY(wps[0].row))
        for (let i = 1; i < wps.length; i++) {
          ctx.lineTo(cellCX(wps[i].col), cellCY(wps[i].row))
        }
        ctx.stroke()
        ctx.restore()

        // Start-position marker (hollow diamond)
        const startWp = wps[0]
        ctx.save()
        ctx.globalAlpha = 0.55
        ctx.strokeStyle = color
        ctx.lineWidth   = 1.5
        const sx = cellCX(startWp.col), sy = cellCY(startWp.row)
        const dm = Math.min(cW, cH) * 0.18
        ctx.beginPath()
        ctx.moveTo(sx, sy - dm)
        ctx.lineTo(sx + dm, sy)
        ctx.lineTo(sx, sy + dm)
        ctx.lineTo(sx - dm, sy)
        ctx.closePath()
        ctx.stroke()
        ctx.restore()
      }
    }

    // ── Pod home positions ────────────────────────────────────────────────
    const selectedPodIds = new Set(
      result?.pipeline_stages.stage1_set_cover.selected_pod_ids ?? []
    )
    for (const pod of request.pods) {
      const x  = cellX(pod.position.col), y = cellY(pod.position.row)
      const sel = selectedPodIds.has(pod.pod_id)
      ctx.strokeStyle = sel ? '#22c55e' : '#334155'
      ctx.lineWidth   = sel ? 2 : 1
      ctx.setLineDash([3, 2])
      ctx.strokeRect(x + 2, y + 2, cW - 5, cH - 5)
      ctx.setLineDash([])

      ctx.fillStyle    = sel ? '#22c55e' : '#475569'
      ctx.font         = `bold ${Math.max(8, Math.min(cW, cH) * 0.30)}px monospace`
      ctx.textAlign    = 'center'
      ctx.textBaseline = 'middle'
      ctx.fillText(pod.pod_id, x + cW / 2, y + cH / 2)
    }

    // ── Pick stations – Bug fix: full border + numbered label for EVERY station ─
    // Determine which stations have a robot currently visiting them
    const activeStationIds = new Set<string>()
    if (result) {
      for (const traj of result.robot_trajectories) {
        const posMap = positionLookup.get(traj.robot_id)
        if (!posMap) continue
        const wp = positionAt(posMap, currentTimestep)
        if (!wp) continue
        // Find the station whose position matches the robot's current cell
        for (const st of request.stations) {
          if (st.position.row === wp.row && st.position.col === wp.col) {
            activeStationIds.add(st.station_id)
          }
        }
      }
    }

    for (const st of request.stations) {
      const x  = cellX(st.position.col), y = cellY(st.position.row)
      const isActive = activeStationIds.has(st.station_id)
      const radius   = 5

      // Glow when a robot is present
      if (isActive) {
        ctx.save()
        ctx.shadowColor = '#22c55e'
        ctx.shadowBlur  = 18
        ctx.fillStyle   = 'rgba(34,197,94,0.18)'
        ctx.beginPath()
        ctx.roundRect(x + 1, y + 1, cW - 3, cH - 3, radius)
        ctx.fill()
        ctx.restore()
      }

      // Background fill
      ctx.fillStyle = isActive
        ? 'rgba(34,197,94,0.20)'
        : 'rgba(59,130,246,0.18)'
      ctx.beginPath()
      ctx.roundRect(x + 2, y + 2, cW - 5, cH - 5, radius)
      ctx.fill()

      // Border – bright and solid
      ctx.strokeStyle = isActive ? '#22c55e' : '#3b82f6'
      ctx.lineWidth   = isActive ? 2.5 : 2
      ctx.beginPath()
      ctx.roundRect(x + 2, y + 2, cW - 5, cH - 5, radius)
      ctx.stroke()

      // Label — use full station_id ("S1", "S2", "S3", …)
      const fontSize = Math.max(8, Math.min(cW, cH) * 0.34)
      ctx.fillStyle    = isActive ? '#86efac' : '#93c5fd'
      ctx.font         = `bold ${fontSize}px monospace`
      ctx.textAlign    = 'center'
      ctx.textBaseline = 'middle'

      if (isActive) {
        // Show green checkmark when robot is delivering here
        ctx.fillText('✓', x + cW * 0.70, y + cH * 0.28)
        ctx.fillStyle = '#86efac'
        ctx.fillText(st.station_id, x + cW / 2, y + cH / 2)
      } else {
        ctx.fillText(st.station_id, x + cW / 2, y + cH / 2)
      }
    }

    // ── Robots at current timestep ────────────────────────────────────────
    if (result) {
      const radius = Math.max(6, Math.min(cW, cH) * 0.30)

      for (let ri = 0; ri < result.robot_trajectories.length; ri++) {
        const traj   = result.robot_trajectories[ri]
        const posMap = positionLookup.get(traj.robot_id)
        if (!posMap) continue

        const color = robotColor(ri)
        const wps   = traj.trajectory

        // ── Ghost trail (last 6 steps) ──────────────────────────────────
        for (let dt = 6; dt >= 1; dt--) {
          const prevWp = positionAt(posMap, currentTimestep - dt)
          if (!prevWp) continue
          const alpha = (7 - dt) / 28          // 0.21 → 0.04
          ctx.globalAlpha = alpha
          ctx.beginPath()
          ctx.arc(cellCX(prevWp.col), cellCY(prevWp.row),
            radius * 0.55, 0, Math.PI * 2)
          ctx.fillStyle = color
          ctx.fill()
        }
        ctx.globalAlpha = 1

        // ── Current position (always clamp to last known waypoint) ──────
        const wp = positionAt(posMap, currentTimestep)
        if (!wp) continue

        const cx = cellCX(wp.col)
        const cy = cellCY(wp.row)
        const carrying = isCarryingAt(wps, currentTimestep)

        // Shadow glow
        ctx.shadowColor = color
        ctx.shadowBlur  = 12

        // Pod-carry outer ring (amber)
        if (carrying) {
          ctx.beginPath()
          ctx.arc(cx, cy, radius + 4, 0, Math.PI * 2)
          ctx.strokeStyle = '#fbbf24'
          ctx.lineWidth   = 2.5
          ctx.stroke()
        }

        // Body fill
        ctx.beginPath()
        ctx.arc(cx, cy, radius, 0, Math.PI * 2)
        ctx.fillStyle = color
        ctx.fill()

        // White border for contrast
        ctx.beginPath()
        ctx.arc(cx, cy, radius, 0, Math.PI * 2)
        ctx.strokeStyle = 'rgba(255,255,255,0.4)'
        ctx.lineWidth   = 1.5
        ctx.stroke()

        ctx.shadowBlur = 0

        // ── Robot label — full ID ("R1", "R2", …) in dark colour ───────
        const labelSize = Math.max(7, radius * 0.80)
        ctx.fillStyle    = '#0f172a'
        ctx.font         = `bold ${labelSize}px monospace`
        ctx.textAlign    = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillText(traj.robot_id, cx, cy + 0.5)

        // ── Action badges ───────────────────────────────────────────────
        const badgeSize = Math.max(6, radius * 0.55)
        const bx = cx + radius * 0.80
        const by = cy - radius * 0.80
        ctx.font = `bold ${badgeSize}px monospace`
        ctx.textAlign    = 'center'
        ctx.textBaseline = 'middle'

        if (wp.action === 'pickup_pod') {
          ctx.fillStyle = '#fbbf24'
          ctx.fillText('↑P', bx, by)
        } else if (wp.action === 'deliver_pod') {
          ctx.fillStyle = '#34d399'
          ctx.fillText('✓', bx, by)
        } else if (carrying) {
          ctx.fillStyle = '#fbbf24'
          ctx.fillText('▣', bx, by)
        }

        // ── WAIT ring: pulsing amber halo when robot is yielding ────────
        if (wp.action === 'wait') {
          // Animate pulse using currentTimestep as a phase signal
          const phase   = (currentTimestep % 4) / 4            // 0..1 sawtooth per 4 steps
          const outerR  = radius + 6 + phase * 5               // expands 6→11
          const opacity = 0.9 - phase * 0.6                    // fades 0.9→0.3

          ctx.globalAlpha = opacity
          ctx.beginPath()
          ctx.arc(cx, cy, outerR, 0, Math.PI * 2)
          ctx.strokeStyle = '#f59e0b'
          ctx.lineWidth   = 2.5
          ctx.setLineDash([4, 3])
          ctx.stroke()
          ctx.setLineDash([])
          ctx.globalAlpha = 1

          // "WAIT" label above the ring
          const wLabelSize = Math.max(6, radius * 0.55)
          ctx.fillStyle    = '#f59e0b'
          ctx.font         = `bold ${wLabelSize}px monospace`
          ctx.textAlign    = 'center'
          ctx.textBaseline = 'bottom'
          ctx.fillText('WAIT', cx, cy - outerR - 2)
          ctx.textBaseline = 'middle'
        }
      }
    }

    // ── Timestep watermark ────────────────────────────────────────────────
    if (result) {
      ctx.fillStyle    = 'rgba(148,163,184,0.45)'
      ctx.font         = `10px JetBrains Mono, monospace`
      ctx.textAlign    = 'right'
      ctx.textBaseline = 'bottom'
      ctx.fillText(`t = ${currentTimestep}`, W - pad * 0.6, H - pad * 0.6)
    }
  }, [request, result, positionLookup, currentTimestep])

  // ── Resize observer ─────────────────────────────────────────────────────────
  useEffect(() => {
    const container = containerRef.current
    const canvas    = canvasRef.current
    if (!container || !canvas) return

    const resize = () => {
      const dpr = window.devicePixelRatio || 1
      const { width, height } = container.getBoundingClientRect()
      canvas.width  = width  * dpr
      canvas.height = height * dpr
      const ctx = canvas.getContext('2d')
      ctx?.scale(dpr, dpr)
      canvas.style.width  = `${width}px`
      canvas.style.height = `${height}px`
      draw()
    }

    const ro = new ResizeObserver(resize)
    ro.observe(container)
    resize()
    return () => ro.disconnect()
  }, [draw])

  // ── Redraw on state change ──────────────────────────────────────────────────
  useEffect(() => { draw() }, [draw])

  // ── 60 FPS playback loop ────────────────────────────────────────────────────
  useEffect(() => {
    if (!isPlaying) {
      cancelAnimationFrame(animFrameRef.current)
      return
    }

    const msPerStep = 1000 / speed

    const tick = (now: number) => {
      if (now - lastTickRef.current >= msPerStep) {
        lastTickRef.current = now
        const { currentTimestep: t, maxTimestep: max } = useSimStore.getState()
        if (t >= max) { setPlaying(false); return }
        stepForward()
      }
      animFrameRef.current = requestAnimationFrame(tick)
    }

    lastTickRef.current = performance.now()
    animFrameRef.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(animFrameRef.current)
  }, [isPlaying, speed, stepForward, setPlaying])

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col h-full">
      <div className="panel-header">
        <span className="text-wh-green">◉</span> Warehouse Grid
        {result && (
          <span className={`ml-auto badge ${
            result.status === 'success'  ? 'badge-green'  :
            result.status === 'partial'  ? 'badge-yellow' : 'badge-red'
          }`}>
            {result.status.toUpperCase()}
          </span>
        )}
      </div>

      <div
        ref={containerRef}
        className="flex-1 relative cursor-crosshair overflow-hidden bg-wh-bg rounded-b-xl"
      >
        <canvas ref={canvasRef} className="absolute inset-0" />

        {/* Legend overlay */}
        <div className="absolute bottom-3 left-3 flex flex-col gap-1 text-xs pointer-events-none select-none">
          <div className="flex items-center gap-1.5">
            <div className="w-3 h-3 rounded-sm bg-blue-500/30 border-2 border-blue-500" />
            <span className="text-slate-400">Pick station</span>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="w-3 h-3 rounded-sm border border-green-500/70" style={{ borderStyle: 'dashed' }} />
            <span className="text-slate-400">Pod home</span>
          </div>
          <div className="flex items-center gap-1.5">
            <div className="w-5 h-0.5 bg-orange-400/80" />
            <span className="text-slate-400">Narrow aisle</span>
          </div>
          {result && (
            <div className="flex items-center gap-1.5">
              <div className="w-3 h-0.5 border-t-2 border-dashed border-sky-400/50" />
              <span className="text-slate-400">Route trace</span>
            </div>
          )}
        </div>

        {/* Per-robot colour key (top-right corner) */}
        {result && result.robot_trajectories.length > 0 && (
          <div className="absolute top-2 right-2 flex flex-col gap-1 text-xs pointer-events-none select-none">
            {result.robot_trajectories.map((traj, i) => (
              <div key={traj.robot_id} className="flex items-center gap-1.5">
                <div
                  className="w-3 h-3 rounded-full"
                  style={{ background: ROBOT_COLORS[i % ROBOT_COLORS.length] }}
                />
                <span className="text-slate-300 font-mono">{traj.robot_id}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
