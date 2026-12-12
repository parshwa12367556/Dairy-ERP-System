import { useState } from 'react'
import { useAction } from '../app/actions'
import { ErrorNotice, FieldsForm, Modal, type Field } from './ui'
import { useLanguage } from '../localization/i18n'
export function Operation({ title, path, fields = [], defaults, explain, etag, fresh = false, method, payload, after, danger = false }: {
  title: string; path: string; fields?: Field[]; defaults?: Record<string, string>; explain?: string; etag?: string; fresh?: boolean;
  method?: 'POST' | 'PATCH'; payload?: (values: Record<string, string>) => unknown; after?: (data: unknown) => void; danger?: boolean;
}) {
  const [open, toggle] = useState(false)
  const [error, setError] = useState<unknown>()
  const [busy, setBusy] = useState(false)
  const run = useAction()
  const { t } = useLanguage()
  async function submit(values: Record<string, string>) {
    const data = await run({ path, body: payload ? payload(values) : fields.length ? values : undefined, method, etag, fresh })
    toggle(false); after?.(data)
  }
  return <><button className={danger ? 'button danger' : 'button secondary'} onClick={() => { setError(undefined); toggle(true) }}>{t(title)}</button>
    {open && <Modal title={t(title)} close={() => toggle(false)}>{explain && <p className="muted-text">{explain}</p>}
      {fields.length > 0 ? <FieldsForm compact fields={fields} defaults={defaults} submit={submit} label="Continue"/> :
        <><ErrorNotice error={error}/><div className="actions dialog-actions"><button className="button secondary" onClick={() => toggle(false)}>{t('Cancel')}</button>
          <button className={danger ? 'button danger' : 'button primary'} disabled={busy} onClick={async () => {
            setBusy(true); try { await submit({}) } catch (problem) { setError(problem) } finally { setBusy(false) }
          }}>{t('Continue')}</button></div></>}
    </Modal>}</>
}
export const nonblank = (values: Record<string, string>) => Object.fromEntries(Object.entries(values).filter(([, value]) => value.trim() !== ''))
