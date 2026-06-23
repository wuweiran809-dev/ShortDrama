import { useCallback, useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { api, ProjectDetail as PD, Episode } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'
import { MetricChip } from '../components/MetricChip'
import { EpisodePlayer } from '../components/EpisodePlayer'
import { ShotCard } from '../components/ShotCard'
import { LoraPanel } from '../components/LoraPanel'
export default function ProjectDetail() {
  const { id } = useParams()
  const [d, setD] = useState<PD | null>(null)
  const [sel, setSel] = useState<number>(0)
  const load = useCallback(() => { api.project(Number(id)).then(setD).catch(() => {}) }, [id])
  useEffect(() => {
    load()
    let closed = false
    let pollTimer: ReturnType<typeof setInterval> | undefined
    const startPoll = () => { if (!pollTimer) pollTimer = setInterval(load, 8000) }
    let ws: WebSocket | undefined
    try {
      const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
      ws = new WebSocket(`${proto}//${location.host}/api/ws/project/${Number(id)}`)
      ws.onmessage = (e) => { try { setD(JSON.parse(e.data)) } catch { /* ignore */ } }
      ws.onerror = () => { if (!closed) startPoll() }
      ws.onclose = () => { if (!closed) startPoll() }
    } catch { startPoll() }
    return () => { closed = true; ws?.close(); if (pollTimer) clearInterval(pollTimer) }
  }, [load, id])
  const cancelQueue = async () => {
    if (!confirm('取消本项目所有排队中/生成中的镜头？已完成的不受影响，可避免浪费算力。')) return
    try {
      const r = await api.cancelProjectQueue(Number(id))
      alert(`已取消 ${r.canceled} 个排队任务`)
      load()
    } catch (e) { alert('取消失败：' + String(e)) }
  }
  if (!d) return <div className="p-8 text-sub">加载中…</div>
  const eps = d.episodes
  const cur: Episode | undefined = eps[sel]
  const epsDone = eps.filter(e => e.status === 'done').length
  const curShots = cur?.shot_stats ?? {}
  const curDone = curShots['succeeded'] ?? 0
  const curTotal = Object.values(curShots).reduce((a, b) => a + b, 0)
  const shots = cur?.shots ?? []
  return (
    <div className="max-w-4xl mx-auto px-5 py-8">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-medium">{d.project.name}</h1>
        <StatusBadge status={d.project.status} />
        <div className="ml-auto flex items-center gap-3 shrink-0">
          <button onClick={cancelQueue} className="text-sm text-sub hover:text-danger transition-colors">取消排队</button>
          <Link to="/gpu" className="text-sm text-brand hover:underline">实时生成日志 · 排队 →</Link>
        </div>
      </div>
      <p className="text-sub mt-1 mb-4">{d.project.logline ?? ''}</p>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
        <MetricChip label="集数" value={`${epsDone}/${eps.length}`} />
        <MetricChip label="本集分镜" value={`${curDone}/${curTotal}`} />
        <MetricChip label="状态" value={cur?.status ?? '-'} />
        <MetricChip label="配音" value={cur?.has_audio ? '已配' : '—'} />
      </div>
      <LoraPanel projectId={Number(id)} />
      <div className="flex gap-2 flex-wrap mb-5">{eps.map((e, i) => (
        <button key={e.id} onClick={() => setSel(i)} className={`text-sm px-3 py-1.5 rounded-lg border ${i === sel ? 'bg-ink text-bg border-ink' : 'border-line text-sub hover:text-ink'}`}>第 {e.episode_no} 集</button>
      ))}</div>
      {cur && <div className="grid md:grid-cols-2 gap-5">
        <div>{cur.video_path ? <EpisodePlayer ep={cur} /> : <div className="bg-surface border border-line rounded-xl p-8 text-center text-sub">本集尚未拼接完成<div className="text-xs mt-1">{cur.status}</div></div>}</div>
        <div className="space-y-2">
          {shots.length > 0
            ? shots.map(s => <ShotCard key={s.job_id} shot={s} onChanged={load} />)
            : shots.length === 0 && cur.n_shots
              ? Array.from({ length: cur.n_shots }).map((_, i) => (
                  <div key={i} className="flex gap-3 bg-surface border border-line rounded-xl p-2.5 animate-pulse">
                    <div className="w-16 h-28 rounded-lg bg-surface2 shrink-0" />
                    <div className="flex-1 space-y-2 py-1">
                      <div className="h-3 bg-surface2 rounded w-1/4" />
                      <div className="h-3 bg-surface2 rounded w-3/4" />
                    </div>
                  </div>
                ))
              : <div className="text-sub text-sm">分镜规划中…</div>
          }
        </div>
      </div>}
    </div>
  )
}
