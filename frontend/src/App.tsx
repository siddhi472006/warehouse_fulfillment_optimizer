import { useSimStore } from './store/simulationStore'
import ControlPanel from './components/ControlPanel'
import Visualizer   from './components/Visualizer'
import MetricsPanel from './components/MetricsPanel'

export default function App() {
  const request = useSimStore(s => s.request)

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-wh-bg">

      {/* ── Top bar ──────────────────────────────────────────────────────── */}
      <header className="shrink-0 flex items-center gap-3 px-4 py-2.5 border-b border-wh-border bg-wh-panel">
        <div className="flex items-center gap-2">
          <span className="text-wh-accent text-lg">⬡</span>
          <span className="text-sm font-semibold text-slate-100">
            Warehouse Fulfillment Optimizer
          </span>
        </div>
        <span className="text-xs text-slate-500 hidden sm:block">
          Graph-Based Multi-Agent · Course 26B16CS320
        </span>
        <div className="ml-auto flex items-center gap-2 text-xs text-slate-500">
          <span className="hidden md:block">Stage:</span>
          {['Set Cover', 'Hungarian', 'DSATUR', 'ST-Dijkstra'].map((s, i) => (
            <span key={s} className={`badge ${
              ['badge-blue', 'badge-blue', 'badge-blue', 'badge-blue'][i]
            } hidden md:inline-flex`}>
              {i + 1}. {s}
            </span>
          ))}
        </div>
      </header>

      {/* ── 3-panel layout ───────────────────────────────────────────────── */}
      <div className="flex flex-1 gap-2 p-2 overflow-hidden min-h-0">

        {/* Left panel — control */}
        <aside className="w-64 shrink-0 panel flex flex-col overflow-hidden">
          <ControlPanel />
        </aside>

        {/* Centre panel — canvas */}
        <main className="flex-1 panel flex flex-col overflow-hidden min-w-0">
          <Visualizer request={request} />
        </main>

        {/* Right panel — metrics */}
        <aside className="w-72 shrink-0 panel flex flex-col overflow-hidden">
          <MetricsPanel />
        </aside>

      </div>
    </div>
  )
}
