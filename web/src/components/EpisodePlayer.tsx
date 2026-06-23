import { Episode, api } from '../api/client'
export function EpisodePlayer({ ep }: { ep: Episode }) {
  if (!ep.video_path) return null
  const src = api.media(ep.video_path)
  return (
    <div className="bg-surface border border-line rounded-xl p-3">
      <div className="flex items-center justify-between mb-2">
        <span className="text-sm">第 {ep.episode_no} 集 · {ep.title ?? ''}</span>
        <span className="text-xs text-sub">{ep.has_audio ? '🔊 已配音' : '🔇 无声'}</span>
      </div>
      <video src={src} poster={ep.cover_url ?? undefined} controls className="w-full rounded-lg max-h-[70vh] bg-black" preload="metadata" />
      <a href={src} download className="inline-block mt-2 text-xs text-brand">下载本集</a>
    </div>
  )
}
