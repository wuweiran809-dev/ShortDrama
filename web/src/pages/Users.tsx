import { useEffect, useState } from 'react'
import { api, AdminUser } from '../api/client'
import { Field, TextInput, Select, Button, EmptyState } from '../components/ui'
import { IconUsers } from '../components/icons'

export default function Users() {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [loading, setLoading] = useState(true)
  const [denied, setDenied] = useState(false)
  const [name, setName] = useState(''); const [pass, setPass] = useState(''); const [role, setRole] = useState('user')
  const [busy, setBusy] = useState(false); const [err, setErr] = useState<string | null>(null)

  const load = () => api.users().then(setUsers).catch(() => setDenied(true)).finally(() => setLoading(false))
  useEffect(() => { load() }, [])

  const add = async () => {
    setErr(null)
    if (!name.trim() || !pass) { setErr('用户名和密码必填'); return }
    setBusy(true)
    try { await api.createUser({ username: name.trim(), password: pass, role }); setName(''); setPass(''); setRole('user'); await load() }
    catch (e) { setErr(String(e).includes('409') ? '用户名已存在' : String(e)) }
    finally { setBusy(false) }
  }
  const disable = async (u: AdminUser) => {
    if (!window.confirm(`禁用用户「${u.username}」？`)) return
    try { await api.disableUser(u.id); await load() } catch { /* ignore */ }
  }

  if (loading) return <div className="max-w-3xl mx-auto px-6 py-10 text-sub">加载中…</div>
  if (denied) return (
    <div className="max-w-3xl mx-auto px-6 py-10">
      <div className="bg-surface border border-line rounded-xl"><EmptyState icon={<IconUsers className="w-8 h-8" />} title="需要管理员权限" hint="只有管理员可以管理用户账号。" /></div>
    </div>
  )

  return (
    <div className="max-w-3xl mx-auto px-6 py-10">
      <h1 className="text-2xl font-semibold tracking-tight mb-1">用户管理</h1>
      <p className="text-sub mb-6">新增账号、分配角色、禁用用户。</p>

      {/* 新增 */}
      <div className="bg-surface2 border border-line rounded-2xl p-6 shadow-card mb-6">
        <div className="text-sm font-medium mb-4">新增账号</div>
        <div className="grid sm:grid-cols-3 gap-3">
          <Field label="用户名"><TextInput value={name} onChange={e => setName(e.target.value)} placeholder="登录名" /></Field>
          <Field label="密码"><TextInput type="password" value={pass} onChange={e => setPass(e.target.value)} placeholder="初始密码" /></Field>
          <Field label="角色">
            <Select value={role} onChange={e => setRole(e.target.value)}>
              <option value="user">普通用户</option>
              <option value="admin">管理员</option>
            </Select>
          </Field>
        </div>
        {err && <div className="text-sm text-danger mt-3">{err}</div>}
        <Button className="mt-4" onClick={add} loading={busy} disabled={!name.trim() || !pass}>创建账号</Button>
      </div>

      {/* 列表 */}
      <div className="bg-surface border border-line rounded-xl divide-y divide-line">
        {users.map(u => (
          <div key={u.id} className="flex items-center gap-3 px-4 py-3">
            <div className="w-9 h-9 rounded-full bg-surface2 grid place-items-center text-brand font-bold shrink-0">{u.username[0]?.toUpperCase()}</div>
            <div className="flex-1 min-w-0">
              <div className="text-sm text-ink font-medium truncate">{u.username}</div>
              <div className="text-xs text-sub">{u.role === 'admin' ? '管理员' : '普通用户'}{u.is_active ? '' : ' · 已禁用'}</div>
            </div>
            {u.is_active
              ? <button onClick={() => disable(u)} className="text-xs text-sub hover:text-danger">禁用</button>
              : <span className="text-xs text-sub">已禁用</span>}
          </div>
        ))}
      </div>
    </div>
  )
}
