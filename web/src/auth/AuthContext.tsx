import { createContext, useContext, useEffect, useState, ReactNode } from 'react'
import { api, User } from '../api/client'
type Ctx = { user: User | null; loading: boolean; login: (u: string, p: string) => Promise<void>; logout: () => Promise<void> }
const AuthCtx = createContext<Ctx>(null!)
export const useAuth = () => useContext(AuthCtx)
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  useEffect(() => { api.me().then(setUser).catch(() => setUser(null)).finally(() => setLoading(false)) }, [])
  const login = async (u: string, p: string) => { setUser(await api.login(u, p)) }
  const logout = async () => { await api.logout(); setUser(null) }
  return <AuthCtx.Provider value={{ user, loading, login, logout }}>{children}</AuthCtx.Provider>
}
