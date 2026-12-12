import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../services/api'
import { FieldsForm, Modal } from '../components/ui'
import { useSession } from './session'

type Action = { path: string; body?: unknown; method?: 'POST' | 'PATCH'; etag?: string; operation?: string; fresh?: boolean }
const Context = createContext<((action: Action) => Promise<unknown>) | null>(null)
export function ActionProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient()
  const { user } = useSession()
  const freshUntil = useRef(0)
  const ref = useRef<{ resolve: () => void; reject: (reason: Error) => void } | null>(null)
  const [prompt, show] = useState(false)
  const [notice, setNotice] = useState('')
  useEffect(() => { freshUntil.current = 0; setNotice('') }, [user?.account_id])
  function dismiss() { show(false); ref.current?.reject(new Error('Operation cancelled.')); ref.current = null }
  async function run(action: Action) {
    if (!navigator.onLine) throw new Error('This operation requires an online connection.')
    if (action.fresh && Date.now() >= freshUntil.current) {
      if (ref.current) throw new Error('Finish the current verification first.')
      await new Promise<void>((resolve, reject) => { ref.current = { resolve, reject }; show(true) })
    }
    const accountId = user?.account_id
    const data = (await api(action.path, { method: action.method ?? 'POST', body: action.body, etag: action.etag, operation: action.operation })).data
    void cache.invalidateQueries({ queryKey: ['erp', accountId] })
    setNotice('Saved successfully.')
    return data
  }
  return <Context.Provider value={run}>{children}
    {notice && <div className="toast" role="status">{notice}<button aria-label="Dismiss notification" onClick={() => setNotice('')}>×</button></div>}
    {prompt && <Modal title="Confirm your identity" close={dismiss}><p className="muted-text">Use your password and a fresh authenticator code if enrolled.</p>
      <FieldsForm compact fields={[{ name: 'password', label: 'Password', type: 'password' }, { name: 'totp', label: 'Authenticator code', required: false }]} label="Verify and continue" submit={async values => {
        await api('/auth/reauthenticate', { method: 'POST', body: { password: values.password, totp: values.totp ?? '' }, skipRefresh: true })
        freshUntil.current = Date.now() + 4 * 60_000
        ref.current?.resolve(); ref.current = null; show(false)
      }}/></Modal>}
  </Context.Provider>
}
export function useAction() { const value = useContext(Context); if (!value) throw Error('Action provider missing'); return value }
