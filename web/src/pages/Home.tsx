import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, Project, SeriesIn } from '../api/client'
import { GenreTemplatePicker, Tpl } from '../components/GenreTemplatePicker'
import { ProjectCard } from '../components/ProjectCard'
export default function Home() {
  const nav = useNavigate()
  const [f, setF] = useState<SeriesIn>({ idea: '', genre: '都市爽剧/重生逆袭', n_episodes: 4, shots_per_ep: 36, width: 480, height: 832, shot_seconds: 5, steps: 20 })
  const [recent, setRecent] = useState<Project[]>([])
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.projects().then(ps => setRecent(ps.slice(0, 4))).catch(() => {}) }, [])
  const pick = (t: Tpl) => setF({ ...f, idea: t.idea, genre: t.genre })
  const set = (k: keyof SeriesIn, v: string | number) => setF({ ...f, [k]: v })
  const submit = async () => { if (!f.idea.trim()) return; setBusy(true)
    try { const r = await api.createSeries(f); nav(`/projects/${r.id}`) } finally { setBusy(false) } }
  return (
    <div className="max-w-3xl mx-auto px-5 py-8">
      <h1 className="text-2xl font-medium mb-1">一句话生成整部短剧</h1>
      <p className="text-sub mb-5">输入想法 → AI 写剧本+分镜 → 自动逐镜生成、整集拼接+配音</p>
      <div className="bg-surface border border-line rounded-xl p-5">
        <div className="text-sm text-sub mb-2">题材模板（点一下套用）</div>
        <GenreTemplatePicker onPick={pick} />
        <textarea className="w-full mt-4 p-3 rounded-lg bg-surface2 border border-line outline-none focus:border-brand min-h-24" placeholder="例：重生归来的豪门弃女手撕渣男贱女、商战逆袭打脸全场" value={f.idea} onChange={e => set('idea', e.target.value)} />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 text-sm">
          <label className="text-sub">类型<input className="mt-1 w-full px-2 h-9 rounded-lg bg-surface2 border border-line" value={f.genre} onChange={e => set('genre', e.target.value)} /></label>
          <label className="text-sub">集数<input type="number" className="mt-1 w-full px-2 h-9 rounded-lg bg-surface2 border border-line" value={f.n_episodes} onChange={e => set('n_episodes', +e.target.value)} /></label>
          <label className="text-sub">每集镜头<input type="number" className="mt-1 w-full px-2 h-9 rounded-lg bg-surface2 border border-line" value={f.shots_per_ep} onChange={e => set('shots_per_ep', +e.target.value)} /></label>
          <label className="text-sub">单镜秒<input type="number" className="mt-1 w-full px-2 h-9 rounded-lg bg-surface2 border border-line" value={f.shot_seconds} onChange={e => set('shot_seconds', +e.target.value)} /></label>
        </div>
        <button disabled={busy} onClick={submit} className="mt-4 px-5 h-10 rounded-lg bg-brand text-white disabled:opacity-50">{busy ? '提交中…' : '生成整部'}</button>
      </div>
      {recent.length > 0 && <>
        <h2 className="text-lg font-medium mt-8 mb-3">最近剧集</h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">{recent.map(p => <ProjectCard key={p.id} p={p} />)}</div>
      </>}
    </div>
  )
}
