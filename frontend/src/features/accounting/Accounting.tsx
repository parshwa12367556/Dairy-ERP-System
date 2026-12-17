import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { Operation } from '../../components/Operation'
import { Badge, DataTable, Details, Empty, ErrorNotice, Loading, Section } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { human, inr } from '../../utils/format'
import { downloadCsv } from '../../services/api'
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

type BankReconciliation = {
  id: string
  reference: string
  status: string
  period_id: string
  account_id: string | null
  branch_id: string | null
  version: number
  approved: boolean
}
type BankReconciliationSummary = {
  id: string
  status: string
  reconciliation_status: string
  bank_opening_balance: string | null
  bank_closing_balance: string | null
  calculated_movement: string
  matched_total: string
  unmatched_bank_entries: Array<Record<string, string | null>>
  disputed_entries: Array<Record<string, string>>
  ambiguous_entries: Array<Record<string, string>>
  difference: string | null
  approved: boolean
  version: number
  account: { id: string | null; name: string | null; account_reference: string | null; branch_id: string | null }
}

type StatementRow = { code: string; name: string | null; category: string; debit: string; credit: string }
type ProfitAndLoss = {
  accounts: StatementRow[]
  revenue: string
  expenses: string
  gross_profit: string | null
  gross_profit_supported: boolean
  net_profit: string
  unclassified_accounts: string[]
  certification_reason: string
}
type BalanceSheet = {
  accounts: StatementRow[]
  assets: string
  liabilities: string
  equity: string
  equation_supported: boolean
  equation_balanced: boolean
  certification_reason: string | null
  opening_balances_supported: boolean
  unclassified_accounts: string[]
}

type OperationalCollection = { id:string; receipt_number:string; collection_date:string; branch:string; farmer_code:string; farmer_name:string; shift:string; milk_type:string; quantity:string; unit:string; status:string; fat:string|null; snf:string|null; payable:string|null }
type OperationalSettlement = { id:string; cycle_date:string; period_start:string; branch:string; farmer_code:string; farmer_name:string; opening:string; earnings:string; amount:string; status:string }

const tabs = ['accounts', 'journals', 'ledger', 'trial-balance', 'profit-and-loss', 'balance-sheet', 'statement-summary', 'aging', 'bank-reconciliation', 'collection-reports', 'settlement-reports'] as const
const labels = { accounts: 'Chart of accounts', journals: 'Journal entries', ledger: 'General ledger', 'trial-balance': 'Trial balance', 'profit-and-loss': 'Profit and loss', 'balance-sheet': 'Balance sheet', 'statement-summary': 'Policy-gated balances', aging: 'Aging report', 'bank-reconciliation': 'Bank reconciliation', 'collection-reports':'Collection report', 'settlement-reports':'Settlement report' }
const fields = { accounts: ['code', 'name', 'category'], journals: ['id', 'debit_account', 'debit', 'credit_account', 'credit', 'reversal_of'],
  ledger: ['journal_id', 'account', 'side', 'amount'], 'trial-balance': ['code', 'debit', 'credit'] }

