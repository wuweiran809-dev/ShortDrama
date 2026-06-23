import { useEffect, useRef, useState } from 'react'
import { api, WorkerSnap, GpuWorker, ActivityEvent } from '../api/client'

function fmtAge(s?: number | null) {
  if (s == null) return '—'
  if (s < 60) return `${Math.round(s)}秒`
  if (s < 3600) return `${Math.round(s / 60)}分`
  return `${Math.round(s / 3600)}小时`
}

function workerState(w: GpuWorker): { label: string; color: string } {
  if (w.current_job_id) return { label: '渲染中', color: 'text-brand' }
  if (w.age_sec == null || w.age_sec > 1800) return { label: '离线', color: 'text-sub' }
  return { label: '在线', color: 'text-ok' }
}

function Bar({ pct, label }: { pct: number; label: string }) {
  const p = Math.max(0, Math.min(100, Math.round(pct)))
  return (
    <div>
      <div className="flex justify-between text-[11px] text-sub mb-1"><span>{label}</span><span className="tabular-nums">{p}%</span></div>
      <div className="h-1.5 rounded-full bg-surface2 overflow-hidden"><div className="h-full bg-grad-brand" style={{ width: p + '%' }} /></div>
    </div>
  )
}

function evMeta(s: string) {
  if (s === 'succeeded' || s === 'merged') return { icon: '✓', cls: 'text-ok' }
  if (s === 'failed') return { icon: '✗', cls: 'text-danger' }
  if (s === 'running' || s === 'leased') return { icon: '▶', cls: 'text-warn' }
  if (s === 'blocked') return { icon: '⏸', cls: 'text-sub' }
  return { icon: '·', cls: 'text-sub' }
}
function evLabel(e: ActivityEvent) {
  if (e.is_portrait) return '定妆照'
  if (e.project_name) return `${e.project_name}${e.episode_no ? ` 第${e.episode_no}集` : ''}${e.shot_no != null ? ` 镜${String(e.shot_no).padStart(2, '0')}` : ''}`
  return `任务 #${e.id}`
}

