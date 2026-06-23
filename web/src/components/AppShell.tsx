// 受保护页面的外壳：顶栏 + 内容出口。
import { Outlet } from 'react-router-dom'
import { TopNav } from './TopNav'

export function AppShell() {
  return (
    <div className="min-h-screen bg-bg">
      <TopNav />
      <Outlet />
    </div>
  )
}
