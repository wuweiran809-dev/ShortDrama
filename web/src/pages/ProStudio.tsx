import { useEffect, useRef, useState } from 'react'
import { api, Job, JobMode, Preset } from '../api/client'
import { framesForSeconds } from '../lib/frames'
import { Field, TextArea, TextInput, Slider, SegToggle, Button, Chip, Select, EmptyState } from '../components/ui'
import { ImageDropzone } from '../components/ImageDropzone'
import { JobCard } from '../components/JobCard'
import { IconSliders, IconDice, IconImage } from '../components/icons'

const RES = [
  { label: '竖屏 HD 720×1280', w: 720, h: 1280 },
  { label: '竖屏 480×832', w: 480, h: 832 },
  { label: '横屏 1280×720', w: 1280, h: 720 },
  { label: '方形 512×512', w: 512, h: 512 },
]
const ACTIVE = new Set(['pending', 'leased', 'running'])

export default function ProStudio() {
  const [mode, setMode] = useState<JobMode>('t2v')
  const [prompt, setPrompt] = useState('')
  const [negative, setNegative] = useState('')
  const [showAdv, setShowAdv] = useState(false)
  const [res, setRes] = useState(RES[0])
  const [seconds, setSeconds] = useState(5)
  const [steps, setSteps] = useState(20)
  const [seed, setSeed] = useState(0)
  const [presets, setPresets] = useState<Preset[]>([])
  const [assetId, setAssetId] = useState<number | null>(null)
  const [assetPreview, setAssetPreview] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [jobs, setJobs] = useState<Job[]>([])
  const timer = useRef<ReturnType<typeof setTimeout>>()

  useEffect(() => { api.presets().then(setPresets).catch(() => {}) }, [])

  // 作品库轮询：有活跃任务时 4s，空闲时 15s
  useEffect(() => {
    let alive = true
    const tick = async () => {
      let js: Job[] = []
      try { js = await api.jobs(); if (alive) setJobs(js) } catch { /* ignore */ }
      if (!alive) return
      const active = js.some(j => ACTIVE.has(j.status))
      timer.current = setTimeout(tick, active ? 4000 : 15000)
    }
    tick()
    return () => { alive = false; clearTimeout(timer.current) }
  }, [])

  const applyPreset = (id: string) => {
    const p = presets.find(x => String(x.id) === id)
    if (!p) return
    setMode(p.mode)
    setRes(RES.find(r => r.w === p.width && r.h === p.height) ?? { label: `${p.width}×${p.height}`, w: p.width, h: p.height })
    setSeconds(Math.min(Math.max(Math.round((p.length - 1) / 16), 1), 5))
    setSteps(p.steps)
    if (p.default_prompt) setPrompt(p.default_prompt)
    if (p.default_negative) { setNegative(p.default_negative); setShowAdv(true) }
  }

  const onFile = async (file: File) => {
    setUploading(true)
    setAssetPreview(URL.createObjectURL(file))
    try { const r = await api.uploadAsset(file); setAssetId(r.id) }
    catch { setAssetPreview(null); setAssetId(null) }
    finally { setUploading(false) }
  }

  const canSubmit = !!prompt.trim() && !busy && (mode === 't2v' || (!!assetId && !uploading))

  const submit = async () => {
    if (!canSubmit) return
    setBusy(true)
    try {
      await api.createJob({
        mode, prompt: prompt.trim(), negative_prompt: negative.trim() || undefined,
        width: res.w, height: res.h, length: framesForSeconds(seconds), steps, seed,
        input_asset_id: mode === 'i2v' ? assetId! : undefined,
      })
      api.jobs().then(setJobs).catch(() => {})
    } finally { setBusy(false) }
  }

  return (
    <div className="max-w-7xl mx-auto px-6 py-8">
      <div className="flex items-center gap-3 mb-1">
        <div className="w-9 h-9 rounded-xl bg-brand/15 text-brand grid place-items-center"><IconSliders className="w-5 h-5" /></div>
        <h1 className="text-2xl font-semibold tracking-tight">专业模式 · 单镜创作台</h1>
      </div>
      <p className="text-sub mb-6">逐条精修：文生/图生视频，全参数可调，结果进右侧作品库。</p>

      <div className="grid lg:grid-cols-[minmax(0,1fr)_400px] gap-6 items-start">
        {/* 左：创作表单 */}
        <div className="bg-surface2 border border-line rounded-2xl p-6 shadow-card space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SegToggle value={mode} onChange={setMode} options={[{ value: 't2v', label: '文生视频' }, { value: 'i2v', label: '图生视频' }]} />
            {presets.length > 0 && (
              <div className="w-44">
                <Select defaultValue="" onChange={e => applyPreset(e.target.value)}>
                  <option value="" disabled>选择预设…</option>
                  {presets.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                </Select>
              </div>
            )}
          </div>

          {mode === 'i2v' && (
            <Field label="参考图（图生视频起始帧）">
              <ImageDropzone onFile={onFile} preview={assetPreview} onClear={() => { setAssetId(null); setAssetPreview(null) }} />
            </Field>
          )}

          <Field label="提示词" hint={`${prompt.length} 字`}>
            <TextArea rows={4} placeholder="描述画面：人物、动作、场景、光影、镜头运动…" value={prompt} onChange={e => setPrompt(e.target.value)} />
          </Field>

          <div className="grid sm:grid-cols-2 gap-x-5 gap-y-4">
            <Field label="分辨率">
              <div className="flex flex-wrap gap-2">
                {RES.map(r => <Chip key={r.label} active={res.w === r.w && res.h === r.h} onClick={() => setRes(r)}>{r.label}</Chip>)}
              </div>
            </Field>
            <Field label="时长" hint={`${framesForSeconds(seconds)} 帧`}>
              <Slider value={seconds} min={1} max={5} onChange={setSeconds} suffix=" 秒" />
            </Field>
            <Field label="步数" hint="质量↔速度">
              <Slider value={steps} min={1} max={60} onChange={setSteps} />
            </Field>
            <Field label="种子" hint="0 = 随机">
              <div className="flex gap-2">
                <TextInput type="number" value={seed} onChange={e => setSeed(+e.target.value)} />
                <button onClick={() => setSeed(Math.floor(Math.random() * 2 ** 31))}
                  className="shrink-0 w-11 grid place-items-center rounded-xl bg-surface border border-line text-sub hover:text-brand hover:border-brand/50 transition-colors" title="随机种子">
                  <IconDice className="w-4 h-4" />
                </button>
              </div>
            </Field>
          </div>

          <div>
            <button onClick={() => setShowAdv(v => !v)} className="text-xs text-sub hover:text-ink">{showAdv ? '▾' : '▸'} 高级（负面提示词）</button>
            {showAdv && (
              <div className="mt-2">
                <TextArea rows={2} placeholder="不希望出现的内容…" value={negative} onChange={e => setNegative(e.target.value)} />
              </div>
            )}
          </div>

          <Button onClick={submit} loading={busy} disabled={!canSubmit} className="w-full">
            {mode === 'i2v' && !assetId ? '请先上传参考图' : '生成'}
          </Button>
        </div>

        {/* 右：作品库 */}
        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm text-sub uppercase tracking-wide">作品库</h2>
            <span className="text-xs text-sub tabular-nums">{jobs.length}</span>
          </div>
          {jobs.length === 0 ? (
            <div className="bg-surface border border-line rounded-xl">
              <EmptyState icon={<IconImage className="w-8 h-8" />} title="还没有作品" hint="在左侧设置参数，点「生成」开始。" />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              {jobs.map(j => <JobCard key={j.id} job={j}
                onRetry={(id) => api.retryJob(id).then(() => api.jobs().then(setJobs))}
                onChanged={() => api.jobs().then(setJobs).catch(() => {})} />)}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
