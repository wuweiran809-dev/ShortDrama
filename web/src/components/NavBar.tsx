import { NavLink } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
const link = ({ isActive }: { isActive: boolean }) => `text-sm ${isActive ? 'text-ink' : 'text-sub hover:text-ink'}`
export function NavBar() {
  const { user, logout } = useAuth()
  return (
    <div className="flex items-center justify-between px-5 h-14 border-b border-line bg-surface">
      <div className="flex items-center gap-2"><div className="w-7 h-7 rounded-lg bg-ink text-bg grid place-items-center">▦</div><span className="font-medium">短剧工坊</span></div>
      <div className="flex gap-6">
        <NavLink to="/" className={link} end>创作台</NavLink>
        <NavLink to="/projects" className={link}>剧集库</NavLink>
        <NavLink to="/characters" className={link}>角色库</NavLink>
        <NavLink to="/voices" className={link}>配音库</NavLink>
      </div>
      <button onClick={logout} className="text-sm text-sub hover:text-ink">{user?.username} · 退出</button>
    </div>
  )
}
