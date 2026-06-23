import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { IconSparkles } from '../components/icons'

type Result = { type: string; project_id?: number; job_id?: number; title?: string; n_episodes?: number }
type Msg = { role: 'user' | 'assistant'; content: string; results?: Result[] }

const HINTS = ['做一部 4 集的重生豪门爽剧', '来个古风甜宠，王爷和小医女', '生成一个雨夜追逐的镜头']

export default function ChatCreate() {
  const [msgs, setMsgs] = useState<Msg[]>([{ role: 'assistant', content: '我是你的 AI 导演 🎬 想做什么短剧？一句话告诉我题材和想法，我直接帮你开拍。' }])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs, busy])

  const send = async (text?: string) => {
    const t = (text ?? input).trim()
    if (!t || busy) return
    const next: Msg[] = [...msgs, { role: 'user', content: t }]
    setMsgs(next); setInput(''); setBusy(true)
    try {
      const r = await api.agentChat(next.map(m => ({ role: m.role, content: m.content })))
      setMsgs(m => [...m, { role: 'assistant', content: r.reply || '（已处理）', results: r.results }])
    } catch (e) {
      setMsgs(m => [...m, { role: 'assistant', content: '出错了：' + String(e) }])
    } finally { setBusy(false) }
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-6 flex flex-col" style={{ minHeight: 'calc(100vh - 56px)' }}>
      <div className="flex items-center gap-2 mb-5">
        <div className="w-8 h-8 rounded-xl bg-grad-brand text-white grid place-items-center"><IconSparkles className="w-4 h-4" /></div>
        <h1 className="text-lg font-medium">对话创作 · AI 导演</h1>
        <span className="text-[11px] text-sub px-2 py-0.5 rounded-full border border-line">Codex 大脑</span>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto pb-4">
        {msgs.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[82%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${m.role === 'user' ? 'bg-brand text-white' : 'glass border border-line text-ink'}`}>
              <div className="whitespace-pre-wrap">{m.content}</div>
              {m.results && m.results.length > 0 && (
                <div className="mt-2.5 space-y-1.5">
                  {m.results.map((r, j) => r.type === 'series' ? (
                    <Link key={j} to={`/projects/${r.project_id}`} className="flex items-center gap-2 rounded-lg bg-surface2 border border-line px-3 py-2 hover:border-brand/50 transition-colors">
                      <IconSparkles className="w-4 h-4 text-brand" />
                      <span>已开拍剧集{r.n_episodes ? `（${r.n_episodes} 集）` : ''} · 去看进度 →</span>
                    </Link>
                  ) : (
                    <Link key={j} to="/projects" className="flex items-center gap-2 rounded-lg bg-surface2 border border-line px-3 py-2 hover:border-brand/50 transition-colors">
                      <IconSparkles className="w-4 h-4 text-brand" />
                      <span>单镜已提交 · 去作品库查看 →</span>
                    </Link>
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
