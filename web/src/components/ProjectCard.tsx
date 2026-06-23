import { Link } from 'react-router-dom'
import { Project } from '../api/client'
import { StatusBadge } from './StatusBadge'
import { ProgressBar } from './ProgressBar'
export function ProjectCard({ p }: { p: Project }) {
  const es = p.episode_stats ?? {}
  const total = Object.values(es).reduce((a, b) => a + b, 0)
  const done = es['done'] ?? 0
  return (
    <Link to={`/projects/${p.id}`} className="block bg-surface border border-line rounded-xl p-4 hover:border-brand/50 transition">
      <div className="aspect-[9/16] max-h-48 rounded-lg bg-surface2 mb-3 overflow-hidden grid place-items-center text-sub text-3xl">
        {p.cover_url ? <img src={p.cover_url} alt={p.name} loading="lazy" className="w-full h-full object-cover" /> : '▶'}
      </div>
      <div className="flex items-center justify-between"><span className="font-medium truncate">{p.name}</span><StatusBadge status={p.status} /></div>
      <div className="text-xs text-sub mt-1 mb-2 truncate">{p.genre ?? ''}</div>
      <ProgressBar done={done} total={total} />
    </Link>
  )
}
