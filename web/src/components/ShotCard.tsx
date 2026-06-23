import { useState, useRef } from 'react'
import { api, Shot } from '../api/client'
import { StatusBadge } from './StatusBadge'

interface ShotCardProps {
  shot: Shot
  onChanged: () => void
}

export function ShotCard({ shot, onChanged }: ShotCardProps) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(shot.dialogue ?? '')
  const [saving, setSaving] = useState(false)
  const [regen, setRegen] = useState(false)
  const taRef = useRef<HTMLTextAreaElement>(null)

  const saveDraft = async () => {
    if (draft === (shot.dialogue ?? '')) { setEditing(false); return }
    setSaving(true)
    try {
      await api.patchShot(shot.job_id, { dialogue: draft, speaker: shot.speaker })
      onChanged()
    } catch {/* ignore */} finally {
      setSaving(false)
      setEditing(false)
    }
  }

  const handleRegen = async () => {
    setRegen(true)
    try {
      await api.regenerateShot(shot.job_id)
      onChanged()
    } catch (e) {
      alert((shot.status === 'failed' ? '重试' : '重生成') + '失败：' + String(e))
    } finally {
      setRegen(false)
    }
  }

  // 只在终态(失败/已完成/已取消)允许重生成；排队中/生成中/等待中点了会和 worker 抢、白白重排
  const canRegen = shot.status === 'failed' || shot.status === 'succeeded' || shot.status === 'canceled'
  // 未完成的镜头可取消，避免浪费算力
  const canCancel = ['pending', 'blocked', 'leased', 'running'].includes(shot.status)
  const [cancelling, setCancelling] = useState(false)
  const handleCancel = async () => {
    setCancelling(true)
    try { await api.cancelShot(shot.job_id); onChanged() }
    catch (e) { alert('取消失败：' + String(e)) }
    finally { setCancelling(false) }
  }

  return (
    <div className="flex gap-3 bg-surface border border-line rounded-xl p-2.5">
      {/* Thumbnail */}
      <div className="w-16 h-28 rounded-lg bg-surface2 shrink-0 overflow-hidden relative">
        {shot.video_url ? (
          <video
            src={shot.video_url}
            preload="metadata"
            className="w-full h-full object-cover"
            muted
          />
        ) : (
          <div className="w-full h-full grid place-items-center text-sub text-lg">▶</div>
        )}
        {shot.needs_lipsync ? (
          <span className="absolute bottom-1 left-1 bg-brand/80 text-white text-[9px] px-1 py-0.5 rounded leading-none">
            口型
          </span>
        ) : null}
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1 flex flex-col gap-1">
        {/* Header row */}
        <div className="flex items-center gap-2">
          <span className="text-xs text-sub shrink-0">镜 {String(shot.shot_no).padStart(2, '0')}</span>
          <StatusBadge status={shot.status} />
          {shot.speaker && (
            <span className="text-[10px] text-brand bg-brand/10 px-1.5 py-0.5 rounded-full leading-none shrink-0">
              {shot.speaker}
            </span>
          )}
        </div>

        {/* 卡住/状态原因：让用户知道“为什么没出视频” */}
        {shot.status !== 'succeeded' && shot.reason && (
          <div className={`text-[11px] leading-snug ${shot.status === 'failed' ? 'text-danger' : 'text-sub'}`}>
            {shot.status === 'failed' ? '失败：' : ''}{shot.reason}
          </div>
        )}

        {/* Summary */}
        {shot.summary && (
          <div className="text-xs text-sub line-clamp-2">{shot.summary}</div>
        )}

        {/* Dialogue editable */}
        <div className="mt-0.5">
          {editing ? (
            <div className="flex flex-col gap-1">
              <textarea
                ref={taRef}
                className="w-full bg-surface2 border border-line rounded-lg text-sm text-ink p-1.5 resize-none focus:outline-none focus:border-brand"
                rows={3}
                value={draft}
                onChange={e => setDraft(e.target.value)}
                autoFocus
              />
              <div className="flex gap-1.5">
                <button
                  onClick={saveDraft}
                  disabled={saving}
                  className="text-xs px-2 py-1 rounded bg-brand text-white disabled:opacity-50"
                >
                  {saving ? '保存中…' : '保存'}
                </button>
                <button
                  onClick={() => { setEditing(false); setDraft(shot.dialogue ?? '') }}
                  className="text-xs px-2 py-1 rounded border border-line text-sub"
                >
                  取消
                </button>
              </div>
            </div>
          ) : (
            <button
              onClick={() => { setDraft(shot.dialogue ?? ''); setEditing(true) }}
              className="w-full text-left text-sm text-ink/80 hover:text-ink hover:bg-surface2 rounded-lg px-1.5 py-1 transition-colors"
            >
              {shot.dialogue ? (
                <span className="line-clamp-2">{shot.dialogue}</span>
              ) : (
                <span className="text-sub italic">点击添加台词…</span>
              )}
            </button>
          )}
        </div>

        {/* 操作：终态可重生成，未完成可取消 */}
        <div className="mt-auto pt-0.5">
          {canRegen && (
            <button
              onClick={handleRegen}
              disabled={regen}
              className={`text-[11px] px-2 py-0.5 rounded border transition-colors disabled:opacity-40 ${
                shot.status === 'failed'
                  ? 'border-danger/50 text-danger hover:bg-danger/10'
                  : 'border-line text-sub hover:text-ink hover:border-ink'
              }`}
            >
              {regen ? '生成中…' : (shot.status === 'failed' ? '重试' : '重生成')}
            </button>
          )}
          {canCancel && (
            <button
              onClick={handleCancel}
              disabled={cancelling}
              className="text-[11px] px-2 py-0.5 rounded border border-line text-sub hover:text-danger hover:border-danger/50 transition-colors disabled:opacity-40"
            >
              {cancelling ? '取消中…' : '取消'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