export function Accounting() {
  const [tab, setTab] = useState<typeof tabs[number]>('accounts')
  const [reconciliationId, setReconciliationId] = useState<string>()
  const { user } = useSession()
  const { branch } = useWorkspace()
  const genericPath = tab === 'aging' || tab === 'bank-reconciliation'
    || tab === 'profit-and-loss' || tab === 'balance-sheet' || tab === 'statement-summary'
    || tab === 'collection-reports' || tab === 'settlement-reports'
    ? undefined
    : '/accounting/' + tab
  const agingPath = tab === 'aging' ? '/accounting/aging' : undefined
  const profitLossPath = tab === 'profit-and-loss' ? '/accounting/statements/profit-and-loss' : undefined
  const balanceSheetPath = tab === 'balance-sheet' ? '/accounting/statements/balance-sheet' : undefined
  const statementSummaryPath = tab === 'statement-summary' ? '/accounting/statements/summary' : undefined
  const reconciliationPath = tab === 'bank-reconciliation' ? '/accounting/bank-reconciliations' : undefined
  const reconciliationSummaryPath = reconciliationId ? '/accounting/bank-reconciliations/' + reconciliationId + '/summary' : undefined
  const query = useResource<RecordRow[] | Trial>(genericPath)
  const agingQuery = useResource<AgingReport>(agingPath)
  const reconciliationQuery = useResource<BankReconciliation[]>(reconciliationPath)
  const reconciliationSummary = useResource<BankReconciliationSummary>(reconciliationSummaryPath)
  const profitLoss = useResource<ProfitAndLoss>(profitLossPath)
  const balanceSheet = useResource<BalanceSheet>(balanceSheetPath)
  const statementSummary = useResource<Record<string, unknown>>(statementSummaryPath)
  const collectionReports = useResource<{items:OperationalCollection[];next_cursor:string|null;row_count:number}>(
    tab === 'collection-reports' && branch ? '/reports/operational/collections?branch_id=' + branch.id : undefined
  )
  const settlementReports = useResource<{items:OperationalSettlement[];next_cursor:string|null;row_count:number}>(
    tab === 'settlement-reports' && branch ? '/reports/operational/settlements?branch_id=' + branch.id : undefined
  )
  const result = query.data?.data
  const trial = result && !Array.isArray(result) ? result : undefined
  const aging = agingQuery.data?.data

  const tabsBar = (
    <div className="actions tab-list" aria-label="Accounting reports">
      {tabs.map(value => <button key={value} aria-pressed={tab === value} className={'button ' + (tab === value ? 'primary' : 'secondary')} onClick={() => setTab(value)}>{labels[value]}</button>)}
    </div>
  )

  if (tab === 'profit-and-loss') {
    const report = profitLoss.data?.data
    return <>
      <PageTitle title="Accounting" detail={syntheticNotice} />
      {tabsBar}
      <Section title="Profit and loss">
        <ErrorNotice error={profitLoss.error} />
        {profitLoss.isLoading ? <Loading /> : report ? <>
          <Details values={{
            Revenue: inr(report.revenue),
            Expenses: inr(report.expenses),
            'Net profit / loss': inr(report.net_profit),
            Gross: report.gross_profit_supported ? report.gross_profit : 'Unsupported',
            Certification: 'Not certified',
          }} />
          {report.certification_reason && <p className="notice">{report.certification_reason}</p>}
          {report.accounts.length
            ? <DataTable rows={report.accounts} columns={[
                { title: 'Code', cell: row => row.code },
                { title: 'Name', cell: row => row.name ?? 'Unclassified' },
                { title: 'Category', cell: row => row.category },
                { title: 'Debit', cell: row => inr(row.debit) },
                { title: 'Credit', cell: row => inr(row.credit) },
              ]} />
            : <Empty text="No posted entries in the selected period." />}
        </> : <Empty text="Profit and loss unavailable." />}
      </Section>
    </>
  }

  if (tab === 'balance-sheet') {
    const report = balanceSheet.data?.data
    return <>
      <PageTitle title="Accounting" detail={syntheticNotice} />
      {tabsBar}
      <Section title="Balance sheet">
        <ErrorNotice error={balanceSheet.error} />
        {balanceSheet.isLoading ? <Loading /> : report ? <>
          <Details values={{
            Assets: inr(report.assets),
            Liabilities: inr(report.liabilities),
            Equity: inr(report.equity),
            'Accounting equation': report.equation_supported ? (report.equation_balanced ? 'Balanced' : 'Out of balance') : 'Unsupported',
            'Opening balances': report.opening_balances_supported ? 'Supported' : 'Unsupported',
            Certification: 'Not certified',
          }} />
          {report.certification_reason && <p className="notice">{report.certification_reason}</p>}
          {report.accounts.length
            ? <DataTable rows={report.accounts} columns={[
                { title: 'Code', cell: row => row.code },
                { title: 'Name', cell: row => row.name ?? 'Unclassified' },
                { title: 'Category', cell: row => row.category },
                { title: 'Debit', cell: row => inr(row.debit) },
                { title: 'Credit', cell: row => inr(row.credit) },
              ]} />
            : <Empty text="No posted entries at the selected date." />}
        </> : <Empty text="Balance sheet unavailable." />}
      </Section>
    </>
  }

  if (tab === 'statement-summary') {
    const report = statementSummary.data?.data
    return <>
      <PageTitle title="Accounting" detail={syntheticNotice} />
      {tabsBar}
      <Section title="Policy-gated balances">
        <ErrorNotice error={statementSummary.error} />
        {statementSummary.isLoading ? <Loading /> : report ? <>
          <Details values={{
            'Unallocated receipts': String((report.unallocated_customer_receipts as { amount: string }).amount),
            'Supplier liabilities': String((report.supplier_liabilities as { amount: string }).amount),
            'Expense liabilities': String((report.expense_liabilities as { amount: string }).amount),
            'Payroll liabilities': String((report.payroll_liabilities as { amount: string }).amount),
            'Farmer liabilities': String((report.farmer_payment_liabilities as { amount: string }).amount),
            'Statement treatment': 'Unsupported - policy approval required',
          }} />
          <p className="notice">These balances are reported separately and are not included in certified statement totals.</p>
        </> : <Empty text="Financial statement summary unavailable." />}
      </Section>
    </>
  }

  if (tab === 'collection-reports') {
    const report = collectionReports.data?.data
    return <>
      <PageTitle title="Accounting" detail={syntheticNotice} />
      {tabsBar}
      <Section title="Milk collection report">
        <ErrorNotice error={collectionReports.error} />
        {collectionReports.isLoading ? <Loading/> : report ? <>
          {['R01','R02','R03','R12'].includes(user?.role_code ?? '') && branch && (
            <div className="actions padded">
              <button className="button secondary" onClick={() => void downloadCsv('/reports/operational/collections/export?branch_id=' + branch.id, 'milk_collections.csv')}>
                Export authorized CSV
              </button>
            </div>
          )}
          {report.items.length ? <DataTable rows={report.items} columns={[
            {title:'Receipt',cell:row=>row.receipt_number},
            {title:'Date',cell:row=>row.collection_date},
            {title:'Farmer',cell:row=>row.farmer_code+' · '+row.farmer_name},
            {title:'Shift',cell:row=>human(row.shift)},
            {title:'Quantity',cell:row=>row.quantity+' '+row.unit},
            {title:'FAT',cell:row=>row.fat ?? '—'},
            {title:'SNF',cell:row=>row.snf ?? '—'},
            {title:'Status',cell:row=><Badge value={row.status}/>},
          ]}/> : <Empty text="No collection records match the filters."/>}
        </> : <Empty text="Collection report unavailable."/>}
      </Section>
    </>
  }

  if (tab === 'settlement-reports') {
    const report = settlementReports.data?.data
    return <>
      <PageTitle title="Accounting" detail={syntheticNotice} />
      {tabsBar}
      <Section title="Farmer settlement report">
        <ErrorNotice error={settlementReports.error} />
        {settlementReports.isLoading ? <Loading/> : report ? <>
          {['R01','R02','R03','R06','R12'].includes(user?.role_code ?? '') && branch && (
            <div className="actions padded">
              <button className="button secondary" onClick={() => void downloadCsv('/reports/operational/settlements/export?branch_id=' + branch.id, 'farmer_settlements.csv')}>
                Export authorized CSV
              </button>
            </div>
          )}
          {report.items.length ? <DataTable rows={report.items} columns={[
            {title:'Cycle',cell:row=>row.cycle_date},
            {title:'Farmer',cell:row=>row.farmer_code+' · '+row.farmer_name},
            {title:'Branch',cell:row=>row.branch},
            {title:'Opening',cell:row=>inr(row.opening)},
            {title:'Earnings',cell:row=>inr(row.earnings)},
            {title:'Amount',cell:row=>inr(row.amount)},
            {title:'Status',cell:row=><Badge value={row.status}/>},
          ]}/> : <Empty text="No settlement records match the filters."/>}
        </> : <Empty text="Settlement report unavailable."/>}
      </Section>
    </>
  }

  if (tab === 'bank-reconciliation') {
    const reconciliations = reconciliationQuery.data?.data ?? []
    const selected = reconciliationSummary.data?.data
    return (
      <>
        <PageTitle title="Accounting" detail={syntheticNotice} />
        {tabsBar}
        {['R01', 'R06'].includes(user?.role_code ?? '') && (
          <Section title="Synthetic reconciliation setup">
            <div className="actions padded">
              <Operation
                title="Create bank account"
                path="/accounting/bank-accounts"
                fields={[
                  { name: 'name', label: 'Account name' },
                  { name: 'account_reference', label: 'Masked account reference' },
                  { name: 'branch_id', label: 'Branch UUID', required: false },
                ]}
                fresh
              />
              <Operation
                title="Import statement"
                path="/accounting/bank-statements"
                fields={[
                  { name: 'period_id', label: 'Accounting period UUID' },
                  { name: 'account_id', label: 'Bank account UUID' },
                  { name: 'reference', label: 'Statement reference' },
                  { name: 'opening_balance', label: 'Opening balance' },
                  { name: 'closing_balance', label: 'Closing balance' },
                  { name: 'statement_start', label: 'Statement start', type: 'date' },
                  { name: 'statement_end', label: 'Statement end', type: 'date' },
                  { name: 'import_evidence', label: 'Import evidence', required: false },
                ]}
                fresh
              />
              <Operation
                title="Create reconciliation"
                path="/accounting/bank-reconciliations"
                fields={[
                  { name: 'period_id', label: 'Accounting period UUID' },
                  { name: 'account_id', label: 'Bank account UUID' },
                  { name: 'reference', label: 'Reconciliation reference' },
                  { name: 'evidence', label: 'Evidence' },
                  { name: 'branch_id', label: 'Branch UUID', required: false },
                ]}
                fresh
              />
            </div>
          </Section>
        )}
        <Section title="Reconciliations">
          <ErrorNotice error={reconciliationQuery.error} />
          {reconciliationQuery.isLoading ? <Loading /> : reconciliations.length ? (
            <DataTable
              rows={reconciliations}
              columns={[
                { title: 'Reference', cell: row => <button className="button secondary" onClick={() => setReconciliationId(row.id)}>{row.reference}</button> },
                { title: 'Status', cell: row => <Badge value={row.status} /> },
                { title: 'Version', cell: row => String(row.version) },
                { title: 'Approved', cell: row => row.approved ? 'Yes' : 'No' },
              ]}
            />
          ) : <Empty text="No reconciliation records." />}
        </Section>
        {reconciliationId && (
          <Section title="Reconciliation summary">
            <ErrorNotice error={reconciliationSummary.error} />
            {reconciliationSummary.isLoading ? <Loading /> : selected ? (
              <>
                <Details values={{
                  Account: selected.account.name ?? selected.account.account_reference ?? 'Not assigned',
                  Status: <Badge value={selected.reconciliation_status} />,
                  'Opening balance': selected.bank_opening_balance ? inr(selected.bank_opening_balance) : 'Not imported',
                  'Closing balance': selected.bank_closing_balance ? inr(selected.bank_closing_balance) : 'Not imported',
                  Movement: inr(selected.calculated_movement),
                  'Matched total': inr(selected.matched_total),
                  Difference: selected.difference ? inr(selected.difference) : 'Not calculable',
                  'Unmatched bank entries': selected.unmatched_bank_entries.length,
                  Disputed: selected.disputed_entries.length,
                  Ambiguous: selected.ambiguous_entries.length,
                  'Approved': selected.approved ? 'Yes' : 'No',
                }} />
                {reconciliationId && (
                  <div className="actions padded">
                    {['R01', 'R06'].includes(user?.role_code ?? '') && (
                      <>
                        <Operation
                          title="Match statement line"
                          path={'/accounting/bank-reconciliations/' + reconciliationId + '/match'}
                          fields={[
                            { name: 'transaction_id', label: 'Statement line UUID' },
                            { name: 'operation_id', label: 'Idempotency operation UUID' },
                            { name: 'amount', label: 'Matched amount' },
                            { name: 'source_kind', label: 'Source', required: false, options: [
                              { value: 'customer_receipt', label: 'Customer receipt' },
                              { value: 'liability_settlement', label: 'Liability settlement' },
                              { value: 'payment_request', label: 'Payment request' },
                              { value: 'journal', label: 'Journal' },
                              { value: 'unclassified', label: 'Unclassified / ambiguous' },
                            ]},
                            { name: 'source_id', label: 'Source UUID', required: false },
                            { name: 'journal_id', label: 'Journal UUID', required: false },
                          ]}
                          etag={reconciliationSummary.data?.etag}
                          fresh
                        />
                        <Operation
                          title="Mark discrepancy"
                          path={'/accounting/bank-reconciliations/' + reconciliationId + '/discrepancy'}
                          fields={[
                            { name: 'transaction_id', label: 'Statement line UUID' },
                            { name: 'reason', label: 'Reason' },
                          ]}
                          etag={reconciliationSummary.data?.etag}
                          fresh
                        />
                      </>
                    )}
                    {user?.role_code === 'R02' && (
                      <Operation
                        title="Approve reconciliation"
                        path={'/accounting/bank-reconciliations/' + reconciliationId + '/approve'}
                        etag={reconciliationSummary.data?.etag}
                        fresh
                      />
                    )}
                  </div>
                )}
                {selected.ambiguous_entries.length > 0 && <Empty text="Ambiguous matches require review and cannot be automatically approved." />}
              </>
            ) : <Empty text="Select a reconciliation to view its summary." />}
          </Section>
        )}
      </>
    )
  }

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