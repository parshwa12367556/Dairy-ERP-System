import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, clearSession, expiredListener, refresh, signIn, signOut, type Credentials } from '../services/api'
import { clearPendingOperations } from '../utils/format'
import type { User } from '../types/domain'

type Session = { user: User | null; loading: boolean; notice: string; login: (data: Credentials) => Promise<void>; logout: () => Promise<void> }
const Context = createContext<Session | null>(null)
export function SessionProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState('')
  const reset = useCallback((message = '') => {
    clearSession()
    clearPendingOperations()
    cache.clear()
    setUser(null)
    setNotice(message)
  }, [cache])
  useEffect(() => expiredListener(() => reset('Your session ended. Sign in again.')), [reset])
  useEffect(() => {
    let alive = true
    refresh().then(ready => ready ? api<User>('/auth/me') : undefined)
      .then(result => { if (alive && result) setUser(result.data) })
      .catch(() => { if (alive) reset() })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [reset])
  async function login(data: Credentials) {
    cache.clear()
    await signIn(data)
    try { setUser((await api<User>('/auth/me')).data); setNotice('') }
    catch (error) { reset(); throw error }
  }
  async function logout() {
    try { await signOut(); reset() }
    catch { reset('Local session cleared. Server logout could not be confirmed.') }
  }
  return <Context.Provider value={{ user, loading, notice, login, logout }}>{children}</Context.Provider>
}
export function useSession() { const context = useContext(Context); if (!context) throw Error('Session provider missing'); return context }
