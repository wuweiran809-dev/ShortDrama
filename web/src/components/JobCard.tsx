// 专业模式作品库的单镜卡：缩略/状态/参数 + 下载/重试。
// 视频「点击才加载播放」——避免一次性挂几百个 <video> 把页面卡死。
import { useState } from 'react'
import { Job, api } from '../api/client'
import { JobStatusBadge } from './JobStatusBadge'
import { Spinner } from './ui'
import { IconDownload, IconRetry, IconImage, IconPlay } from './icons'

export function JobCard({ job, onRetry }: { job: Job; onRetry: (id: number) => void }) {
  const [play, setPlay] = useState(false)
  const done = job.status === 'succeeded' && job.result_path
  const url = done ? api.media(job.result_path!) : null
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
        <div className="flex gap-2 mt-3">
          {done && (
            <a href={url!} download className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-surface2 text-sub border border-line hover:text-ink hover:border-brand/50 transition-colors">
              <IconDownload className="w-3.5 h-3.5" /> 下载
            </a>
          )}
          {job.status === 'failed' && (
            <button onClick={() => onRetry(job.id)} className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs bg-surface2 text-sub border border-line hover:text-ink hover:border-brand/50 transition-colors">
              <IconRetry className="w-3.5 h-3.5" /> 重试
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
