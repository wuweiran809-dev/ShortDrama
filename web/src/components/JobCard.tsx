// 专业模式作品库的单镜卡：缩略/状态/参数 + 下载/重试/续接(原片增长)/撤销。
// 视频「点击才加载播放」——避免一次性挂几百个 <video> 把页面卡死。
import { useState } from 'react'
import { Job, api } from '../api/client'
import { JobStatusBadge } from './JobStatusBadge'
import { Spinner } from './ui'
import { IconDownload, IconRetry, IconImage, IconPlay } from './icons'

// 业务侧 edge-tts 音色(续接段配音用)
const VOICES = [
  { id: 'zh-CN-YunjianNeural', name: '旁白·云健(男)' },
  { id: 'zh-CN-YunxiNeural', name: '云希(男)' },
  { id: 'zh-CN-YunyangNeural', name: '云扬(男)' },
  { id: 'zh-CN-XiaoxiaoNeural', name: '晓晓(女)' },
  { id: 'zh-CN-XiaoyiNeural', name: '晓伊(女)' },
]

export function JobCard({ job, onRetry, onChanged }: { job: Job; onRetry: (id: number) => void; onChanged?: () => void }) {
  const [play, setPlay] = useState(false)
  const [showForm, setShowForm] = useState(false)
  const [cont, setCont] = useState('')
  const [line, setLine] = useState('')
  const [voice, setVoice] = useState(VOICES[0].id)
  const [busy, setBusy] = useState(false)
  const [suggesting, setSuggesting] = useState(false)
  const done = job.status === 'succeeded' && job.result_path
  // 续接是原子替换、路径不变，用 updated_at 破浏览器缓存
  const url = done ? api.media(job.result_path!) + (job.updated_at ? `?v=${encodeURIComponent(job.updated_at)}` : '') : null

  const submitAppend = async () => {
    if (!cont.trim() || busy) return
    setBusy(true)
    try {
      await api.appendJob(job.id, { prompt: cont.trim(), dialogue: line.trim() || undefined, voice: line.trim() ? voice : undefined })
      setShowForm(false); setCont(''); setLine('')
      onChanged?.()
    } catch (e) { alert('续接失败：' + String(e)) }
    finally { setBusy(false) }
  }
  const undo = async () => {
    if (busy) return
    setBusy(true)
    try { await api.undoAppend(job.id); onChanged?.() }
    catch (e) { alert('撤销失败：' + String(e)) }
    finally { setBusy(false) }
  }
  const suggest = async () => {
    if (suggesting) return
    setSuggesting(true)
    try { const r = await api.suggestPrompt(job.id); if (r.prompt) setCont(r.prompt) }
    catch (e) { alert('AI 建议失败：' + String(e)) }
    finally { setSuggesting(false) }
  }

  const pill = 'inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-surface2 text-sub border border-line hover:text-ink hover:border-brand/50 transition-colors'

  return (
    <div className="bg-surface border border-line rounded-xl overflow-hidden">
      <div className="relative aspect-[9/16] bg-surface2 grid place-items-center">
        {done ? (
          play ? (
            <video src={url!} autoPlay controls className="w-full h-full object-cover" />
          ) : (
            <button onClick={() => setPlay(true)} className="group w-full h-full grid place-items-center">
              <span className="w-11 h-11 rounded-full bg-bg/60 grid place-items-center text-ink group-hover:bg-brand/80 transition-colors">
                <IconPlay className="w-5 h-5" />
              </span>
            </button>
          )
        ) : job.status === 'failed' ? (
          <div className="text-danger/70"><IconImage className="w-8 h-8" /></div>
        ) : (
          <Spinner className="w-6 h-6" />
        )}
        <div className="absolute top-2 left-2 pointer-events-none"><JobStatusBadge status={job.status} /></div>
        <span className="absolute top-2 right-2 text-[11px] px-1.5 py-0.5 rounded bg-bg/70 text-sub uppercase pointer-events-none">{job.mode}</span>
        {job.appending && (
          <div className="absolute inset-x-0 bottom-0 bg-bg/75 text-[11px] text-ink py-1 text-center">续接生成中…</div>
        )}
      </div>
      <div className="p-3">
        <div className="text-xs text-ink line-clamp-2 leading-snug min-h-[2rem]">{job.prompt || '—'}</div>
        <div className="flex items-center gap-3 mt-2 text-[11px] text-sub tabular-nums">
          <span>{job.width}×{job.height}</span>
          <span>{job.steps}步</span>
          <span>seed {job.seed}</span>
        </div>
        {job.status === 'failed' && job.error_msg && (
          <div className="text-[11px] text-danger mt-1.5 line-clamp-2">{job.error_msg}</div>
        )}
        <div className="flex flex-wrap gap-2 mt-3">
          {done && (
            <a href={url!} download className={pill}><IconDownload className="w-3.5 h-3.5" /> 下载</a>
          )}
          {done && !job.appending && (
            <button onClick={() => setShowForm(v => !v)} className={pill}>续接</button>
          )}
          {done && job.can_undo && (
            <button onClick={undo} disabled={busy} className={`${pill} disabled:opacity-50`}>撤销续接</button>
          )}
          {job.status === 'failed' && (
            <button onClick={() => onRetry(job.id)} className={`flex-1 ${pill}`}><IconRetry className="w-3.5 h-3.5" /> 重试</button>
          )}
        </div>
        {showForm && done && (
          <div className="mt-2 space-y-2">
            <button onClick={suggest} disabled={suggesting}
              className="text-xs text-brand hover:underline disabled:opacity-50">
              {suggesting ? '✨ AI 看末帧思考中…' : '✨ 让 AI 看末帧帮想续接'}
            </button>
            <textarea rows={2} value={cont} onChange={e => setCont(e.target.value)}
              placeholder="续接的新内容(运镜/动作/剧情)，会从本片末帧接着生成"
              className="w-full rounded-lg bg-surface2 border border-line px-2 py-1.5 text-xs text-ink placeholder:text-sub focus:border-brand/50 outline-none resize-none" />
            <input value={line} onChange={e => setLine(e.target.value)}
              placeholder="台词(可选，自动配音)"
              className="w-full rounded-lg bg-surface2 border border-line px-2 py-1.5 text-xs text-ink placeholder:text-sub focus:border-brand/50 outline-none" />
            {line.trim() && (
              <select value={voice} onChange={e => setVoice(e.target.value)}
                className="w-full rounded-lg bg-surface2 border border-line px-2 py-1.5 text-xs text-ink outline-none">
                {VOICES.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
              </select>
            )}
            <div className="flex gap-2">
              <button onClick={submitAppend} disabled={!cont.trim() || busy}
                className="flex-1 px-3 py-1.5 rounded-lg text-xs bg-brand text-white disabled:opacity-50">
                {busy ? '提交中…' : '生成续接'}
              </button>
              <button onClick={() => { setShowForm(false); setCont('') }}
                className="px-3 py-1.5 rounded-lg text-xs bg-surface2 text-sub border border-line">取消</button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
