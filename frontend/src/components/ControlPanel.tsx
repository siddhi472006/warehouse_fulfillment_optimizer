import { useEffect, useState } from 'react'
import { optimizerApi } from '../api/optimizerApi'
import { useSimStore } from '../store/simulationStore'
import type { Preset, FulfillmentRequest, OrderSchema } from '../types/api'

// ─── All available SKU slugs ──────────────────────────────────────────────────
const ALL_SKUS = ['SKU-A', 'SKU-B', 'SKU-C', 'SKU-D', 'SKU-E', 'SKU-F', 'SKU-G', 'SKU-H']

// ─── Icons (inline SVG to avoid icon lib dep) ────────────────────────────────
const PlayIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
    <path d="M8 5v14l11-7z" />
  </svg>
)
const PauseIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
    <path d="M6 19h4V5H6zm8-14v14h4V5z" />
  </svg>
)
const StepFwdIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
    <path d="M6 18l8.5-6L6 6v12zm2-8.14L11.03 12 8 14.14V9.86zM16 6h2v12h-2z" />
  </svg>
)
const StepBwdIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
    <path d="M6 6h2v12H6zm3.5 6 8.5 6V6z" />
  </svg>
)
const ResetIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor" className="w-3.5 h-3.5">
    <path d="M12 5V1L7 6l5 5V7c3.31 0 6 2.69 6 6s-2.69 6-6 6-6-2.69-6-6H4c0 4.42 3.58 8 8 8s8-3.58 8-8-3.58-8-8-8z" />
  </svg>
)

// ─────────────────────────────────────────────────────────────────────────────

