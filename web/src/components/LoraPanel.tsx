import { useEffect, useRef, useState } from 'react'
import { api, Lora, Character } from '../api/client'
import { IconUpload, IconSparkles, IconX } from './icons'

function statusLabel(s: string) {
  return s === 'pending' ? '排队中' : s === 'training' ? '训练中' : s === 'uploading' ? '上传中' : s
}

export function LoraPanel({ projectId }: { projectId: number }) {
  const [loras, setLoras] = useState<Lora[]>([])
  const [busy, setBusy] = useState(false)
  const [chars, setChars] = useState<Character[]>([])
  const [picking, setPicking] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const load = () => api.loras(projectId).then(setLoras).catch(() => {})
  useEffect(() => { load() }, [projectId])

  const onFile = async (f: File) => {
    setBusy(true)
    try { await api.importLora(projectId, f); load() }
    catch (e) { alert('导入失败：' + String(e)) }
    finally { setBusy(false) }
  }

  // 训练要先选「给哪个角色」训 —— 一个剧本有多个人物
  const openTrain = async () => {
    if (picking) { setPicking(false); return }
    try {
      const cs = await api.characters(projectId)
      if (!cs.length) { alert('本项目还没有角色，无法训练角色 LoRA'); return }
      setChars(cs); setPicking(true)
    } catch (e) { alert('读取角色失败：' + String(e)) }
  }
  const trainChar = async (c: Character) => {
    setPicking(false); setBusy(true)
    try { await api.trainLora(projectId, c.name, c.id); load() }
    catch (e) { alert('训练排队失败：' + String(e)) }
    finally { setBusy(false) }
  }

  const del = async (id: number) => {
    if (!confirm('删除这个 LoRA？')) return
    try { await api.deleteLora(id); load() } catch (e) { alert(String(e)) }
  }

  return (
    <div className="rounded-2xl border border-line bg-surface p-5 mb-5">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <IconSparkles className="w-4 h-4 text-brand" />
          <h3 className="font-medium">LoRA · 角色风格模型</h3>
        </div>
        <div className="flex gap-2">
          <input ref={fileRef} type="file" accept=".safetensors,.pt,.ckpt" className="hidden"
            onChange={e => { const f = e.target.files?.[0]; if (f) onFile(f); e.currentTarget.value = '' }} />
          <button onClick={() => fileRef.current?.click()} disabled={busy}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-surface2 border border-line text-sub hover:text-ink hover:border-brand/50 disabled:opacity-50">
            <IconUpload className="w-3.5 h-3.5" /> 导入
          </button>
          <button onClick={openTrain} disabled={busy}
            className="inline-flex items-center px-3 py-1.5 rounded-lg text-xs bg-grad-brand text-white disabled:opacity-50">
            训练
          </button>
        </div>
      </div>

      {/* 选角色训练 */}
      {picking && (
        <div className="mb-3 rounded-xl border border-line bg-surface2 p-3">
          <div className="text-xs text-sub mb-2">选择要训练的角色（用该角色的定妆照/上传照作训练素材）：</div>
          <div className="flex flex-wrap gap-2">
            {chars.map(c => (
              <button key={c.id} onClick={() => trainChar(c)}
                className="inline-flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-surface border border-line hover:border-brand/50 text-sm">
                {c.photo_url
                  ? <img src={c.photo_url} className="w-6 h-6 rounded object-cover" alt="" />
                  : <span className="w-6 h-6 rounded bg-surface2 grid place-items-center text-[10px] text-sub">{c.name.slice(0, 1)}</span>}
                <span>{c.name}</span>
                {!c.photo_url && <span className="text-[10px] text-warn">无定妆照</span>}
              </button>
            ))}
          </div>
        </div>
      )}

      {loras.length === 0 ? (
        <div className="text-xs text-sub">还没有 LoRA。导入 .safetensors，或选一个角色训练，生成时锁定该角色形象。</div>
      ) : (
        <div className="space-y-2">
          {loras.map(l => (
            <div key={l.id} className="flex items-center gap-3 rounded-lg bg-surface2 border border-line px-3 py-2 text-sm">
              <span className="font-medium truncate flex-1">{l.name}</span>
              <span className={`text-[11px] px-1.5 py-0.5 rounded ${l.kind === 'train' ? 'bg-info/15 text-info' : 'bg-brand/15 text-brand'}`}>{l.kind === 'train' ? '训练' : '导入'}</span>
              <span className="text-[11px] text-sub tabular-nums">{l.status === 'ready' ? `${Math.round((l.size_bytes || 0) / 1048576)}MB` : statusLabel(l.status)}</span>
              {l.status === 'ready' && <a href={api.loraDownloadUrl(l.id)} className="text-xs text-brand hover:underline">下载</a>}
              <button onClick={() => del(l.id)} className="text-sub hover:text-danger" aria-label="删除"><IconX className="w-3.5 h-3.5" /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
