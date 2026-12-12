import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Search } from 'lucide-react'
import { useSession } from '../../app/session'
import { Operation, nonblank } from '../../components/Operation'
import { Badge, DataTable, Details, Empty, ErrorNotice, Loading, Section, type Field } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { params } from '../../services/api'
import { collectionColumns } from "../collections/Collections"
import type { Branch, Collection, Farmer } from '../../types/domain'

const location: Field[] = [
  { name: 'address', label: 'Address' }, { name: 'village', label: 'Village' },
  { name: 'taluka', label: 'Taluka', required: false }, { name: 'district', label: 'District', required: false },
  { name: 'state', label: 'State' },
]
const defineBranch: Field[] = [
  { name: 'name', label: 'Branch name' }, { name: 'contact', label: 'Contact number', pattern: /^\+[1-9]\d{7,14}$/ },
  ...location.map(field => field.name === 'district' ? { ...field, required: true } : field),
]
function SearchBar({ set }: { set: (value: string) => void }) {
  return <form className="search-bar" onSubmit={e => { e.preventDefault(); set(String(new FormData(e.currentTarget).get('q') ?? '').trim()) }}>
    <Search size={18}/><input name="q" aria-label="Search by code or name" placeholder="Search by code or name"/><button className="button secondary">Search</button>
  </form>
}
export function BranchesPage() {
  const { user } = useSession()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [after, setAfter] = useState('')
  const result = useResource<Branch[]>('/branches' + params({ q: query, after, limit: '50' }))
  const rows = result.data?.data ?? []
  return <>
    <PageTitle title="Branches" detail="Manage your dairy collection network." actions={user?.role_code === 'R01' && <Operation title="New branch" path="/branches" fields={defineBranch} fresh payload={nonblank} after={data => navigate('/branches/' + (data as Branch).id)}/>}/>
    <Section title="Branch directory" tools={<SearchBar set={value => { setQuery(value); setAfter('') }}/>}>
      <ErrorNotice error={result.error}/>{result.isPending ? <Loading/> : <DataTable rows={rows} columns={[
        { title: 'Branch', cell: row => <Link to={'/branches/' + row.id}><strong>{row.name}</strong><small className="cell-caption">{row.code}</small></Link> },
        { title: 'Location', cell: row => [row.village, row.district].filter(Boolean).join(', ') || '—' },
        { title: 'Contact', cell: row => row.contact || '—' }, { title: 'Status', cell: row => <Badge value={row.active ? 'active' : 'inactive'}/> },
      ]} onPageEnd={rows.length === 50 ? <button className="button secondary" onClick={() => setAfter(rows.at(-1)!.id)}>Load next set</button> : after ? <button className="button secondary" onClick={() => setAfter('')}>First set</button> : undefined}/>}</Section>
  </>
}
export function BranchDetail() {
  const { id } = useParams()
  const { user } = useSession()
  const data = useResource<Branch>('/branches/' + id)
  const shifts = useResource<{ id: string; name: string }[]>(data.data ? '/branches/' + id + '/shifts' : undefined)
  const facilities = useResource<{ id: string; name: string; code: string; active: boolean }[]>(data.data ? '/branches/' + id + '/facilities' : undefined)
  if (data.isPending) return <Loading/>
  if (!data.data) return <ErrorNotice error={data.error}/>
  const { data: branch, etag } = data.data
  const path = '/branches/' + branch.id
  const defaults = Object.fromEntries(defineBranch.map(f => [f.name, String(branch[f.name as keyof Branch] ?? '')]))
  return <>
    <PageTitle title={branch.name} detail={branch.code} actions={<Badge value={branch.active ? 'active' : 'inactive'}/>}/>
    <Section title="Branch details"><Details values={{ Contact: branch.contact, Address: branch.address, Village: branch.village, Taluka: branch.taluka, District: branch.district, State: branch.state, Version: branch.version, ...(user?.role_code === 'R01' && { 'Manager account': branch.manager_account_id ?? 'Unassigned' }) }}/>
      {user?.role_code === 'R01' && <div className="actions padded">
        <Operation title="Edit branch" path={path} fields={defineBranch} defaults={defaults} method="PATCH" etag={etag} fresh payload={nonblank}/>
        <Operation title={branch.active ? 'Deactivate branch' : 'Activate branch'} path={path + (branch.active ? '/deactivate' : '/activate')} danger={branch.active} fresh explain="This changes whether the branch can operate."/>
        {branch.manager_account_id
          ? <Operation title="Replace manager" path={path + '/replace-manager'} fields={[{ name: 'account_id', label: 'New manager account UUID' }]} fresh danger explain="The previous manager loses access to this branch and their active sessions are revoked."/>
          : <Operation title="Assign manager" path={path + '/assign-manager'} fields={[{ name: 'account_id', label: 'Manager account UUID' }]} fresh/>}
      </div>}</Section>
    <div className="dashboard-grid"><Section title="Collection shifts"><ErrorNotice error={shifts.error}/>{shifts.isLoading ? <Loading/> : <DataTable rows={shifts.data?.data ?? []} columns={[{ title: 'Configured shift', cell: s => s.name }]}/>}</Section>
      <Section title="Facilities"><ErrorNotice error={facilities.error}/><DataTable rows={facilities.data?.data ?? []} columns={[{ title: 'Facility', cell: f => f.name }, { title: 'Code', cell: f => f.code }, { title: 'Status', cell: f => <Badge value={f.active ? 'active' : 'inactive'}/> }]}/></Section></div>
  </>
}
const routine: Field[] = [{ name: 'name', label: 'Full name' }, ...location]
const milk = [{ value: 'cow', label: 'Cow' }, { value: 'buffalo', label: 'Buffalo' }, { value: 'both', label: 'Cow and buffalo' }]
const bankFields: Field[] = [
  { name: 'account_holder', label: 'Account holder' }, { name: 'bank_name', label: 'Bank name' },
  { name: 'account_number', label: 'Account number', pattern: /^\d{6,24}$/ }, { name: 'ifsc', label: 'IFSC', pattern: /^[A-Za-z]{4}0[A-Za-z0-9]{6}$/ },
]
export function FarmersPage() {
  const { portal, branch } = useWorkspace()
  const { user } = useSession()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [after, setAfter] = useState('')
  const result = useResource<Farmer[]>('/farmers' + params({ q: query, after, limit: '50' }))
  const rows = result.data?.data ?? []
  const fields: Field[] = [
    { name: 'branch_id', label: 'Branch', options: portal.branches.map(b => ({ value: b.id, label: b.name })) },
    ...routine, { name: 'registered_phone', label: 'Synthetic registered phone', pattern: /^\+[1-9]\d{7,14}$/ },
    { name: 'alternative_phone', label: 'Alternative phone', required: false, pattern: /^\+[1-9]\d{7,14}$/ },
    { name: 'milk', label: 'Milk type', options: milk },
    ...bankFields.map(f => ({ ...f, required: false })),
  ]
  return <>
    <PageTitle title="Farmers" detail="Registration and verification within your assigned scope." actions={['R01', 'R03'].includes(user?.role_code ?? '') && <Operation
      title="Register farmer" path="/farmers" fields={fields} defaults={{ branch_id: branch?.id ?? '' }} fresh explain="Synthetic registration uses the development phone simulator."
      payload={values => {
        const { milk: type, account_holder, bank_name, account_number, ifsc, ...details } = values
        const bank = { account_holder, bank_name, account_number, ifsc }
        const supplied = Object.values(bank).filter(Boolean).length
        if (supplied && supplied !== 4) throw new Error('Complete all four bank fields or leave them all empty.')
        return { ...nonblank(details), milk_types: type === 'both' ? ['cow', 'buffalo'] : [type], ...(supplied ? { bank } : {}) }
      }} after={data => navigate('/farmers/' + (data as Farmer).id)}/>}/>
    <Section title="Farmer directory" tools={<SearchBar set={value => { setQuery(value); setAfter('') }}/>}>
      <ErrorNotice error={result.error}/>{result.isPending ? <Loading/> : <DataTable rows={rows} columns={[
        { title: 'Farmer', cell: row => <Link to={'/farmers/' + row.id}><strong>{row.name}</strong><small className="cell-caption">{row.code}</small></Link> },
        { title: 'Branch', cell: row => portal.branches.find(b => b.id === row.branch_id)?.name ?? 'Assigned branch' },
        { title: 'Village', cell: row => row.village || '—' }, { title: 'Status', cell: row => <Badge value={row.status}/> },
      ]} onPageEnd={rows.length === 50 ? <button className="button secondary" onClick={() => setAfter(rows.at(-1)!.id)}>Load next set</button> : after ? <button className="button secondary" onClick={() => setAfter('')}>First set</button> : undefined}/>}</Section>
  </>
}
export function FarmerDetail({ own = false }: { own?: boolean }) {
  const { id } = useParams()
  const { user } = useSession()
  const { portal } = useWorkspace()
  const result = useResource<Farmer>(own ? '/farmers/me' : '/farmers/' + id)
  const target = result.data?.data
  const history = useResource<Collection[]>(!own && portal.screens.collections && target
    ? '/collections' + params({branch_id:target.branch_id,farmer_id:target.id}) : undefined)
  if (result.isPending) return <Loading/>
  if (!result.data) return <><ErrorNotice error={result.error}/><Empty text="Farmer profile unavailable."/></>
  const { data: farmer, etag } = result.data
  const path = '/farmers/' + farmer.id
  const management = !own && ['R01', 'R03'].includes(user?.role_code ?? '')
  const defaults = Object.fromEntries(routine.map(f => [f.name, String(farmer[f.name as keyof Farmer] ?? '')]))
  return <>
    <PageTitle title={own ? 'My profile' : farmer.name} detail={farmer.code} actions={<Badge value={farmer.status}/>}/>
    <Section title="Farmer details"><Details values={{ Name: farmer.name, Branch: portal.branches.find(b => b.id === farmer.branch_id)?.name, Village: farmer.village, District: farmer.district, State: farmer.state, 'Registered on': farmer.registration_date, 'Milk types': farmer.milk_types.join(', '), 'Bank account': farmer.bank_account_masked }}/>
      <div className="actions padded">
        {management && farmer.status !== 'inactive' && <Operation title="Edit routine details" path={path} method="PATCH" etag={etag} fields={routine} defaults={defaults} fresh payload={nonblank}/>}
        {management && farmer.status === 'pending' && <Operation title="Verify farmer" path={path + '/verify'} fields={[{ name: 'reference', label: 'Verification reference' }]} fresh explain="An independent reviewer must check the registration. Secure document upload is unavailable."/>}
        {management && farmer.status === 'verified' && <Operation title="Activate farmer" path={path + '/activate'} fresh/>}
        {user?.role_code === 'R01' && farmer.status === 'active' && <Operation title="Deactivate farmer" path={path + '/deactivate'} fresh danger explain="The farmer’s login and active sessions will be revoked."/>}
        {user?.role_code === 'R03' && farmer.status === 'active' && <Operation title="Request transfer" path={path + '/transfer-requests'} fields={[
          { name: 'target_branch_id', label: 'Target branch UUID' }, { name: 'reason', label: 'Reason' },
        ]} fresh explain="This submits a pending request. The branch will not change immediately."/>}
        {['R03', 'R11'].includes(user?.role_code ?? '') && farmer.status === 'active' && <Operation title="Request bank change" path={path + '/bank-change-requests'} fields={bankFields} fresh payload={v => ({ bank: v })} explain="This requests review of new banking details. The current account stays unchanged."/>}
        {own && portal.screens.own_finance && <Link className="button secondary" to="/passbook">Open passbook</Link>}
        {!own && portal.screens.settlements && <Link className="button secondary" to={'/farmers/' + farmer.id + '/statement'}>Open statement</Link>}
        {!own && portal.screens.settlements && <Link className="button secondary" to={'/farmers/' + farmer.id + '/passbook'}>Open passbook</Link>}
      </div>
    </Section>
    {!own && portal.screens.collections && <Section title="Collection history"><ErrorNotice error={history.error}/>
      {history.isLoading ? <Loading/> : <DataTable rows={history.data?.data ?? []} columns={collectionColumns('/collections')}/>}
    </Section>}
  </>
}
