import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, Job } from '../api/client'
import { IconSparkles, IconPlay } from '../components/icons'

type Result = { type: string; project_id?: number; job_id?: number; title?: string; n_episodes?: number; skipped?: string }
type Msg = { role: 'user' | 'assistant'; content: string; results?: Result[] }

const HINTS = ['做一部 4 集的重生豪门爽剧', '来个古风甜宠，王爷和小医女', '生成一个雨夜追逐的镜头']
const GREETING: Msg = { role: 'assistant', content: '我是你的 AI 导演 🎬 想做什么短剧？一句话告诉我题材和想法，我直接帮你开拍。' }

// 对话里的实时成片卡（轮询任务状态 → 可播放 + 续接/重渲快捷指令）
function AgentClipCard({ jobId, onAct }: { jobId: number; onAct: (text: string) => void }) {
  const [job, setJob] = useState<Job | null>(null)
  const [play, setPlay] = useState(false)
  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout>
    const tick = async () => {
      try {
        const j = await api.job(jobId)
        if (!alive) return
        setJob(j)
        if (j.status !== 'succeeded' && j.status !== 'failed') timer = setTimeout(tick, 5000)
      } catch { if (alive) timer = setTimeout(tick, 8000) }
    }
    tick()
    return () => { alive = false; clearTimeout(timer) }
  }, [jobId])
  const done = job?.status === 'succeeded' && !!job?.result_path
  const url = done ? api.media(job!.result_path!) + (job!.updated_at ? `?v=${encodeURIComponent(job!.updated_at)}` : '') : null
  return (
    <div className="rounded-xl bg-surface2 border border-line overflow-hidden w-40">
      <div className="relative aspect-[9/16] bg-bg grid place-items-center">
        {done ? (
          play ? <video src={url!} autoPlay controls className="w-full h-full object-cover" />
            : <button onClick={() => setPlay(true)} className="w-full h-full grid place-items-center text-ink/80 hover:text-brand"><IconPlay className="w-7 h-7" /></button>
        ) : job?.status === 'failed' ? <span className="text-xs text-danger">生成失败</span>
          : <span className="text-xs text-sub animate-pulse">{job ? '生成中…' : '排队中…'}</span>}
      </div>
      <div className="p-1.5 flex gap-1">
        <button onClick={() => onAct(`续接 #${jobId}：`)} disabled={!done} className="flex-1 text-[11px] px-1.5 py-1 rounded bg-surface border border-line text-sub hover:text-ink disabled:opacity-40">续接</button>
        <button onClick={() => onAct(`重新生成 #${jobId}`)} disabled={!done} className="flex-1 text-[11px] px-1.5 py-1 rounded bg-surface border border-line text-sub hover:text-ink disabled:opacity-40">重渲</button>
      </div>
    </div>
  )
}

