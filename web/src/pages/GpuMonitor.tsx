import { useEffect, useRef, useState } from 'react'
import { api, WorkerSnap, GpuWorker } from '../api/client'

function workerState(w: GpuWorker): { label: string; color: string } {
  if (w.age_sec == null || w.age_sec > 30) return { label: '离线', color: 'text-sub' }
  if (w.status === 'busy' || w.current_job_id) return { label: '忙碌', color: 'text-brand' }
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
  return (
    <div className="max-w-5xl mx-auto px-6 py-8">
      <div className="flex items-center gap-2 mb-1">
        <h1 className="text-2xl font-semibold tracking-tight">GPU 算力监控</h1>
        <span className={`text-[11px] px-2 py-0.5 rounded-full border ${live ? 'border-ok/40 text-ok' : 'border-line text-sub'}`}>{live ? '● 实时推送' : '○ 轮询'}</span>
      </div>
      <p className="text-sub mb-6">算力节点实时状态(WebSocket) · 队列待生成 {q.pending ?? 0} · 生成中 {(q.running ?? 0) + (q.leased ?? 0)}</p>

      {workers.length === 0 ? (
        <div className="text-sub">暂无算力节点上线（或连接中…）。</div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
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
                  <div className="text-[11px] text-sub">显卡指标未上报<div className="opacity-70">（更新 worker 后显示利用率/显存）</div></div>
                )}
                <div className="text-[11px] text-sub mt-4">心跳 {w.age_sec != null ? `${Math.round(w.age_sec)}s 前` : '—'}</div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
