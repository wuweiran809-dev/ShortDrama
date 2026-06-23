// 落地页的模式入口大卡（专业/模板/改编）。accent 控制主色调。
import { Link } from 'react-router-dom'
import { ReactNode } from 'react'

type Accent = 'brand' | 'gold' | 'info'
const ACCENT: Record<Accent, { ring: string; icon: string; glow: string }> = {
  brand: { ring: 'group-hover:border-brand/60', icon: 'bg-brand/15 text-brand', glow: 'group-hover:shadow-glow' },
  gold: { ring: 'group-hover:border-gold/60', icon: 'bg-gold/15 text-gold', glow: '' },
  info: { ring: 'group-hover:border-info/60', icon: 'bg-info/15 text-info', glow: '' },
}

export function ModeCard({ to, icon, title, subtitle, accent, badge }: {
  to: string; icon: ReactNode; title: string; subtitle: string; accent: Accent; badge?: string
}) {
  const a = ACCENT[accent]
  return (
    <Link to={to} className={`group relative block bg-surface2 border border-line rounded-2xl p-6 shadow-card transition-all hover:-translate-y-0.5 ${a.ring} ${a.glow}`}>
      {badge && <span className="absolute top-4 right-4 text-[11px] px-2 py-0.5 rounded-full bg-surface text-sub border border-line">{badge}</span>}
      <div className={`w-12 h-12 rounded-xl grid place-items-center mb-5 ${a.icon}`}>{icon}</div>
      <div className="text-lg font-semibold text-ink">{title}</div>
      <div className="text-sm text-sub mt-1.5 leading-relaxed">{subtitle}</div>
      <div className="mt-5 text-sm text-sub group-hover:text-ink transition-colors">进入 →</div>
    </Link>
  )
}
