import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, Project, SeriesIn } from '../api/client'
import { GenreTemplatePicker, Tpl } from '../components/GenreTemplatePicker'
import { ProjectCard } from '../components/ProjectCard'
import { Field, TextArea, TextInput, Button } from '../components/ui'
import { IconFilm } from '../components/icons'

export default function TemplateStudio() {
  const nav = useNavigate()
  const [f, setF] = useState<SeriesIn>({ idea: '', name: '', genre: '都市爽剧/重生逆袭', n_episodes: 4, shots_per_ep: 36, width: 480, height: 832, shot_seconds: 5, steps: 20 })
  const [recent, setRecent] = useState<Project[]>([])
  const [busy, setBusy] = useState(false)
  const [params] = useSearchParams()
  useEffect(() => { api.projects().then(ps => setRecent(ps.slice(0, 4))).catch(() => {}) }, [])
  useEffect(() => {
    const idea = params.get('idea'); const genre = params.get('genre')
    if (idea || genre) setF(prev => ({ ...prev, ...(idea ? { idea } : {}), ...(genre ? { genre } : {}) }))
  }, [params])
  const pick = (t: Tpl) => setF({ ...f, idea: t.idea, genre: t.genre })
  const set = (k: keyof SeriesIn, v: string | number) => setF({ ...f, [k]: v })
  const submit = async () => {
    if (!f.idea.trim()) return
    setBusy(true)
    try { const r = await api.createSeries(f); nav(`/projects/${r.id}`) } finally { setBusy(false) }
  }

  return (
    <div className="max-w-3xl mx-auto px-6 py-10">
      <div className="flex items-center gap-3 mb-1">
        <div className="w-9 h-9 rounded-xl bg-gold/15 text-gold grid place-items-center"><IconFilm className="w-5 h-5" /></div>
        <h1 className="text-2xl font-semibold tracking-tight">模板模式 · 一键成片</h1>
      </div>
      <p className="text-sub mb-6">一句话想法 → AI 写剧本+分镜 → 自动逐镜生成、整集拼接 + 真人克隆配音。</p>

      <div className="bg-surface2 border border-line rounded-2xl p-6 shadow-card">
        <div className="text-xs text-sub uppercase tracking-wide mb-2">题材模板（点一下套用）</div>
        <GenreTemplatePicker onPick={pick} />

        <div className="mt-5">
          <Field label="剧情想法">
            <TextArea rows={4} placeholder="例：重生归来的豪门弃女手撕渣男贱女、商战逆袭打脸全场"
              value={f.idea} onChange={e => set('idea', e.target.value)} />
          </Field>
        </div>

        <div className="mt-4">
          <Field label="剧集名称（可选，留空则用 AI 生成的标题）">
            <TextInput placeholder="例：豪门弃女归来" value={f.name ?? ''} onChange={e => set('name', e.target.value)} />
          </Field>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4">
          <Field label="类型"><TextInput value={f.genre} onChange={e => set('genre', e.target.value)} /></Field>
          <Field label="集数"><TextInput type="number" value={f.n_episodes} onChange={e => set('n_episodes', +e.target.value)} /></Field>
          <Field label="每集镜头"><TextInput type="number" value={f.shots_per_ep} onChange={e => set('shots_per_ep', +e.target.value)} /></Field>
          <Field label="单镜秒"><TextInput type="number" value={f.shot_seconds} onChange={e => set('shot_seconds', +e.target.value)} /></Field>
        </div>

        <Button className="mt-5" onClick={submit} loading={busy} disabled={!f.idea.trim()}>生成整部</Button>
      </div>

      {recent.length > 0 && (
        <>
          <h2 className="text-lg font-medium mt-10 mb-4">最近剧集</h2>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">{recent.map(p => <ProjectCard key={p.id} p={p} />)}</div>
        </>
      )}
    </div>
  )
}
