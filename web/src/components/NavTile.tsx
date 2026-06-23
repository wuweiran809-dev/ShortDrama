// 落地页底部「库入口」磁贴（剧集/角色/配音）。
import { Link } from 'react-router-dom'
import { ReactNode } from 'react'

export function NavTile({ to, icon, title, desc }: { to: string; icon: ReactNode; title: string; desc: string }) {
  return (
    <Link to={to} className="flex items-center gap-3 bg-surface border border-line rounded-xl px-4 py-3.5 hover:border-brand/50 transition-colors">
      <div className="w-9 h-9 rounded-lg bg-surface2 text-sub grid place-items-center shrink-0">{icon}</div>
      <div className="min-w-0">
        <div className="text-sm font-medium text-ink">{title}</div>
        <div className="text-xs text-sub truncate">{desc}</div>
      </div>
    </Link>
  )
}