export default function ChatCreate() {
  const [msgs, setMsgs] = useState<Msg[]>([GREETING])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, busy])
  useEffect(() => {
    api.agentHistory().then(h => {
      if (h && h.length) setMsgs(h.map(x => ({ role: x.role === 'user' ? 'user' : 'assistant', content: x.content, results: x.results })))
    }).catch(() => {})
  }, [])

  const newChat = async () => {
    try { await api.agentClearHistory() } catch { /* ignore */ }
    setMsgs([GREETING]); setInput('')
  }

  const send = async (text?: string) => {
    const t = (text ?? input).trim()
    if (!t || busy) return
    const next: Msg[] = [...msgs, { role: 'user', content: t }]
    setMsgs(next); setInput(''); setBusy(true)
    let gotReply = false
    try {
      const resp = await fetch('/api/agent/stream', {
        method: 'POST', credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: next.map(m => ({ role: m.role, content: m.content })) }),
      })
      if (!resp.ok || !resp.body) throw new Error('HTTP ' + resp.status)
      const reader = resp.body.getReader()
      const dec = new TextDecoder()
      let buf = ''
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        const parts = buf.split('\n\n')
        buf = parts.pop() ?? ''
        for (const part of parts) {
          let ev = '', data = ''
          for (const line of part.split('\n')) {
            if (line.startsWith('event:')) ev = line.slice(6).trim()
            else if (line.startsWith('data:')) data += line.slice(5).trim()
          }
          if (ev === 'reply' && data) {
            try {
              const d = JSON.parse(data)
              setMsgs(m => [...m, { role: 'assistant', content: d.reply || '（已处理）', results: d.results }])
              gotReply = true
            } catch { /* ignore */ }
          }
        }
      }
    } catch (e) {
      setMsgs(m => [...m, { role: 'assistant', content: '出错了：' + String(e) }])
      gotReply = true
    } finally { setBusy(false) }
    if (!gotReply) setMsgs(m => [...m, { role: 'assistant', content: '（无回复）' }])
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-6 flex flex-col" style={{ minHeight: 'calc(100vh - 56px)' }}>
      <div className="flex items-center gap-2 mb-5">
        <div className="w-8 h-8 rounded-xl bg-grad-brand text-white grid place-items-center"><IconSparkles className="w-4 h-4" /></div>
        <h1 className="text-lg font-medium">对话创作 · AI 导演</h1>
        <span className="text-[11px] text-sub px-2 py-0.5 rounded-full border border-line">Codex 大脑</span>
        <button onClick={newChat} className="ml-auto text-sm text-sub hover:text-ink">新对话</button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto pb-4">
        {msgs.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${m.role === 'user' ? 'bg-brand text-white' : 'glass border border-line text-ink'}`}>
              <div className="whitespace-pre-wrap">{m.content}</div>
              {m.results && m.results.length > 0 && (
                <div className="mt-2.5 space-y-2">
                  {m.results.filter(r => r.type === 'series').map((r, j) => (
                    <Link key={'s' + j} to={`/projects/${r.project_id}`} className="flex items-center gap-2 rounded-lg bg-surface2 border border-line px-3 py-2 hover:border-brand/50 transition-colors">
                      <IconSparkles className="w-4 h-4 text-brand" />
                      <span>已开拍剧集{r.n_episodes ? `（${r.n_episodes} 集）` : ''} · 去看进度 →</span>
                    </Link>
                  ))}
                  {m.results.some(r => r.job_id && !r.skipped) && (
                    <div className="flex flex-wrap gap-2">
                      {m.results.filter(r => r.job_id && !r.skipped).map((r, j) => (
                        <AgentClipCard key={'c' + j} jobId={r.job_id!} onAct={setInput} />
                      ))}
                    </div>
                  )}
                  {m.results.filter(r => r.skipped).map((r, j) => (
                    <div key={'k' + j} className="text-xs text-sub">#{r.job_id}：{r.skipped}</div>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        {busy && (
          <div className="flex justify-start">
            <div className="glass border border-line rounded-2xl px-4 py-2.5 text-sm text-sub">AI 导演思考中…（约 20-40 秒）</div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {msgs.length <= 1 && (
        <div className="flex flex-wrap gap-2 mb-3">
          {HINTS.map(h => (
            <button key={h} onClick={() => send(h)} className="px-3 py-1.5 rounded-lg text-xs border border-line text-sub hover:text-ink hover:border-brand/40 transition-colors">{h}</button>
          ))}
        </div>
      )}

      <div className="glass border border-line rounded-2xl p-2 flex gap-2 sticky bottom-3">
        <textarea rows={1} value={input} onChange={e => setInput(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }}
          placeholder="说一句你想做的短剧…（Enter 发送）"
          className="flex-1 bg-transparent text-sm text-ink placeholder:text-sub outline-none resize-none py-2 px-2" />
        <button onClick={() => send()} disabled={busy || !input.trim()}
          className="shrink-0 px-4 rounded-xl bg-grad-brand text-white text-sm font-medium disabled:opacity-50">发送</button>
      </div>
    </div>
  )
}
