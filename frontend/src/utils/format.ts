export const businessDate = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
export function inr(raw: string | undefined | null) {
  if (raw == null || !/^-?\d+(\.\d+)?$/.test(raw)) return '—'
  const [whole, fraction = ''] = raw.split('.')
  const sign = whole.startsWith('-') ? '−' : ''
  return sign + '₹' + new Intl.NumberFormat('en-IN').format(BigInt(whole)) .replace(/^-/, '') + '.' +
    fraction.replace(/(\d\d)0+$/, '$1').padEnd(2, '0')
}
export const human = (raw: string) => raw.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
const pendingPrefix = 'smb-operation:'
export async function pendingOperation(account: string, action: string, payload: unknown) {
  const bytes = new TextEncoder().encode(JSON.stringify(payload))
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  const fingerprint = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
  const slot = pendingPrefix + account + ':' + action + ':' + fingerprint
  const key = sessionStorage.getItem(slot) ?? crypto.randomUUID()
  sessionStorage.setItem(slot, key)
  return { key, complete: () => sessionStorage.removeItem(slot) }
}
export function clearPendingOperations() {
  Object.keys(sessionStorage).filter(key => key.startsWith(pendingPrefix)).forEach(key => sessionStorage.removeItem(key))
}
