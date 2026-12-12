import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { AlertCircle, ChevronLeft, ChevronRight, Inbox, X } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { ApiError } from '../../services/api'
import { useLanguage } from '../../localization/i18n'
import { human } from '../../utils/format'

export function Section({ title, detail, tools, children }: { title: string; detail?: string; tools?: ReactNode; children: ReactNode }) {
  return <section className="card"><header className="section-head"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{tools}</header>{children}</section>
}
export function Badge({ value }: { value: string }) {
  const { t } = useLanguage()
  const kind = /rejected|failed|inactive/.test(value) ? 'muted' : /held|pending|review|reconciliation/.test(value) ? 'warning' : /active|finalized|posted|accepted|approved|open/.test(value) ? 'success' : 'neutral'
  return <span className={'badge ' + kind}><i />{t(human(value))}</span>
}
export function ErrorNotice({ error }: { error: unknown }) {
  if (!error) return null
  return <div className="error" role="alert"><AlertCircle size={17}/><span>{error instanceof Error ? error.message : 'The request did not complete.'}{error instanceof ApiError && error.requestId && <small>Request {error.requestId}</small>}</span></div>
}
export function Empty({ text = 'No records to show' }: { text?: string }) {
  return <div className="empty"><Inbox size={23}/><p>{text}</p></div>
}
export function Loading() { return <div aria-label="Loading" role="status" className="loading"><span/><span/><span/></div> }
export function DataTable<T>({ columns, rows, empty, onPageEnd }: {
  columns: { title: string; cell: (row: T) => ReactNode }[]; rows: T[]; empty?: string; onPageEnd?: ReactNode
}) {
  const [page, setPage] = useState(0)
  const size = 8
  const last = Math.max(0, Math.ceil(rows.length / size) - 1)
  const current = Math.min(page, last)
  if (!rows.length) return <Empty text={empty}/>
  return <><div className="table-wrap"><table><thead><tr>{columns.map(c => <th key={c.title} scope="col">{c.title}</th>)}</tr></thead>
    <tbody>{rows.slice(current * size, (current + 1) * size).map((row, index) =>
      <tr key={(row as { id?: string }).id ?? index}>{columns.map(c => <td key={c.title}>{c.cell(row)}</td>)}</tr>)}</tbody>
  </table></div>{(last > 0 || onPageEnd) && <div className="pagination"><small>Showing {current * size + 1}–{Math.min(rows.length, (current + 1) * size)} of {rows.length} loaded</small><div className="actions">
    <button className="icon-button" disabled={current === 0} aria-label="Previous page" onClick={() => setPage(current - 1)}><ChevronLeft size={16}/></button>
    <button className="icon-button" disabled={current === last} aria-label="Next page" onClick={() => setPage(current + 1)}><ChevronRight size={16}/></button>{onPageEnd}</div></div>}</>
}
export function Modal({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => { const node = dialog.current; node?.showModal(); return () => node?.close() }, [])
  return <dialog ref={dialog} aria-labelledby={id} onCancel={e => { e.preventDefault(); close() }}>
    <div className="dialog-head"><h2 id={id}>{title}</h2><button aria-label="Close dialog" className="icon-button" onClick={close}><X size={18}/></button></div>{children}
  </dialog>
}
export type Field = { name: string; label: string; type?: string; required?: boolean; options?: { value: string; label: string }[]; min?: number; pattern?: RegExp; placeholder?: string }
export function FieldsForm({ fields, defaults, submit, label = 'Save', compact }: {
  fields: Field[]; defaults?: Record<string, string>; submit: (values: Record<string, string>) => Promise<unknown>; label?: string; compact?: boolean
}) {
  const { t } = useLanguage()
  const formId = useId()
  const [error, setError] = useState<unknown>()
  const validation = z.record(z.string(), z.string()).superRefine((values, ctx) => {
    fields.forEach(field => {
      const value = values[field.name]?.trim()
      if ((field.required !== false && !value) || (value && field.min && value.length < field.min) || (value && field.pattern && !field.pattern.test(value))) {
        ctx.addIssue({ code: 'custom', path: [field.name], message: value ? 'Check this value.' : 'Required.' })
      }
    })
  })
  const { register, handleSubmit, formState: { errors, isSubmitting }, setError: fieldError } = useForm<Record<string, string>>({
    resolver: zodResolver(validation), defaultValues: defaults,
  })
  return <form className={compact ? 'form compact' : 'form'} onSubmit={handleSubmit(async values => {
    setError(undefined)
    try { await submit(values) }
    catch (problem) {
      if (problem instanceof ApiError && problem.fields) Object.entries(problem.fields).forEach(([name, message]) => fieldError(name, { message }))
      setError(problem)
    }
  })} noValidate>
    <div className="form-grid">{fields.map(field => {
      const key = formId + field.name
      return <div key={field.name} className="field"><label htmlFor={key}>{t(field.label)}{field.required === false && <small>Optional</small>}</label>
      {field.options ? <select id={key} aria-invalid={!!errors[field.name]} {...register(field.name)}>
        <option value="">Select {t(field.label).toLowerCase()}</option>{field.options.map(option => <option key={option.value} value={option.value}>{t(option.label)}</option>)}
      </select> : <input id={key} type={field.type ?? 'text'} placeholder={field.placeholder} autoComplete={field.type === 'password' ? 'off' : undefined}
        aria-invalid={!!errors[field.name]} aria-describedby={errors[field.name] ? key + '-error' : undefined} {...register(field.name)} />}
      {errors[field.name] && <small className="field-error" id={key + '-error'}>{errors[field.name]?.message}</small>}</div>
    })}</div>
    <ErrorNotice error={error}/><button className="button primary" disabled={isSubmitting || !navigator.onLine}>{isSubmitting ? 'Working…' : t(label)}</button>
  </form>
}
export const choice = (values: string[]) => values.map(value => ({ value, label: human(value) }))
export function Details({ values }: { values: Record<string, ReactNode> }) {
  return <dl className="details">{Object.entries(values).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v ?? '—'}</dd></div>)}</dl>
}
