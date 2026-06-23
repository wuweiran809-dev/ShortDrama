// 顶栏：渐变品牌标 + 创作/库导航(pill) + 开始创作 CTA + 用户。玻璃质感、单行、吸顶。
import { NavLink, Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { IconSparkles } from './icons'

const link = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-1.5 rounded-lg text-sm whitespace-nowrap transition-colors ${isActive ? 'text-ink bg-surface2' : 'text-sub hover:text-ink hover:bg-surface2/60'}`

export function TopNav() {
  const { user, logout } = useAuth()
  return (
    <header className="sticky top-0 z-30 h-14 border-b border-line/70 glass">
      <div className="h-full max-w-7xl mx-auto px-5 flex items-center gap-5">
        <Link to="/" className="flex items-center gap-2 shrink-0">
          <div className="w-8 h-8 rounded-xl bg-grad-brand text-white grid place-items-center shadow-glow"><IconSparkles className="w-4 h-4" /></div>
          <span className="font-semibold tracking-tight text-[15px]">短剧工坊</span>
        </Link>

        <nav className="hidden md:flex items-center gap-1">
          <NavLink to="/create/chat" className={({ isActive }) => `px-3 py-1.5 rounded-lg text-sm whitespace-nowrap transition-colors inline-flex items-center gap-1 ${isActive ? 'text-ink bg-surface2' : 'text-brand hover:bg-surface2/60'}`}><IconSparkles className="w-3.5 h-3.5" /> 对话创作</NavLink>
          <NavLink to="/create/pro" className={link}>专业模式</NavLink>
          <NavLink to="/create/template" className={link}>模板模式</NavLink>
          <NavLink to="/create/adapt" className={link}>改编模式</NavLink>
          <span className="mx-2 w-px h-4 bg-line" />
          <NavLink to="/projects" className={link}>作品库</NavLink>
          <NavLink to="/characters" className={link}>角色</NavLink>
          <NavLink to="/voices" className={link}>配音</NavLink>
          <NavLink to="/gpu" className={link}>算力</NavLink>
          {user?.role === 'admin' && <NavLink to="/users" className={link}>用户</NavLink>}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          <Link to="/create/chat" className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-sm font-medium bg-grad-brand text-white hover:opacity-90 transition-opacity">
            <IconSparkles className="w-4 h-4" /> 对话创作
          </Link>
          <button onClick={logout} className="text-sm text-sub hover:text-ink whitespace-nowrap">
            {user?.username} · 退出
          </button>
        </div>
      </div>
    </header>
  )
}
