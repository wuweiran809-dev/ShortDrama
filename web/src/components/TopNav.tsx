// 顶栏：品牌标 + 创作组(专业/模板/改编) + 库(剧集/角色/配音) + 用户。单行。
import { NavLink, Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { IconSparkles } from './icons'

const link = ({ isActive }: { isActive: boolean }) =>
  `text-sm whitespace-nowrap transition-colors ${isActive ? 'text-ink' : 'text-sub hover:text-ink'}`

export function TopNav() {
  const { user, logout } = useAuth()
  return (
    <header className="sticky top-0 z-30 h-14 border-b border-line bg-bg/85 backdrop-blur">
      <div className="h-full max-w-7xl mx-auto px-6 flex items-center gap-6">
        <Link to="/" className="flex items-center gap-2 shrink-0">
          <div className="w-7 h-7 rounded-lg bg-brand text-white grid place-items-center"><IconSparkles className="w-4 h-4" /></div>
          <span className="font-semibold tracking-tight">AI 视频生成平台</span>
        </Link>

        <nav className="hidden md:flex items-center gap-4">
          <NavLink to="/create/pro" className={link}>专业模式</NavLink>
          <NavLink to="/create/template" className={link}>模板模式</NavLink>
          <NavLink to="/create/adapt" className={link}>改编模式</NavLink>
          <span className="w-px h-4 bg-line" />
          <NavLink to="/projects" className={link}>剧集库</NavLink>
          <NavLink to="/characters" className={link}>角色库</NavLink>
          <NavLink to="/voices" className={link}>配音库</NavLink>
          {user?.role === 'admin' && <NavLink to="/users" className={link}>用户</NavLink>}
        </nav>

        <button onClick={logout} className="ml-auto text-sm text-sub hover:text-ink whitespace-nowrap">
          {user?.username} · 退出
        </button>
      </div>
    </header>
  )
}