export default function ControlPanel() {
  const [presets, setPresets] = useState<Preset[]>([])
  const [loadingPresets, setLoadingPresets] = useState(true)

  const {
    selectedPresetId, setPresetId,
    request, setRequest,
    isLoading, setLoading, setError, setResult,
    currentTimestep, maxTimestep, isPlaying,
    setTimestep, stepForward, stepBack, setPlaying, setSpeed, speed,
    result, reset,
  } = useSimStore()

  // Load presets on mount
  useEffect(() => {
    optimizerApi.presets()
      .then(r => { setPresets(r.data.presets); setLoadingPresets(false) })
      .catch(() => setLoadingPresets(false))
  }, [])

  // Auto-select first preset
  useEffect(() => {
    if (presets.length > 0 && !selectedPresetId) {
      const p = presets[0]
      setPresetId(p.id)
      setRequest(p.request)
    }
  }, [presets])

  const handlePresetChange = (id: string) => {
    const p = presets.find(x => x.id === id)
    if (!p) return
    setPresetId(id)
    setRequest(p.request)
    reset()
  }

  const handleRun = async () => {
    const req = effectiveRequest()
    if (!req) return
    setLoading(true)
    setError(null)
    try {
      const { data } = await optimizerApi.optimize(req)
      setResult(data)
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } }; message?: string })
        ?.response?.data?.detail ?? (e as { message?: string })?.message ?? 'Unknown error'
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setLoading(false)
    }
  }

  const selectedPreset = presets.find(p => p.id === selectedPresetId)

  // ── Custom order builder state ───────────────────────────────────────────
  const [selectedSkus, setSelectedSkus] = useState<Set<string>>(new Set())
  const [customPriority, setCustomPriority] = useState<1 | 2 | 3>(1)
  const [customOrders, setCustomOrders] = useState<OrderSchema[]>([])
  const [useCustomOrders, setUseCustomOrders] = useState(false)

  const toggleSku = (sku: string) => {
    setSelectedSkus(prev => {
      const next = new Set(prev)
      next.has(sku) ? next.delete(sku) : next.add(sku)
      return next
    })
  }

  const addCustomOrder = () => {
    if (selectedSkus.size === 0) return
    const nextId = `C${customOrders.length + 1}`
    const order: OrderSchema = {
      order_id: nextId,
      items: [...selectedSkus],
      priority: customPriority,
      deadline_seconds: 300,
    }
    setCustomOrders(prev => [...prev, order])
    setSelectedSkus(new Set())
    setUseCustomOrders(true)
  }

  const clearCustomOrders = () => {
    setCustomOrders([])
    setUseCustomOrders(false)
  }

  // Build the effective request (custom orders override preset orders when active)
  const effectiveRequest = (): FulfillmentRequest | null => {
    if (!request) return null
    if (!useCustomOrders || customOrders.length === 0) return request
    return { ...request, orders: customOrders }
  }

  return (
    <div className="flex flex-col h-full overflow-y-auto">
      {/* ── Header ──────────────────────────────────────────────────────── */}
      <div className="panel-header">
        <span className="text-wh-accent">◈</span> Control Panel
      </div>

      <div className="flex flex-col gap-3 p-3 flex-1">

        {/* ── Preset selector ─────────────────────────────────────────── */}
        <section>
          <label className="block text-xs text-slate-400 mb-1">Demo Preset</label>
          {loadingPresets ? (
            <div className="text-xs text-slate-500 italic">Loading presets…</div>
          ) : (
            <select
              value={selectedPresetId ?? ''}
              onChange={e => handlePresetChange(e.target.value)}
            >
              {presets.map(p => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          )}
          {selectedPreset && (
            <p className="text-xs text-slate-500 mt-1 leading-relaxed">
              {selectedPreset.description}
            </p>
          )}
        </section>

        {/* ── Grid summary ─────────────────────────────────────────────── */}
        {request && (
          <section className="metric-card text-xs space-y-1">
            <div className="text-slate-400 font-semibold mb-1">Grid</div>
            <div className="flex justify-between">
              <span className="text-slate-400">Size</span>
              <span className="text-slate-200">{request.grid.rows}×{request.grid.cols}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Obstacles</span>
              <span className="text-slate-200">{request.grid.obstacles.length}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Narrow aisles</span>
              <span className="text-wh-orange">{request.grid.narrow_aisles.length}</span>
            </div>
          </section>
        )}

        {/* ── Order queue ───────────────────────────────────────────────── */}
        {request && request.orders.length > 0 && (
          <section>
            <div className="text-xs text-slate-400 font-semibold mb-1.5">
              Orders ({request.orders.length})
            </div>
            <div className="space-y-1 max-h-32 overflow-y-auto pr-1">
              {request.orders.map(o => (
                <div key={o.order_id}
                  className="metric-card flex items-start gap-2 text-xs py-1.5">
                  <span className={`badge shrink-0 ${
                    o.priority === 1 ? 'badge-red' :
                    o.priority === 2 ? 'badge-yellow' : 'badge-blue'
                  }`}>
                    P{o.priority}
                  </span>
                  <div className="min-w-0">
                    <div className="text-slate-200 font-semibold">{o.order_id}</div>
                    <div className="text-slate-500 truncate">{o.items.join(', ')}</div>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* ── Custom Order Builder ──────────────────────────────────────── */}
        {request && (
          <section className="border border-wh-border rounded-lg p-2.5 space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-xs text-slate-300 font-semibold">+ Custom Order</div>
              {useCustomOrders && (
                <span className="text-xs badge badge-yellow">custom active</span>
              )}
            </div>

            {/* SKU toggle pills */}
            <div className="flex flex-wrap gap-1">
              {ALL_SKUS.map(sku => (
                <button
                  key={sku}
                  onClick={() => toggleSku(sku)}
                  className={`px-2 py-0.5 rounded-full text-xs font-mono transition-colors border ${
                    selectedSkus.has(sku)
                      ? 'bg-wh-accent border-wh-accent text-slate-900 font-bold'
                      : 'border-wh-border text-slate-400 hover:border-slate-500 hover:text-slate-200'
                  }`}
                >
                  {sku}
                </button>
              ))}
            </div>

            {/* Priority selector */}
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-400 shrink-0">Priority</span>
              {([1, 2, 3] as const).map(p => (
                <button
                  key={p}
                  onClick={() => setCustomPriority(p)}
                  className={`flex-1 py-0.5 rounded text-xs transition-colors ${
                    customPriority === p
                      ? p === 1 ? 'bg-red-700 text-white font-bold'
                        : p === 2 ? 'bg-yellow-700 text-white font-bold'
                        : 'bg-sky-700 text-white font-bold'
                      : 'bg-wh-border text-slate-300 hover:bg-slate-600'
                  }`}
                >
                  P{p}
                </button>
              ))}
            </div>

            {/* Action buttons */}
            <div className="flex gap-1.5">
              <button
                onClick={addCustomOrder}
                disabled={selectedSkus.size === 0}
                className="flex-1 py-1 rounded text-xs bg-wh-accent text-slate-900 font-semibold
                           disabled:opacity-30 disabled:cursor-not-allowed hover:brightness-110 transition"
              >
                Add Order
              </button>
              <button
                onClick={clearCustomOrders}
                disabled={customOrders.length === 0}
                className="flex-1 py-1 rounded text-xs bg-wh-border text-slate-300 font-semibold
                           disabled:opacity-30 disabled:cursor-not-allowed hover:bg-slate-600 transition"
              >
                Clear
              </button>
            </div>

            {/* Custom order queue preview */}
            {customOrders.length > 0 && (
              <div className="space-y-1 max-h-24 overflow-y-auto">
                {customOrders.map(o => (
                  <div key={o.order_id} className="metric-card flex items-center gap-2 text-xs py-1">
                    <span className={`badge shrink-0 ${
                      o.priority === 1 ? 'badge-red' :
                      o.priority === 2 ? 'badge-yellow' : 'badge-blue'
                    }`}>P{o.priority}</span>
                    <span className="text-slate-200 font-semibold shrink-0">{o.order_id}</span>
                    <span className="text-slate-500 truncate">{o.items.join(', ')}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* ── Set Cover metrics (after run) ─────────────────────────────── */}        {result && (
          <section>
            <div className="text-xs text-slate-400 font-semibold mb-1.5">
              Stage 1 — Set Cover
            </div>
            <div className="metric-card text-xs space-y-1">
              <div className="flex justify-between">
                <span className="text-slate-400">Pods selected</span>
                <span className="text-wh-green font-semibold">
                  {result.pipeline_stages.stage1_set_cover.selected_pod_ids.length}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Items covered</span>
                <span className="text-slate-200">
                  {result.pipeline_stages.stage1_set_cover.total_items_covered}/
                  {result.pipeline_stages.stage1_set_cover.universe_size}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">H(|U|) bound</span>
                <span className="text-wh-yellow">
                  {result.pipeline_stages.stage1_set_cover.harmonic_bound.toFixed(3)}
                </span>
              </div>
              {result.pipeline_stages.stage1_set_cover.uncovered_items.length > 0 && (
                <div className="text-wh-red text-xs mt-1">
                  ⚠ Uncovered: {result.pipeline_stages.stage1_set_cover.uncovered_items.join(', ')}
                </div>
              )}
            </div>
          </section>
        )}

        {/* ── Run button ─────────────────────────────────────────────────── */}
        <button
          className="btn-primary w-full mt-auto"
          onClick={handleRun}
          disabled={isLoading || !request}
        >
          {isLoading ? (
            <span className="flex items-center justify-center gap-2">
              <svg className="w-3 h-3 animate-spin" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" strokeOpacity="0.3"/>
                <path d="M12 2a10 10 0 0 1 10 10" stroke="currentColor" strokeWidth="4" strokeLinecap="round"/>
              </svg>
              Solving…
            </span>
          ) : '▶ Run Optimizer'}
        </button>

        {/* ── VCR timeline controls ─────────────────────────────────────── */}
        {result && maxTimestep > 0 && (
          <section className="border-t border-wh-border pt-3 space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-xs text-slate-400 font-semibold">Playback</div>
              <div className="text-xs text-wh-accent font-mono">
                t = {currentTimestep} / {maxTimestep}
              </div>
            </div>

            {/* scrubber */}
            <input
              type="range" min={0} max={maxTimestep}
              value={currentTimestep}
              onChange={e => setTimestep(Number(e.target.value))}
              className="w-full"
            />

            {/* VCR buttons */}
            <div className="flex items-center gap-1.5 justify-center">
              <button className="vcr-btn" onClick={stepBack} title="Step back">
                <StepBwdIcon />
              </button>
              <button
                className="vcr-btn"
                onClick={() => setPlaying(!isPlaying)}
                title={isPlaying ? 'Pause' : 'Play'}
              >
                {isPlaying ? <PauseIcon /> : <PlayIcon />}
              </button>
              <button className="vcr-btn" onClick={stepForward} title="Step forward">
                <StepFwdIcon />
              </button>
              <button
                className="vcr-btn ml-2 text-slate-500 hover:text-slate-200"
                onClick={reset}
                title="Reset"
              >
                <ResetIcon />
              </button>
            </div>

            {/* Speed selector */}
            <div className="flex items-center gap-2 text-xs">
              <span className="text-slate-400 shrink-0">Speed</span>
              <div className="flex gap-1 flex-1">
                {[0.5, 1, 2, 4].map(s => (
                  <button
                    key={s}
                    onClick={() => setSpeed(s)}
                    className={`flex-1 py-1 rounded text-xs transition-colors ${
                      speed === s
                        ? 'bg-wh-accent text-slate-900 font-bold'
                        : 'bg-wh-border text-slate-300 hover:bg-slate-600'
                    }`}
                  >
                    {s}×
                  </button>
                ))}
              </div>
            </div>
          </section>
        )}
      </div>
    </div>
  )
}
