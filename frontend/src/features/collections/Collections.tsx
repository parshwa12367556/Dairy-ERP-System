import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Printer, RefreshCw } from 'lucide-react'
import { useSession } from '../../app/session'
import { useAction } from '../../app/actions'
import { Badge, choice, DataTable, Details, Empty, ErrorNotice, FieldsForm, Loading, Section, type Field } from '../../components/ui'
import { Operation, nonblank } from '../../components/Operation'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { api, params } from '../../services/api'
import type { Collection, Receipt, Summary } from '../../types/domain'
import { businessDate, human, inr, pendingOperation } from '../../utils/format'

export const decimalPattern = /^\d{1,12}(\.\d{1,6})?$/
const milk = { name: 'milk_type', label: 'Milk type', options: choice(['cow', 'buffalo']) }
const quantity: Field[] = [{ name: 'quantity', label: 'Quantity', pattern: decimalPattern }, { name: 'unit', label: 'Unit', options: [{ value: 'L', label: 'Litres' }, { value: 'kg', label: 'Kilograms' }] }]
const shift = { name: 'shift', label: 'Shift', options: choice(['morning', 'evening']) }
const dateField = { name: 'date', label: 'Date', type: 'date' }
export const readingFields: Field[] = [
  { name: 'fat', label: 'FAT %', pattern: decimalPattern },
  { name: 'snf', label: 'SNF %', required: false, pattern: decimalPattern },
  { name: 'clr', label: 'CLR', required: false, pattern: decimalPattern },
  { name: 'lactometer', label: 'Lactometer', required: false, pattern: decimalPattern },
  { name: 'density', label: 'Density (kg/L)', required: false, pattern: decimalPattern },
  { name: 'temperature', label: 'Temperature (°C)', required: false },
  { name: 'acidity', label: 'Acidity', required: false, pattern: decimalPattern },
  { name: 'added_water', label: 'Added water test', options: [{ value: 'false', label: 'Negative' }, { value: 'true', label: 'Positive' }] },
  { name: 'adulteration', label: 'Adulteration test', options: [{ value: 'false', label: 'Negative' }, { value: 'true', label: 'Positive' }] },
  { name: 'evidence', label: 'Evidence reference' },
]
export function readingsPayload(data: Record<string, string>) {
  if (!data.snf && !data.clr) throw new Error('Enter SNF or a CLR reading.')
  return { ...nonblank(data), added_water: data.added_water === 'true', adulteration: data.adulteration === 'true' }
}
export function collectionColumns(link: string) {
  return [
    { title: 'Collection', cell: (row: Collection) => <Link to={link + '/' + row.id}>{row.receipt_number ?? row.id.slice(0, 8)}</Link> },
    { title: 'Date', cell: (row: Collection) => row.date }, { title: 'Shift', cell: (row: Collection) => human(row.shift) },
    { title: 'Milk type', cell: (row: Collection) => human(row.milk_type) },
    { title: 'Quantity', cell: (row: Collection) => row.quantity + ' ' + row.unit },
    { title: 'Status', cell: (row: Collection) => <Badge value={row.status}/> },
  ]
}
export function CollectionsPage() {
  const { branch } = useWorkspace()
  const navigate = useNavigate()
  const run = useAction()
  const { user } = useSession()
  const [date, setDate] = useState(businessDate)
  const [form, show] = useState(false)
  const [farmerSearch, setFarmerSearch] = useState('')
  const entries = useResource<Collection[]>(branch && '/collections' + params({ branch_id: branch.id, date }))
  const summary = useResource<Summary>(branch && '/collections/summary' + params({ branch_id: branch.id, date }))
  const farmers = useResource<{id:string;code:string;name:string}[]>(branch && form
    ? '/portal/collections/farmers' + params({branch_id:branch.id,q:farmerSearch}) : undefined)
  const shifts = useResource<{name:string;id:string | null;status:string}[]>(branch
    ? '/portal/collections/shifts' + params({branch_id:branch.id,date}) : undefined)
  if (!branch) return <Empty text="You have no assigned branch."/>
  const rows = (entries.data?.data ?? []).filter(row => row.date === date)
  const candidates = farmers.data?.data ?? []
  return <>
    <PageTitle title="Collections" detail={branch.name} actions={<button className="button primary" onClick={() => show(!form)}>{form ? 'Close form' : 'New collection'}</button>}/>
    <Section title="Shift controls" tools={<label className="date-filter">Date<input type="date" value={date} onChange={e => { if (e.target.value) setDate(e.target.value) }}/></label>}>
      <div className="actions padded"><Operation title="Open shift" path="/collections/shifts/open" fields={[dateField, shift]} defaults={{ date, shift: 'morning' }} payload={v => ({ ...v, branch_id: branch.id })} fresh/>
        {shifts.data?.data.filter(row=>row.status === 'open' && row.id).map(row=><Operation key={row.id}
          title={'Close ' + row.name + ' shift'} path={'/collections/shifts/' + row.id + '/close'} fresh
          explain="Unfinished drafts, reviews and accepted collections must be completed before closing."/>)}
        {shifts.data?.data.map(row => <span key={row.name}>{human(row.name)} <Badge value={row.status}/></span>)}
        <ErrorNotice error={shifts.error}/>
      </div>
      <ErrorNotice error={summary.error}/>{summary.data && <Details values={{ 'Eligible value': inr(summary.data.data.eligible_amount), Finalized: summary.data.data.counts.finalized, Held: summary.data.data.counts.held, Rejected: summary.data.data.counts.rejected }}/>}
    </Section>
    {form && <Section title="New collection" detail="Search for a farmer, then record the measured quantity.">
      <form className="search-bar padded" onSubmit={e => { e.preventDefault(); setFarmerSearch(String(new FormData(e.currentTarget).get('farmer') ?? '').trim()) }}>
        <input name="farmer" aria-label="Find farmer" placeholder="Farmer ID or name"/><button className="button secondary">Find farmer</button></form>
      <ErrorNotice error={farmers.error}/>
      {!candidates.length && !farmers.isLoading && !farmers.error && <Empty text="No eligible farmers found."/>}
      {candidates.length > 0 && <div className="padded"><FieldsForm key={branch.id + farmerSearch} fields={[
        { name: 'farmer_id', label: candidates.length ? 'Farmer' : 'Farmer UUID', ...(candidates.length ? { options: candidates.map(f => ({ value: f.id, label: f.code + ' · ' + f.name })) } : {}) },
        dateField, shift, milk, ...quantity,
      ]} defaults={{ date, shift: 'morning', milk_type: 'cow', unit: 'L' }} label="Save draft" submit={async values => {
        if (!(Number(values.quantity) > 0)) throw new Error('Quantity must be greater than zero.')
        const payload = { ...values, branch_id: branch.id }
        const intent = await pendingOperation(user!.account_id, 'collection', payload)
        const saved = await run({ path: '/collections', body: payload, operation: intent.key }) as Collection
        intent.complete()
        navigate('/collections/' + saved.id)
      }}/></div>}</Section>}
    <Section title="Daily collections" detail="Selected date within the latest records returned by the server.">
      <ErrorNotice error={entries.error}/>{entries.isPending ? <Loading/> : <DataTable rows={rows} columns={collectionColumns('/collections')}/>}</Section>
  </>
}
export function PrintReceipt({ value, branchName }: { value: Receipt; branchName?: string }) {
  return <article className="panel receipt"><div className="receipt-heading"><div><strong>Shree Milk Bank</strong><p>{branchName ?? value.branch_name ?? 'Assigned branch'}</p></div><Badge value={value.status}/></div>
    <h2>{value.receipt_type === 'synthetic_finalized' ? 'Finalized synthetic receipt' : 'Provisional collection receipt'}</h2>
    <Details values={{ Receipt: value.receipt_number, Farmer: value.farmer_code + ' · ' + value.farmer_name, Date: value.date, Shift: human(value.shift), 'Milk type': human(value.milk_type), Quantity: value.quantity + ' ' + value.unit, 'FAT %': value.fat, 'SNF %': value.snf, 'Rate per unit': inr(value.rate), 'Eligible value': inr(value.payable) }}/>
    <p className="notice">Development record. No real payment is represented.</p><button className="button secondary no-print" onClick={() => window.print()}><Printer size={17}/> Print receipt</button>
  </article>
}
export function CollectionDetail() {
  const { id } = useParams()
  const { portal } = useWorkspace()
  const item = useResource<Collection>('/collections/' + id)
  const receipt = useResource<Receipt>(item.data ? '/collections/' + id + '/receipt' : undefined)
  const [preview, setPreview] = useState<string>()
  if (item.isPending) return <Loading/>
  if (!item.data) return <ErrorNotice error={item.error}/>
  const { data, etag } = item.data
  const route = '/collections/' + data.id
  return <>
    <PageTitle title="Collection details" detail={data.date + ' · ' + human(data.shift)} actions={<div className="actions"><Badge value={data.status}/>
      <button className="button secondary" disabled={item.isFetching} onClick={()=>{
        void item.refetch()
        if (receipt.data) void receipt.refetch()
      }}><RefreshCw size={16}/> Refresh collection</button></div>}/>
    <Section title="Collection record"><Details values={{ Quantity: data.quantity + ' ' + data.unit, 'Milk type': human(data.milk_type), Version: data.version }}/><div className="actions padded">
      {data.status === 'draft' && <Operation title="Edit draft quantity" path={route} method="PATCH" etag={etag} fields={quantity} defaults={{ quantity: data.quantity, unit: data.unit }}/>}
      {['draft', 'held'].includes(data.status) && <Operation title="Record quality readings" path={route + '/quality-readings'} fields={readingFields} payload={readingsPayload} etag={etag} explain="Recording these readings submits the sample for independent review."/>}
      {data.status === 'accepted' && <Operation title="Finalize synthetic collection" path={route + '/finalize'} etag={etag} fresh explain="Only an accepted collection with an applicable approved synthetic rate can finalize."/>}
      {data.status === 'finalized' && ['correction', 'cancellation'].map(kind => <Operation key={kind} title={'Request ' + kind} path={route + '/' + kind + '-requests'} fields={[{ name: 'reason', label: 'Reason' }]} fresh explain="Creates a pending request. The original posted record remains unchanged."/>)}
    </div></Section>
    {portal.screens.pricing && ['draft', 'review', 'accepted'].includes(data.status) && <Section title="Pricing preview" detail="Calculated by the approved synthetic backend rate.">
      <div className="padded"><FieldsForm fields={readingFields.slice(0, 3)} label="Calculate preview" submit={async values => {
        const result = await api<{ amount: string }>('/pricing/calculate', { method: 'POST', body: { ...nonblank(values), branch_id: data.branch_id, date: data.date, milk_type: data.milk_type, quantity: data.quantity, unit: data.unit } })
        setPreview(result.data.amount)
      }}/>{preview && <p role="status">Provisional value: <strong>{inr(preview)}</strong></p>}</div>
    </Section>}
    <Section title="Collection receipt"><ErrorNotice error={receipt.error}/>{receipt.data && <PrintReceipt value={receipt.data.data} branchName={portal.branches.find(b => b.id === data.branch_id)?.name}/>}</Section>
  </>
}
export function OwnCollections() {
  const result = useResource<(Collection & {fat?:string;snf?:string;payable?:string})[]>('/portal/farmer/collections')
  return <><PageTitle title="Collections" detail="Your finalized milk collections."/><Section title="Collection history"><ErrorNotice error={result.error}/>
    {result.isPending ? <Loading/> : <DataTable rows={result.data?.data ?? []} columns={[...collectionColumns('/milk-history'), {title:'FAT %',cell:row=>row.fat}, {title:'SNF %',cell:row=>row.snf}, {title:'Earnings',cell:row=>inr(row.payable)}]}/>}</Section></>
}
export function OwnReceipt() {
  const { id } = useParams()
  const receipt = useResource<Receipt>('/portal/farmer/collections/' + id + '/receipt')
  return <><PageTitle title="Collection receipt"/><Section title="Your receipt"><ErrorNotice error={receipt.error}/>
    {receipt.isPending ? <Loading/> : receipt.data && <PrintReceipt value={receipt.data.data}/>}</Section></>
}
