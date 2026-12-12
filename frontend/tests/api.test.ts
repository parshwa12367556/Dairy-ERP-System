
import { webcrypto } from 'node:crypto'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, clearSession, expiredListener, refresh, signIn } from '../src/services/api'
import { inr, pendingOperation, clearPendingOperations } from '../src/utils/format'

const credentials = { organization_id:'test', login_id:'test', password:'unit-fixture' }
const response = (status: number, data?: unknown) => new Response(JSON.stringify({data,request_id:'fixture'}),{status})
const token = (number: number) => ({access_token:'token-' + number,csrf_token:'csrf-' + number})
beforeEach(()=>{clearSession();vi.stubGlobal('fetch',vi.fn())})
afterEach(()=>{vi.unstubAllGlobals();clearSession();clearPendingOperations()})
describe('API session',()=>{
  it('coordinates refresh and sends CSRF while keeping access in memory',async()=>{
    const fetch = vi.mocked(globalThis.fetch).mockResolvedValueOnce(response(200,token(1))).mockResolvedValueOnce(response(200,token(2)))
    await signIn(credentials)
    expect(await Promise.all([refresh(),refresh(),refresh()])).toEqual([true,true,true])
    expect(fetch).toHaveBeenCalledTimes(2)
    expect((fetch.mock.calls[1][1]!.headers as Headers).get('X-CSRF-Token')).toBe('csrf-1')
    expect(sessionStorage.getItem('smb-refresh-csrf')).toBe('csrf-2')
    expect(localStorage.length).toBe(0)
  })
  it('refreshes an expired GET and returns the original response contract',async()=>{
    const fetch = vi.mocked(globalThis.fetch).mockResolvedValueOnce(response(200,token(1))).mockResolvedValueOnce(response(401))
      .mockResolvedValueOnce(response(200,token(2))).mockResolvedValueOnce(response(200,{ready:true}))
    await signIn(credentials)
    expect((await api('/portal')).data).toEqual({ready:true})
    expect((fetch.mock.calls[3][1]!.headers as Headers).get('Authorization')).toBe('Bearer token-2')
  })
  it('does not replay a payment mutation and preserves request headers',async()=>{
    const fetch = vi.mocked(globalThis.fetch).mockResolvedValueOnce(response(200,token(1))).mockResolvedValueOnce(response(401))
      .mockResolvedValueOnce(response(200,token(2)))
    await signIn(credentials)
    await expect(api('/payments/requests/example/execute',{method:'POST',body:{scenario:'timeout'},etag:'"4"',operation:'same-key'}))
      .rejects.toMatchObject({status:401,message:expect.stringContaining('Review the record')})
    expect(fetch).toHaveBeenCalledTimes(3)
    const headers = fetch.mock.calls[1][1]!.headers as Headers
    expect(headers.get('Idempotency-Key')).toBe('same-key')
    expect(headers.get('If-Match')).toBe('"4"')
  })
  it('reports expiry after refresh denial and drops the saved CSRF proof',async()=>{
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(response(200,token(1))).mockResolvedValueOnce(response(401)).mockResolvedValueOnce(response(401))
    const onExpiry = vi.fn()
    const detach = expiredListener(onExpiry)
    await signIn(credentials)
    await expect(api('/portal')).rejects.toMatchObject({status:401})
    expect(onExpiry).toHaveBeenCalledTimes(1)
    expect(sessionStorage.getItem('smb-refresh-csrf')).toBeNull()
    detach()
  })
  it('provides conflict and authorization states to the caller',async()=>{
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(response(403)).mockResolvedValueOnce(response(409))
    await expect(api('/branches')).rejects.toMatchObject({status:403,requestId:'fixture'})
    await expect(api('/collections')).rejects.toMatchObject({status:409,message:expect.stringContaining('Refresh')})
  })
})
describe('exact amounts and idempotency',()=>{
  it('formats large amounts with Indian grouping without floating point',()=>{
    expect(inr('9007199254740993.25')).toBe('₹9,00,71,99,25,47,40,993.25')
    expect(inr('-5.1')).toBe('−₹5.10')
  })
  it('keeps an unresolved operation key without saving the submitted values',async()=>{
    vi.stubGlobal('crypto',webcrypto)
    const first = await pendingOperation('fixture','collect',{quantity:'10.25'})
    expect((await pendingOperation('fixture','collect',{quantity:'10.25'})).key).toBe(first.key)
    expect(Object.keys(sessionStorage).join(' ')).not.toContain('10.25')
    expect((await pendingOperation('other','collect',{quantity:'10.25'})).key).not.toBe(first.key)
    first.complete()
    expect((await pendingOperation('fixture','collect',{quantity:'10.25'})).key).not.toBe(first.key)
  })
})


