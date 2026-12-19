export type Envelope<T> = { data: T; request_id: string }
export type Credentials = { organization_id: string; login_id: string; password: string; totp?: string; recovery_code?: string }
type Tokens = { access_token: string; csrf_token: string }
type Options = { method?: 'GET' | 'POST' | 'PATCH'; body?: unknown; signal?: AbortSignal; etag?: string; operation?: string; public?: boolean; skipRefresh?: boolean }
export class ApiError extends Error {
  constructor(public status: number, message: string, public requestId?: string, public fields?: Record<string, string>) { super(message) }
}
let access: string | undefined
let refreshTask: Promise<boolean> | undefined
let generation = 0
let notifyExpired: (() => void) | undefined
const csrfKey = 'smb-refresh-csrf'
const csrf = () => sessionStorage.getItem(csrfKey)
export function expiredListener(fn: () => void) { notifyExpired = fn; return () => { notifyExpired = undefined } }
export function clearSession() { generation += 1; access = undefined; sessionStorage.removeItem(csrfKey) }
function accept(tokens: Tokens) { access = tokens.access_token; sessionStorage.setItem(csrfKey, tokens.csrf_token) }
async function request<T>(path: string, options: Options = {}): Promise<{ data: T; etag?: string }> {
  const headers = new Headers({ Accept: 'application/json' })
  if (!options.public && access) headers.set('Authorization', 'Bearer ' + access)
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')
  if (options.etag) headers.set('If-Match', options.etag)
  if (options.operation) headers.set('Idempotency-Key', options.operation)
  if (path === '/auth/refresh' && csrf()) headers.set('X-CSRF-Token', csrf()!)
  let response: Response
  try {
    response = await fetch('/api/v1' + path, {
      credentials: 'same-origin', cache: 'no-store', signal: options.signal,
      method: options.method ?? 'GET', headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, 'Cannot reach the server. Check your connection before retrying.')
  }
  const json = await response.json().catch(() => null)
  if (!response.ok || !json) {
    const messages: Record<number, string> = {
      401: 'Your credentials or session could not be verified.',
      403: 'You do not have access to this operation.',
      404: 'This record or feature is unavailable.',
      409: 'The current record state conflicts with this operation. Refresh before continuing.',
      412: 'This record changed. Reload it before saving.',
      422: 'The server rejected one or more values. Check the form.',
      429: 'Too many attempts. Wait before trying again.',
    }
    throw new ApiError(response.status, messages[response.status] ?? json?.error?.message ?? 'Server response unavailable.',
      json?.request_id ?? response.headers.get('X-Request-ID') ?? undefined, json?.error?.fields)
  }
  return { data: (json as Envelope<T>).data, etag: response.headers.get('ETag') ?? undefined }
}
export function refresh() {
  if (!csrf()) return Promise.resolve(false)
  if (!refreshTask) {
    const currentGeneration = generation
    const attempt = request<Tokens>('/auth/refresh', { method: 'POST', public: true })
      .then(({ data }) => {
        if (generation !== currentGeneration) return false
        accept(data)
        return true
      })
      .catch((error: unknown) => {
        if (generation === currentGeneration && error instanceof ApiError && error.status === 401) clearSession()
        throw error
      })
      .finally(() => { refreshTask = undefined })
    refreshTask = attempt
  }
  return refreshTask
}
export async function api<T>(path: string, options: Options = {}) {
  const token = access
  const currentGeneration = generation
  try { return await request<T>(path, options) }
  catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || options.public || options.skipRefresh || generation !== currentGeneration) throw error
    const refreshed = token !== access && access ? true : await refresh().catch((refreshError: unknown) => {
      if (refreshError instanceof ApiError && refreshError.status === 401) return false
      throw refreshError
    })
    if (!refreshed) { clearSession(); notifyExpired?.(); throw error }
    // A mutation is never replayed automatically, even after a successful refresh.
    if (options.method && options.method !== 'GET') throw new ApiError(401, 'Session renewed. Review the record and submit again.')
    return request<T>(path, options)
  }
}
export async function signIn(data: Credentials) {
  const response = await request<Tokens>('/auth/login', { method: 'POST', body: data, public: true })
  clearSession()
  accept(response.data)
}
export async function downloadCsv(path: string, filename: string) {
  async function getCsv() {
    const headers = new Headers({ Accept: 'text/csv' })
    if (access) headers.set('Authorization', 'Bearer ' + access)
    return fetch('/api/v1' + path, {
      credentials: 'same-origin',
      cache: 'no-store',
      headers,
    })
  }
  let response = await getCsv()
  if (response.status === 401 && csrf()) {
    const refreshed = await refresh()
    if (refreshed) response = await getCsv()
  }
  if (!response.ok) throw new ApiError(response.status, 'CSV export failed.')
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
export async function signOut() {
  try { await api('/auth/logout', { method: 'POST' }) }
  finally { clearSession() }
}
export function params(values: Record<string, string | undefined>) {
  const items = new URLSearchParams()
  Object.entries(values).forEach(([key, value]) => { if (value) items.set(key, value) })
  return items.size ? '?' + items : ''
}
