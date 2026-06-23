import { useEffect, useState } from 'react'
import { api, Project } from '../api/client'
import { ProjectCard } from '../components/ProjectCard'
export default function Library() {
  const [ps, setPs] = useState<Project[]>([])
  useEffect(() => { const load = () => api.projects().then(setPs).catch(() => {}); load(); const t = setInterval(load, 8000); return () => clearInterval(t) }, [])
  return (
    <div className="max-w-5xl mx-auto px-5 py-8">
      <h1 className="text-2xl font-medium mb-5">我的剧集</h1>
      {ps.length === 0 ? <div className="text-sub">还没有剧集，去创作台生成第一部。</div>
        : <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">{ps.map(p => <ProjectCard key={p.id} p={p} />)}</div>}
    </div>
  )
}
