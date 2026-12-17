import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { Operation } from '../../components/Operation'
import { Badge, DataTable, Details, Empty, ErrorNotice, Loading, Section } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { human, inr } from '../../utils/format'
import { syntheticNotice } from '../settlements/Settlements'

type RecordRow = Record<string, string | null>
type Trial = { accounts: RecordRow[]; debit: string; credit: string; balanced: boolean }
type AgingBucketCounts = Record<string, number>
type AgingBucketAmounts = Record<string, string>
type AgingItem = {
  source: string
  source_id: string
  original: string
  settled: string
  outstanding: string
  due_date: string | null
  aging_days: number | null
  aging_bucket: string
  currency: string
  as_of: string
  reference?: string | null
  supplier_name?: string
  customer_name?: string
  farmer_name?: string
  employee_name?: string
}
type AgingReport = {
  as_of: string
  currency: string
  summary: {
    accounts_payable: { outstanding: string; item_count: number; buckets: AgingBucketCounts; bucket_amounts: AgingBucketAmounts }
    accounts_receivable: { outstanding: string; item_count: number; buckets: AgingBucketCounts; bucket_amounts: AgingBucketAmounts; verified_receipts: string; allocated_receipts: string; unapplied_receipts: string }
    total_outstanding: string
  }
  items: AgingItem[]
  next_cursor: string | null
}

const tabs = ['accounts', 'journals', 'ledger', 'trial-balance', 'aging'] as const
const labels = { accounts: 'Chart of accounts', journals: 'Journal entries', ledger: 'General ledger', 'trial-balance': 'Trial balance', aging: 'Aging report' }
const fields = { accounts: ['code', 'name', 'category'], journals: ['id', 'debit_account', 'debit', 'credit_account', 'credit', 'reversal_of'],
  ledger: ['journal_id', 'account', 'side', 'amount'], 'trial-balance': ['code', 'debit', 'credit'] }

export function Accounting() {
  const [tab, setTab] = useState<typeof tabs[number]>('accounts')
  const genericPath = tab === 'aging' ? undefined : '/accounting/' + tab
  const agingPath = tab === 'aging' ? '/accounting/aging' : undefined
  const query = useResource<RecordRow[] | Trial>(genericPath)
  const agingQuery = useResource<AgingReport>(agingPath)
  const result = query.data?.data
  const trial = result && !Array.isArray(result) ? result : undefined
  const aging = agingQuery.data?.data

  const tabsBar = (
    <div className="actions tab-list" aria-label="Accounting reports">
      {tabs.map(value => <button key={value} aria-pressed={tab === value} className={'button ' + (tab === value ? 'primary' : 'secondary')} onClick={() => setTab(value)}>{labels[value]}</button>)}
    </div>
  )

  if (tab === 'aging') {
    return (
      <>
        <PageTitle title="Accounting" detail={syntheticNotice} />
        {tabsBar}
        <Section title="Aging report">
          <ErrorNotice error={agingQuery.error} />
          {agingQuery.isLoading ? <Loading /> : aging ? (
            <>
              <Details values={{
                'As of': aging.as_of,
                'Accounts payable': inr(aging.summary.accounts_payable.outstanding) + ' (' + aging.summary.accounts_payable.item_count + ' items)',
                'Accounts receivable': inr(aging.summary.accounts_receivable.outstanding) + ' (' + aging.summary.accounts_receivable.item_count + ' items)',
                'Total outstanding': inr(aging.summary.total_outstanding),
                'Unapplied receipts': inr(aging.summary.accounts_receivable.unapplied_receipts),
              }} />
              {aging.items.length ? (
                <DataTable rows={aging.items} columns={[
                  { title: 'Source', cell: row => row.source },
                  { title: 'Party', cell: row => row.supplier_name ?? row.customer_name ?? row.farmer_name ?? row.employee_name ?? '—' },
                  { title: 'Reference', cell: row => row.reference ?? row.source_id.slice(0, 8) },
                  { title: 'Due date', cell: row => row.due_date ?? '—' },
                  { title: 'Aging', cell: row => row.aging_days == null ? row.aging_bucket : row.aging_bucket + ' (' + row.aging_days + ' days)' },
                  { title: 'Outstanding', cell: row => inr(row.outstanding) },
                ]} />
              ) : <Empty text="No aging items for the selected filters." />}
            </>
          ) : <Empty text="Aging report unavailable." />}
        </Section>
      </>
    )
  }

  return (
    <>
      <PageTitle title="Accounting" detail={syntheticNotice} />
      {tabsBar}
      <Section title={labels[tab]}>
        <ErrorNotice error={query.error} />
        {query.isLoading ? <Loading /> : (
          <DataTable rows={Array.isArray(result) ? result : trial?.accounts ?? []} columns={fields[tab].map(name => ({
            title: human(name),
            cell: (row: RecordRow) => {
              if (name === 'id' || name === 'journal_id') return <Link to={'/accounting/journals/' + row[name]}>{row[name]?.slice(0, 8)}</Link>
              return ['debit', 'credit', 'amount'].includes(name) ? inr(row[name]) : row[name]
            },
          }))} />
        )}
        {trial && <Details values={{ 'Total debit': inr(trial.debit), 'Total credit': inr(trial.credit), Status: <Badge value={trial.balanced ? 'balanced' : 'out_of_balance'} /> }} />}
      </Section>
    </>
  )
}

export function Journal() {
  const { id } = useParams()
  const { user } = useSession()
  const { portal } = useWorkspace()
  const [reference, setReference] = useState('')
  const [approved, setApproved] = useState(false)
  const query = useResource<RecordRow[]>('/accounting/journals')
  const row = query.data?.data.find(record => record.id === id)
  const path = '/accounting/journals/' + id + '/reversal-requests'
  return <><PageTitle title="Journal entry" detail={syntheticNotice} /><ErrorNotice error={query.error} />
    {query.isLoading ? <Loading /> : row ? <Section title={row.reversal_of ? 'Posted reversal' : 'Posted journal'}>
      <Details values={{ ID: id, 'Debit account': row.debit_account, Debit: inr(row.debit), 'Credit account': row.credit_account, Credit: inr(row.credit), 'Source': row.source_key, 'Reversal of': row.reversal_of }} />
      <div className="actions">{!row.reversal_of && user?.role_code === 'R06' && !reference && <Operation title="Request reversal" path={path} fresh
        fields={[{ name: 'reason', label: 'Reason' }]} after={data => setReference((data as { id: string }).id)} />}
        {!row.reversal_of && portal.screens.reverse_journal && !approved && <label>Reversal request ID <input value={reference} onChange={e => setReference(e.target.value.trim())} /></label>}
        {!row.reversal_of && portal.screens.reverse_journal && !approved && /^[0-9a-f-]{36}$/i.test(reference) &&
          <Operation title="Independently approve reversal" path={path + '/' + reference + '/approve'} fresh after={() => setApproved(true)} />}
      </div>{reference && user?.role_code === 'R06' && <p>Reversal request ID <code>{reference}</code>. Share it with the independent approver.</p>}
    </Section> : <Empty text="Journal is outside the available recent register." />}
  </>
}