import { useSimStore } from '../store/simulationStore'

function StatRow({ label, value, accent }: { label: string; value: string | number; accent?: string }) {
  return (
    <div className="flex justify-between items-baseline text-xs py-0.5">
      <span className="text-slate-400">{label}</span>
      <span className={`font-mono font-semibold ${accent ?? 'text-slate-200'}`}>{value}</span>
    </div>
  )
}

function StagePill({ stage, label, ms }: { stage: number; label: string; ms: number }) {
  const colors = ['text-sky-400', 'text-violet-400', 'text-emerald-400', 'text-amber-400']
  return (
    <div className="metric-card flex items-center gap-2 text-xs">
      <span className={`font-bold shrink-0 ${colors[stage - 1]}`}>S{stage}</span>
      <span className="text-slate-400 flex-1 truncate">{label}</span>
      <span className="font-mono text-slate-300 shrink-0">{ms.toFixed(1)} ms</span>
    </div>
  )
}

export default function MetricsPanel() {
  const { result, error } = useSimStore()

  if (error) {
    return (
      <div className="flex flex-col h-full">
        <div className="panel-header">
          <span className="text-wh-red">⚠</span> Error
        </div>
        <div className="p-3 text-xs text-wh-red break-words font-mono">
          {error}
        </div>
      </div>
    )
  }

  if (!result) {
    return (
      <div className="flex flex-col h-full">
        <div className="panel-header">
          <span className="text-slate-500">◈</span> Graph Metrics
        </div>
        <div className="flex-1 flex items-center justify-center text-xs text-slate-600 italic">
          Run the optimizer to see metrics
        </div>
      </div>
    )
  }

  const { pipeline_stages: ps, metrics: m, robot_trajectories: rt } = result

  const statusColor =
    result.status === 'success'   ? 'badge-green' :
    result.status === 'partial'   ? 'badge-yellow' : 'badge-red'

  return (
    <div className="flex flex-col h-full overflow-y-auto">
      <div className="panel-header">
        <span className="text-wh-accent">◈</span> Graph Metrics
        <span className={`ml-auto badge ${statusColor}`}>{result.status.toUpperCase()}</span>
      </div>

      <div className="flex flex-col gap-3 p-3">

        {/* ── Collision invariant badge ─────────────────────────────────── */}
        <div className={`metric-card flex items-center gap-2 ${
          m.collision_checks_passed ? 'border-green-700' : 'border-red-700'
        }`}>
          <span className={`text-xl ${m.collision_checks_passed ? 'text-wh-green' : 'text-wh-red'}`}>
            {m.collision_checks_passed ? '✓' : '✗'}
          </span>
          <div>
            <div className="text-xs font-semibold text-slate-200">
              {m.collision_checks_passed ? 'Collision-Free' : 'Collision Detected!'}
            </div>
            <div className="text-xs text-slate-500">
              {m.collision_checks_passed
                ? 'All invariants satisfied'
                : m.collision_violations.slice(0, 2).join('; ')
              }
            </div>
          </div>
        </div>

        {/* ── Collisions Avoided counter ────────────────────────────────── */}
        <div className="metric-card flex items-center gap-3 border-amber-700/60 bg-amber-950/20">
          <span className="text-2xl shrink-0">⚡</span>
          <div className="flex-1">
            <div className="text-xs text-slate-400">Collisions Avoided</div>
            <div className="text-xl font-bold font-mono text-amber-400">
              {m.collisions_avoided}
            </div>
            <div className="text-xs text-slate-500">
              WAIT actions issued by Space-Time Dijkstra to resolve reservation conflicts
            </div>
          </div>
        </div>

        {/* ── Summary metrics ───────────────────────────────────────────── */}
        <section className="metric-card space-y-0.5">
          <div className="text-xs text-slate-400 font-semibold mb-1.5">Summary</div>
          <StatRow label="Orders fulfilled" value={`${m.orders_fulfilled} / ${m.orders_total}`} accent="text-wh-green" />
          <StatRow label="Pods selected"    value={m.pods_selected} />
          <StatRow label="Makespan"         value={`${m.makespan_seconds.toFixed(2)} s`} accent="text-wh-accent" />
          <StatRow label="Total travel"     value={`${m.total_travel_distance} cells`} />
          <StatRow label="Solve time"       value={`${m.solve_time_ms.toFixed(1)} ms`} />
        </section>

        {/* ── Coloring metrics ──────────────────────────────────────────── */}
        <section className="metric-card space-y-0.5">
          <div className="text-xs text-slate-400 font-semibold mb-1.5">Stage 3 — Conflict Coloring</div>
          <StatRow label="Chromatic number χ(G_C)" value={ps.stage3_coloring.chromatic_number_used} accent="text-wh-orange" />
          <StatRow label="Conflict edges"           value={ps.stage3_coloring.conflict_edges.length} />
          <StatRow label="Heuristic"                value={ps.stage3_coloring.heuristic_used} />
          {ps.stage3_coloring.time_slot_groups.map(g => (
            <div key={g.time_slot} className="flex justify-between text-xs">
              <span className="text-slate-400">Slot {g.time_slot}</span>
              <span className="text-slate-300 font-mono">[{g.pod_ids.join(', ')}]</span>
            </div>
          ))}
        </section>

        {/* ── Assignment cost ───────────────────────────────────────────── */}
        <section className="metric-card space-y-0.5">
          <div className="text-xs text-slate-400 font-semibold mb-1.5">Stage 2 — Hungarian Assignment</div>
          <StatRow label="Total travel cost" value={ps.stage2_hungarian.total_travel_cost.toFixed(2)} accent="text-violet-400" />
          {ps.stage2_hungarian.assignment.map(a => (
            <div key={a.pod_id} className="flex justify-between text-xs">
              <span className="text-slate-400">{a.pod_id} → {a.station_id}</span>
              <span className="text-slate-300 font-mono">{a.travel_distance.toFixed(1)}</span>
            </div>
          ))}
        </section>

        {/* ── Robot trajectory summary ──────────────────────────────────── */}
        <section>
          <div className="text-xs text-slate-400 font-semibold mb-1.5">
            Robot Trajectories ({rt.length})
          </div>
          <div className="space-y-1">
            {rt.map(traj => (
              <div key={traj.robot_id} className="metric-card text-xs">
                <div className="flex justify-between">
                  <span className="font-semibold text-slate-200">{traj.robot_id}</span>
                  <span className="text-wh-accent font-mono">{traj.completion_time.toFixed(1)} s</span>
                </div>
                <div className="text-slate-500 text-xs mt-0.5">
                  {traj.pod_id} → {traj.station_id} · {traj.total_steps} steps
                </div>
              </div>
            ))}
          </div>
          {ps.stage4_routing.robots_failed.length > 0 && (
            <div className="text-wh-red text-xs mt-1">
              ⚠ Failed: {ps.stage4_routing.robots_failed.join(', ')}
            </div>
          )}
        </section>

        {/* ── Stage timing breakdown ────────────────────────────────────── */}
        <section>
          <div className="text-xs text-slate-400 font-semibold mb-1.5">Stage Timing</div>
          <div className="space-y-1">
            <StagePill stage={1} label="Greedy Set Cover"   ms={m.stage_times_ms.stage1} />
            <StagePill stage={2} label="Hungarian Assign."  ms={m.stage_times_ms.stage2} />
            <StagePill stage={3} label="Conflict Coloring"  ms={m.stage_times_ms.stage3} />
            <StagePill stage={4} label="Space-Time Dijkstra" ms={m.stage_times_ms.stage4} />
          </div>
        </section>

      </div>
    </div>
  )
}