export default function GpuMonitor() {
  const [snap, setSnap] = useState<WorkerSnap | null>(null)
  const [live, setLive] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    let closed = false
    let pollTimer: ReturnType<typeof setInterval> | undefined
    const startPoll = () => {
      if (pollTimer) return
      const f = () => api.monitorWorkers().then(setSnap).catch(() => {})
      f(); pollTimer = setInterval(f, 4000)
    }
    try {
      const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
      const ws = new WebSocket(`${proto}//${location.host}/api/ws/workers`)
      wsRef.current = ws
      ws.onmessage = (e) => { try { setSnap(JSON.parse(e.data)); setLive(true) } catch { /* ignore */ } }
      ws.onerror = () => { if (!closed) startPoll() }
      ws.onclose = () => { if (!closed) { setLive(false); startPoll() } }
    } catch { startPoll() }
    return () => { closed = true; wsRef.current?.close(); if (pollTimer) clearInterval(pollTimer) }
  }, [])

  const workers = snap?.workers ?? []
  const q = snap?.queue ?? {}
  const recent = snap?.recent ?? []
  const breakdown = snap?.queue_breakdown ?? []

  // 健康判断：看“最近是否有出片”，而不是单看心跳(渲染期间心跳本就会变旧)
  const lastSucc = recent.find(e => e.status === 'succeeded' || e.status === 'merged')
  const rendering = workers.filter(w => w.current_job_id)
  const a = lastSucc?.age_sec ?? null
  let health: { txt: string; cls: string }
  if (rendering.length > 0 && (a == null || a < 1200)) health = { txt: `引擎运行中 · ${rendering.length} 台在渲染${a != null ? ` · 最近出片 ${fmtAge(a)}前` : ''}`, cls: 'border-ok/40 text-ok' }
  else if (a != null && a < 1200) health = { txt: `运行中 · 最近出片 ${fmtAge(a)}前`, cls: 'border-ok/40 text-ok' }
  else if (a != null && a < 3600) health = { txt: `偏慢 · 最近出片已 ${fmtAge(a)}前`, cls: 'border-warn/40 text-warn' }
  else health = { txt: '⚠ 可能卡住或算力全部离线 · 长时间无出片', cls: 'border-danger/40 text-danger' }

  return (
    <div className="max-w-5xl mx-auto px-6 py-8">
      <div className="flex items-center gap-2 mb-1">
        <h1 className="text-2xl font-semibold tracking-tight">算力监控 · 实时日志</h1>
        <span className={`text-[11px] px-2 py-0.5 rounded-full border ${live ? 'border-ok/40 text-ok' : 'border-line text-sub'}`}>{live ? '● 实时推送' : '○ 轮询'}</span>
      </div>
      <p className="text-sub mb-4">待生成 {q.pending ?? 0} · 生成中 {(q.running ?? 0) + (q.leased ?? 0)}</p>

      <div className={`rounded-xl border ${health.cls} bg-surface px-4 py-2.5 mb-5 text-sm font-medium`}>{health.txt}</div>

      {/* 节点卡片 */}
      {workers.length > 0 && (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
          {workers.map(w => {
            const st = workerState(w)
            const vram = (w.vram_used != null && w.vram_total) ? (w.vram_used / w.vram_total) * 100 : null
            return (
              <div key={w.worker_id} className="rounded-2xl border border-line bg-surface p-5 card-lift">
                <div className="flex items-center justify-between mb-1">
                  <span className="font-medium truncate">{w.name || w.worker_id}</span>
                  <span className={`text-xs shrink-0 ${st.color}`}>● {st.label}</span>
                </div>
                <div className="text-xs text-sub mb-4 truncate">{w.gpu_model || '—'}{w.current_job_id ? ` · 任务 #${w.current_job_id}` : ''}</div>
                {w.gpu_util != null ? (
                  <div className="space-y-3">
                    <Bar pct={w.gpu_util} label="GPU 利用率" />
                    {vram != null && <Bar pct={vram} label={`显存 ${Math.round(w.vram_used! / 1024)}/${Math.round(w.vram_total! / 1024)} GB`} />}
                    {w.gpu_temp != null && <div className="text-[11px] text-sub">温度 {Math.round(w.gpu_temp)}℃</div>}
                  </div>
                ) : (
                  <div className="text-[11px] text-sub">显卡指标未上报</div>
                )}
                <div className="text-[11px] text-sub mt-4">心跳 {fmtAge(w.age_sec)}前</div>
              </div>
            )
          })}
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-6">
        {/* 实时生成动态(日志) */}
        <div>
          <h2 className="font-medium mb-2">实时生成动态</h2>
          <div className="rounded-2xl border border-line bg-surface divide-y divide-line max-h-[420px] overflow-auto no-scrollbar">
            {recent.length === 0 ? <div className="p-4 text-sm text-sub">暂无动态</div> : recent.map(e => {
              const m = evMeta(e.status)
              return (
                <div key={`${e.id}-${e.status}`} className="flex items-start gap-2 px-3 py-2 text-sm">
                  <span className={`${m.cls} shrink-0`}>{m.icon}</span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate">{evLabel(e)}</div>
                    {e.status === 'failed' && e.error_msg && <div className="text-[11px] text-danger truncate">失败：{e.error_msg}</div>}
                  </div>
                  <span className="text-[11px] text-sub shrink-0 tabular-nums">{fmtAge(e.age_sec)}前</span>
                </div>
              )
            })}
          </div>
        </div>

        {/* 排队明细：前面排的是谁的 */}
        <div>
          <h2 className="font-medium mb-2">排队明细 · 谁在前面</h2>
          <div className="rounded-2xl border border-line bg-surface divide-y divide-line max-h-[420px] overflow-auto no-scrollbar">
            {breakdown.length === 0 ? <div className="p-4 text-sm text-sub">队列为空</div> : breakdown.map((g, i) => (
              <div key={i} className="flex items-center gap-3 px-3 py-2 text-sm">
                <span className="text-[11px] text-sub shrink-0 w-6 tabular-nums">{i + 1}</span>
                <span className="truncate flex-1">{g.name}</span>
                <span className="text-[11px] text-sub shrink-0">{g.count} 镜 · 第 {g.first_pos} 位起</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
