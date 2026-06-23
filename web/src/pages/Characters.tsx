import { useEffect, useRef, useState } from 'react'
import { api, Character, Voice, Project } from '../api/client'
import { Select, Field, TextInput, Button, EmptyState } from '../components/ui'
import { IconUsers, IconUpload, IconX } from '../components/icons'

const GLABEL: Record<string, string> = { male: '男', female: '女', narrator: '旁白', neutral: '中' }

function CharacterCard({ char, voices, onChange, onDelete }: {
  char: Character; voices: Voice[]; onChange: (c: Character) => void; onDelete: (id: number) => void
}) {
  const [saving, setSaving] = useState(false)
  const [uploading, setUploading] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const filtered = voices.filter(v => v.gender === char.gender || v.gender === 'neutral')

  const changeVoice = async (voice: string) => {
    setSaving(true)
    try { await api.patchCharacter(char.id, { voice }); onChange({ ...char, voice }) }
    finally { setSaving(false) }
  }
  const uploadPhoto = async (file: File) => {
    setUploading(true)
    try { const r = await api.uploadCharacterPhoto(char.id, file); onChange({ ...char, photo_url: r.photo_url, ref_asset_id: r.ref_asset_id }) }
    finally { setUploading(false) }
  }
  const del = async () => {
    if (!window.confirm(`确认删除角色「${char.name}」？`)) return
    try { await api.deleteCharacter(char.id); onDelete(char.id) } catch { /* ignore */ }
  }

  return (
    <div className="bg-surface border border-line rounded-xl overflow-hidden">
      <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
        onChange={e => { const f = e.target.files?.[0]; if (f) uploadPhoto(f) }} />
      {/* 定妆照 */}
      <button onClick={() => fileRef.current?.click()} className="group relative block w-full aspect-[3/4] bg-surface2">
        {char.photo_url
          ? <img src={char.photo_url} alt={char.name} className="w-full h-full object-cover" />
          : <div className="w-full h-full grid place-items-center text-brand text-4xl font-bold">{char.name[0]}</div>}
        <div className="absolute inset-0 bg-bg/0 group-hover:bg-bg/55 transition-colors grid place-items-center opacity-0 group-hover:opacity-100">
          <span className="inline-flex items-center gap-1.5 text-xs text-ink">
            {uploading ? '上传中…' : <><IconUpload className="w-4 h-4" /> {char.photo_url ? '更换照片' : '上传照片'}</>}
          </span>
        </div>
      </button>
      {/* 信息 */}
      <div className="p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <span className="font-medium text-ink truncate">{char.name}</span>
          <span className={`text-[10px] px-1.5 py-0.5 rounded-full border shrink-0 ${char.gender === 'male' ? 'border-info text-info' : 'border-brand text-brand'}`}>{GLABEL[char.gender] ?? char.gender}</span>
        </div>
        <Select value={char.voice} onChange={e => changeVoice(e.target.value)} disabled={saving} className="text-xs">
          {!filtered.some(v => v.id === char.voice) && <option value={char.voice}>{char.voice}</option>}
          {filtered.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
        </Select>
        <button onClick={del} className="text-xs text-sub hover:text-danger inline-flex items-center gap-1"><IconX className="w-3 h-3" /> 删除</button>
      </div>
    </div>
  )
}

function AddCharacter({ projectId, gender0, onAdded }: { projectId: number; gender0: string; onAdded: (c: Character) => void }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(''); const [gender, setGender] = useState(gender0); const [busy, setBusy] = useState(false)
  const submit = async () => {
    if (!name.trim()) return
    setBusy(true)
    try { const c = await api.addCharacter(projectId, { name: name.trim(), gender }); onAdded(c); setName(''); setOpen(false) }
    finally { setBusy(false) }
  }
  if (!open) return (
    <button onClick={() => setOpen(true)} className="aspect-[3/4] w-full border border-dashed border-line rounded-xl grid place-items-center text-sm text-sub hover:border-brand hover:text-brand transition-colors">+ 新增角色</button>
  )
  return (
    <div className="bg-surface border border-brand/40 rounded-xl p-3 space-y-2">
      <Field label="名字"><TextInput value={name} onChange={e => setName(e.target.value)} placeholder="例：林晓雪" /></Field>
      <Field label="性别">
        <Select value={gender} onChange={e => setGender(e.target.value)}>
          <option value="female">女</option><option value="male">男</option><option value="narrator">旁白/其他</option>
        </Select>
      </Field>
      <div className="flex gap-2">
        <Button onClick={submit} loading={busy} disabled={!name.trim()} className="flex-1">创建</Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>取消</Button>
      </div>
    </div>
  )
}

export default function Characters() {
  const [projects, setProjects] = useState<Project[]>([])
  const [pid, setPid] = useState<number | null>(null)
  const [chars, setChars] = useState<Character[]>([])
  const [voices, setVoices] = useState<Voice[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([api.projects(), api.voices()]).then(([ps, vs]) => {
      setProjects(ps); setVoices(vs)
      if (ps.length) setPid(ps[0].id)
    }).finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    if (pid == null) { setChars([]); return }
    api.characters(pid).then(setChars).catch(() => setChars([]))
  }, [pid])

  const upd = (c: Character) => setChars(cs => cs.map(x => x.id === c.id ? c : x))
  const del = (id: number) => setChars(cs => cs.filter(x => x.id !== id))
  const add = (c: Character) => setChars(cs => [...cs, c])

  if (loading) return <div className="max-w-6xl mx-auto px-6 py-10 text-sub">加载中…</div>

  const groups: [string, Character[]][] = [
    ['男性角色', chars.filter(c => c.gender === 'male')],
    ['女性角色', chars.filter(c => c.gender === 'female')],
    ['其他', chars.filter(c => c.gender !== 'male' && c.gender !== 'female')],
  ]

  return (
    <div className="max-w-6xl mx-auto px-6 py-10">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight mb-1">角色库</h1>
          <p className="text-sub">固定角色形象 + 专属嗓音，跨集一致。点照片可上传/更换定妆照。</p>
        </div>
        <div className="w-64">
          <Field label="选择剧集">
            <Select value={pid ?? ''} onChange={e => setPid(Number(e.target.value))}>
              {projects.length === 0 && <option value="">暂无剧集</option>}
              {projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </Field>
        </div>
      </div>

      {projects.length === 0 ? (
        <div className="bg-surface border border-line rounded-xl"><EmptyState icon={<IconUsers className="w-8 h-8" />} title="还没有剧集" hint="去创作一部短剧，角色会自动出现在这里。" /></div>
      ) : (
        groups.filter(([, list]) => list.length > 0 || true).map(([title, list]) => (
          (list.length > 0) && (
            <section key={title} className="mb-8">
              <h2 className="text-xs text-sub uppercase tracking-widest mb-3">{title} <span className="text-line">({list.length})</span></h2>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                {list.map(c => <CharacterCard key={c.id} char={c} voices={voices} onChange={upd} onDelete={del} />)}
              </div>
            </section>
          )
        ))
      )}

      {pid != null && (
        <div className="mt-2 max-w-[200px]">
          <AddCharacter projectId={pid} gender0="female" onAdded={add} />
        </div>
      )}
    </div>
  )
}
