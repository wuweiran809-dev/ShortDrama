import { useEffect, useRef, useState } from 'react'
import { api, Voice } from '../api/client'

export default function Voices() {
  const [voices, setVoices] = useState<Voice[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [playing, setPlaying] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const audioRef = useRef<HTMLAudioElement | null>(null)

  useEffect(() => {
    api.voices().then(setVoices).catch(e => setError(String(e))).finally(() => setLoading(false))
  }, [])

  const handlePreview = (id: string) => {
    if (!audioRef.current) return
    const audio = audioRef.current
    if (playing === id) {
      audio.pause()
      setPlaying(null)
      return
    }
    audio.src = api.voicePreviewUrl(id)
    audio.play().catch(() => {/* ignore autoplay block */})
    setPlaying(id)
  }

  const handleAudioEnded = () => setPlaying(null)

  if (loading) return <div className="p-8 text-sub">加载中…</div>
  if (error) return <div className="p-8 text-warn text-sm">{error}</div>

  const kw = q.trim().toLowerCase()
  const shown = kw ? voices.filter(v => v.name.toLowerCase().includes(kw) || v.id.toLowerCase().includes(kw)) : voices
  const male = shown.filter(v => v.gender === 'male')
  const female = shown.filter(v => v.gender === 'female')
  const neutral = shown.filter(v => v.gender !== 'male' && v.gender !== 'female')

  const VoiceRow = ({ v }: { v: Voice }) => {
    const isPlaying = playing === v.id
    return (
      <div className="flex items-center gap-3 bg-surface border border-line rounded-xl px-4 py-3">
        <div className={`w-8 h-8 rounded-full grid place-items-center text-sm font-bold shrink-0 ${
          v.gender === 'male' ? 'bg-info/15 text-info' : 'bg-brand/15 text-brand'
        }`}>
          {v.gender === 'male' ? '男' : v.gender === 'female' ? '女' : '中'}
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-sm text-ink font-medium">{v.name}</div>
          <div className="text-xs text-sub truncate">{v.id}</div>
        </div>
        <button
          onClick={() => handlePreview(v.id)}
          className={`shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
            isPlaying
              ? 'bg-brand/20 text-brand border border-brand/40'
              : 'bg-surface2 text-sub border border-line hover:border-brand hover:text-brand'
          }`}
        >
          {isPlaying ? '■ 停止' : '▶ 试听'}
        </button>
      </div>
    )
  }

  return (
    <div className="max-w-3xl mx-auto px-5 py-8">
      {/* hidden shared audio element */}
      <audio ref={audioRef} onEnded={handleAudioEnded} className="hidden" />

      <h1 className="text-2xl font-medium mb-1">配音库</h1>
      <p className="text-sub mb-4">{voices.length} 个真实音色（IndexTTS2 零样本克隆），按性别分组，可试听真人样本。</p>
      <input
        value={q}
        onChange={e => setQ(e.target.value)}
        placeholder="搜索音色编号或 ID…"
        className="w-full mb-6 bg-surface border border-line rounded-xl px-4 py-2.5 text-sm text-ink placeholder:text-sub focus:border-brand outline-none"
      />

      {voices.length === 0 && (
        <div className="text-center py-16 text-sub">
          <div className="text-3xl mb-3">🎙️</div>
          <div>暂无嗓音数据。</div>
        </div>
      )}

      {male.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs text-sub uppercase tracking-widest mb-3">
            男声 <span className="text-line">({male.length})</span>
          </h2>
          <div className="grid gap-2 sm:grid-cols-2">
            {male.map(v => <VoiceRow key={v.id} v={v} />)}
          </div>
        </section>
      )}
      {female.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs text-sub uppercase tracking-widest mb-3">
            女声 <span className="text-line">({female.length})</span>
          </h2>
          <div className="grid gap-2 sm:grid-cols-2">
            {female.map(v => <VoiceRow key={v.id} v={v} />)}
          </div>
        </section>
      )}
      {neutral.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs text-sub uppercase tracking-widest mb-3">
            中性 <span className="text-line">({neutral.length})</span>
          </h2>
          <div className="grid gap-2 sm:grid-cols-2">
            {neutral.map(v => <VoiceRow key={v.id} v={v} />)}
          </div>
        </section>
      )}
    </div>
  )
}
