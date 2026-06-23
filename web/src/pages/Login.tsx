import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { TextInput, Button } from '../components/ui'
import { IconSparkles } from '../components/icons'

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [u, setU] = useState(''); const [p, setP] = useState(''); const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setErr(''); setBusy(true)
    try { await login(u, p); nav('/') } catch { setErr('用户名或密码错误') } finally { setBusy(false) }
  }
  return (
    <div className="min-h-screen grid place-items-center bg-bg bg-radial-brand px-6">
      <form onSubmit={submit} className="w-full max-w-sm bg-surface2 border border-line rounded-2xl p-7 shadow-card">
        <div className="flex items-center gap-2 mb-1">
          <div className="w-8 h-8 rounded-lg bg-brand text-white grid place-items-center"><IconSparkles className="w-5 h-5" /></div>
          <span className="text-lg font-semibold tracking-tight">AI 视频生成平台</span>
        </div>
        <div className="text-sm text-sub mb-6">登录以开始创作</div>
        <div className="space-y-3">
          <TextInput placeholder="用户名" value={u} onChange={e => setU(e.target.value)} />
          <TextInput placeholder="密码" type="password" value={p} onChange={e => setP(e.target.value)} />
        </div>
        {err && <div className="text-sm text-danger mt-3">{err}</div>}
        <Button className="w-full mt-5" loading={busy} disabled={!u || !p}>登录</Button>
      </form>
    </div>
  )
}
