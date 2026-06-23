import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, AdaptMeta } from '../api/client'
import { Field, TextArea, TextInput, Select, Button } from '../components/ui'
import { ImageDropzone } from '../components/ImageDropzone'
import { IconWand, IconX } from '../components/icons'

type Row = { id: number; file: File; preview: string; name: string; gender: string; desc: string }
let _uid = 1

export default function AdaptCreate() {
  const nav = useNavigate()
  const [rows, setRows] = useState<Row[]>([])
  const [meta, setMeta] = useState<AdaptMeta>({ idea: '', name: '', genre: '都市情感', n_episodes: 4, shots_per_ep: 36, width: 480, height: 832, shot_seconds: 5, steps: 20 })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const addFile = (file: File) => {
    if (rows.length >= 8) return
    setRows(r => [...r, { id: _uid++, file, preview: URL.createObjectURL(file), name: '', gender: 'female', desc: '' }])
  }
  const update = (id: number, patch: Partial<Row>) => setRows(r => r.map(x => x.id === id ? { ...x, ...patch } : x))
  const remove = (id: number) => setRows(r => r.filter(x => x.id !== id))
  const setMetaK = (k: keyof AdaptMeta, v: string | number) => setMeta(m => ({ ...m, [k]: v }))

  const valid = rows.length >= 1 && rows.every(r => r.name.trim()) && !!meta.idea.trim()

  const submit = async () => {
    setErr(null)
    if (rows.length === 0) { setErr('请至少上传 1 张角色图'); return }
    if (rows.some(r => !r.name.trim())) { setErr('每张图都要填角色名'); return }
    if (new Set(rows.map(r => r.name.trim())).size !== rows.length) { setErr('角色名不能重复'); return }
    if (!meta.idea.trim()) { setErr('请填写改编想法'); return }
    setBusy(true)
    try {
      const chars = rows.map(r => ({ name: r.name.trim(), gender: r.gender, desc: r.desc.trim(), file: r.file }))
      const res = await api.createAdaptation(chars, meta)
      nav(`/projects/${res.id}`)
    } catch (e) { setErr(String(e)); setBusy(false) }
  }

  return (
    <div className="max-w-3xl mx-auto px-6 py-10">
      <div className="flex items-center gap-3 mb-1">
        <div className="w-9 h-9 rounded-xl bg-info/15 text-info grid place-items-center"><IconWand className="w-5 h-5" /></div>
        <h1 className="text-2xl font-semibold tracking-tight">改编模式 · 图片改编</h1>
      </div>
      <p className="text-sub mb-6">上传角色/参考图并标注角色，AI 会用这些形象生成一部全新短剧（对话镜直接用你的图做参考，不再 AI 定妆）。</p>

      <div className="bg-surface2 border border-line rounded-2xl p-6 shadow-card space-y-5">
        {/* 角色图 */}
        <div>
          <div className="flex items-baseline justify-between mb-2">
            <span className="text-xs text-sub uppercase tracking-wide">角色形象（1–8 张）</span>
            <span className="text-xs text-sub tabular-nums">{rows.length}/8</span>
          </div>

          {rows.length > 0 && (
            <div className="grid sm:grid-cols-2 gap-3 mb-3">
              {rows.map(r => (
                <div key={r.id} className="flex gap-3 bg-surface border border-line rounded-xl p-3">
                  <div className="relative w-16 shrink-0">
                    <img src={r.preview} alt="" className="w-16 h-24 object-cover rounded-lg" />
                    <button onClick={() => remove(r.id)} className="absolute -top-1.5 -right-1.5 w-5 h-5 grid place-items-center rounded-full bg-bg border border-line text-sub hover:text-danger">
                      <IconX className="w-3 h-3" />
                    </button>
                  </div>
                  <div className="flex-1 min-w-0 space-y-2">
                    <TextInput placeholder="角色名（必填）" value={r.name} onChange={e => update(r.id, { name: e.target.value })} />
                    <Select value={r.gender} onChange={e => update(r.id, { gender: e.target.value })}>
                      <option value="female">女</option>
                      <option value="male">男</option>
                      <option value="narrator">旁白/其他</option>
                    </Select>
                    <TextInput placeholder="形象描述（可选）" value={r.desc} onChange={e => update(r.id, { desc: e.target.value })} />
                  </div>
                </div>
              ))}
            </div>
          )}

          {rows.length < 8 && <ImageDropzone onFile={addFile} hint="添加角色图 · PNG / JPG / WEBP" />}
        </div>

        <Field label="改编想法">
          <TextArea rows={3} placeholder="例：让这两位主角谈一场重生复仇的豪门虐恋" value={meta.idea} onChange={e => setMetaK('idea', e.target.value)} />
        </Field>

        <Field label="剧集名称（可选，留空则用 AI 生成的标题）">
          <TextInput placeholder="例：双生复仇" value={meta.name ?? ''} onChange={e => setMetaK('name', e.target.value)} />
        </Field>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <Field label="类型"><TextInput value={meta.genre} onChange={e => setMetaK('genre', e.target.value)} /></Field>
          <Field label="集数"><TextInput type="number" value={meta.n_episodes} onChange={e => setMetaK('n_episodes', +e.target.value)} /></Field>
          <Field label="每集镜头"><TextInput type="number" value={meta.shots_per_ep} onChange={e => setMetaK('shots_per_ep', +e.target.value)} /></Field>
          <Field label="单镜秒"><TextInput type="number" value={meta.shot_seconds} onChange={e => setMetaK('shot_seconds', +e.target.value)} /></Field>
        </div>

        {err && <div className="text-sm text-danger">{err}</div>}
        <Button onClick={submit} loading={busy} disabled={!valid} className="w-full">生成改编剧集</Button>
      </div>
    </div>
  )
}
