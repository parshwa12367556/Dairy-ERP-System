import { useState } from 'react'
import { ArrowLeft, ArrowRight, Droplets, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useSession } from '../../app/session'
import { ErrorNotice, FieldsForm } from '../../components/ui'
import { LanguageSelect, useLanguage } from '../../localization/i18n'
import { api } from '../../services/api'

const loginSchema = z.object({ organization_id: z.uuid(), login_id: z.string().trim().min(1), password: z.string().min(1),
  proof: z.string(), kind: z.enum(['totp', 'recovery_code']) })
type LoginFields = z.infer<typeof loginSchema>
const identity = [{ name: 'organization_id', label: 'Organization ID' }, { name: 'login_id', label: 'Login ID' }]
type Assist = 'first' | 'recovery' | 'mfa'

function Assistance({ mode }: { mode: Assist }) {
  const [stage, setStage] = useState(0)
  const [challenge, setChallenge] = useState('')
  const [secret, setSecret] = useState('')
  const [codes, setCodes] = useState<string[]>([])
  const [success, setSuccess] = useState('')
  const pass = { name: 'new_password', label: 'New password', type: 'password', min: 14 }
  async function submit(path: string, values: Record<string, string>) {
    return (await api(path, { method: 'POST', body: values, public: true })).data
  }
  if (success) return <div className="success-box" role="status"><p>{success}</p>
    {codes.length > 0 && <><p>Store these recovery codes privately. Each can be used once.</p><ul className="recovery-list">{codes.map(code => <li key={code}><code>{code}</code></li>)}</ul></>}</div>
  if (mode === 'mfa') return stage === 0 ?
    <FieldsForm compact fields={[...identity, { name: 'password', label: 'Password', type: 'password' }]} label="Start enrollment" submit={async values => {
      const data = await submit('/auth/mfa/enroll', values) as { challenge: string; enrollment_secret: string }
      setChallenge(data.challenge); setSecret(data.enrollment_secret); setStage(1)
    }}/> : <><p className="muted-text">Add this key to your authenticator app.</p><code className="setup-key">{secret}</code>
      <FieldsForm key="mfa-confirm" compact fields={[{ name: 'totp', label: 'Authenticator code', pattern: /^\d{6}$/ }]} label="Verify enrollment" submit={async values => {
        const data = await submit('/auth/mfa/verify', { challenge, totp: values.totp }) as { recovery_codes: string[] }
        setSecret(''); setChallenge(''); setCodes(data.recovery_codes); setSuccess('MFA enrollment complete. Return to sign in.')
      }}/></>
  if (stage === 0) return <><p className="notice">Development simulator. Obtain the delivery token from an authorized local operator. No message is sent to a real phone.</p>
    <FieldsForm compact fields={identity} label="Request verification" submit={async values => {
      await submit(mode === 'first' ? '/auth/phone/request' : '/auth/recovery/request', values); setStage(1)
    }}/></>
  if (mode === 'first' && stage === 1) return <FieldsForm key="phone" compact fields={[{ name: 'token', label: 'Verification token' }]} label="Verify phone" submit={async values => {
    await submit('/auth/phone/verify', values); setStage(2)
  }}/>
  return <FieldsForm key="password-replace" compact fields={mode === 'first' ?
    [...identity, { name: 'temporary_password', label: 'Temporary password', type: 'password' }, pass] :
    [{ name: 'token', label: 'Recovery token' }, pass]} label="Replace password" submit={async values => {
      await submit(mode === 'first' ? '/auth/first-login/password' : '/auth/recovery/reset', values)
      setSuccess('Password updated. Return to sign in.')
  }}/>
}
export function Login() {
  const { login, notice } = useSession()
  const { t } = useLanguage()
  const [error, setError] = useState<unknown>()
  const [visible, show] = useState(false)
  const [verify, toggleVerify] = useState(false)
  const [mode, choose] = useState<Assist | null>(null)
  const form = useForm<LoginFields>({ resolver: zodResolver(loginSchema), defaultValues: { proof: '', kind: 'totp' } })
  const title = mode === 'first' ? 'First-time sign in' : mode === 'recovery' ? 'Recover your password' : mode === 'mfa' ? 'Set up MFA' : t('Welcome back')
  return <main className="login-shell">
    <aside className="login-brand"><div className="brand"><span className="brand-mark"><Droplets size={23}/></span><div>Shree Milk Bank<small>DAIRY ERP</small></div></div>
    <div className="login-story"><Droplets className="login-drop" size={132} strokeWidth={0.65}/><h1>Manage your dairy operations</h1><p>Access your branches, milk collections and settlement records from one workspace.</p></div>
    <div className="login-foot"><ShieldCheck size={17}/> Authorized users only</div></aside>
    <div className="login-content"><div className="login-top"><LanguageSelect/></div><div className="login-card">
    {mode && <button className="text-button" onClick={() => choose(null)}><ArrowLeft size={16}/> Back to sign in</button>}
    <h1>{title}</h1><p className="muted-text">{mode ? 'Complete the steps below for your account.' : 'Sign in with your Admin, Branch, Employee or Farmer ID.'}</p>
    {notice && <p className="notice">{notice}</p>}
    {mode ? <Assistance key={mode} mode={mode}/> : <>
    <form className="form login-form" noValidate onSubmit={form.handleSubmit(async ({ organization_id, login_id, password, proof, kind }) => {
      setError(undefined)
      try { await login({ organization_id, login_id, password, ...(proof ? { [kind]: proof } : {}) }) }
      catch (problem) { setError(problem); form.resetField('password'); form.resetField('proof') }
    })}>
      <div className="field"><label htmlFor="organization">{t('Organization ID')}</label><input id="organization" autoComplete="off" {...form.register('organization_id')}/>{form.formState.errors.organization_id && <small className="field-error">Enter the organization UUID supplied by your administrator.</small>}</div>
      <div className="field"><label htmlFor="login-id">{t('Login ID')}</label><input id="login-id" autoComplete="username" {...form.register('login_id')}/>{form.formState.errors.login_id && <small className="field-error">Enter your login ID.</small>}</div>
      <div className="field"><label htmlFor="password">{t('Password')}</label><div className="password-field"><input id="password" type={visible ? 'text' : 'password'} autoComplete="current-password" {...form.register('password')}/><button type="button" className="icon-button" aria-label={visible ? 'Hide password' : 'Show password'} onClick={() => show(!visible)}>{visible ? <EyeOff size={17}/> : <Eye size={17}/>}</button></div>{form.formState.errors.password && <small className="field-error">Enter your password.</small>}</div>
      {verify ? <div className="field"><label htmlFor="verify-kind">Verification method</label><select id="verify-kind" {...form.register('kind')}><option value="totp">Authenticator code</option><option value="recovery_code">Recovery code</option></select>
        <label htmlFor="proof">Verification code</label><input id="proof" autoComplete="one-time-code" {...form.register('proof')}/></div> :
        <button type="button" className="text-button" onClick={() => toggleVerify(true)}>Use an authenticator or recovery code</button>}
      <ErrorNotice error={error}/><button type="submit" className="button primary login-submit" disabled={form.formState.isSubmitting}>{t('Sign in')}<ArrowRight size={17}/></button>
    </form>
    <div className="login-links"><button onClick={() => choose('first')}>First-time sign in</button><button onClick={() => choose('recovery')}>Forgot password?</button><button onClick={() => choose('mfa')}>Set up MFA</button></div>
    </>}</div></div>
  </main>
}
