import { Link, useNavigate, useParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { Operation, nonblank } from '../../components/Operation'
import { Badge, choice, DataTable, Details, Empty, ErrorNotice, Loading, Section } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { params } from '../../services/api'
import type { Farmer, Payment, Settlement, Statement } from '../../types/domain'
import { inr } from '../../utils/format'

export const syntheticNotice = 'Simulated development mode. No funds are transferred.'
const columns = (linked: boolean) => [
  {title:'Cycle', cell:(row: Settlement)=>linked ? <Link to={'/settlements/' + row.id}>{row.cycle_date}</Link> : row.cycle_date},
  {title:'Earnings',cell:(row: Settlement)=>inr(row.earnings)},
  {title:'Net amount',cell:(row: Settlement)=>inr(row.amount)},
  {title:'Status',cell:(row: Settlement)=><Badge value={row.status}/>},
]
export function Settlements() {
  const { branch, portal, setBranch } = useWorkspace()
  const { user } = useSession()
  const navigate = useNavigate()
  const cycles = useResource<{cycle_date:string}[]>(user?.role_code === 'R06' ? '/payments/cycles' : undefined)
  const query = useResource<Settlement[]>('/payments/settlements' + params({branch_id:branch?.id}))
  return <><PageTitle title="Settlements" detail={syntheticNotice} actions={user?.role_code === 'R06' && Boolean(cycles.data?.data.length) &&
    <Operation title="Prepare settlement" path="/payments/settlements" fresh fields={[
      {name:'cycle_date',label:'Settlement cycle',options:cycles.data!.data.map(c=>({value:c.cycle_date,label:c.cycle_date}))},
      {name:'branch_id',label:'Branch for bulk preparation',required:false,options:portal.branches.map(b=>({value:b.id,label:b.name}))},
      {name:'farmer_id',label:'Farmer ID for individual preparation',required:false},
      {name:'period_start',label:'Custom period start',type:'date',required:false},
      {name:'include_overdue',label:'Include overdue earnings',options:choice(['false','true'])},
    ]} defaults={{cycle_date:cycles.data?.data[0]?.cycle_date ?? '',include_overdue:'false'}} payload={({include_overdue,...values})=>{
      if (Boolean(values.branch_id) === Boolean(values.farmer_id)) throw new Error('Choose a branch or enter one farmer ID.')
      return {...nonblank(values),include_overdue:include_overdue === 'true'}
    }} after={data=>{
      if (Array.isArray(data)) {
        const rows = data as Settlement[]
        if (rows.length) setBranch(rows[0].branch_id)
      } else {
        navigate('/settlements/' + (data as Settlement).id)
      }
    }}/>}/>
    <ErrorNotice error={cycles.error}/><Section title="Settlement register" detail={branch?.name}><ErrorNotice error={query.error}/>
      {query.isLoading ? <Loading/> : <DataTable rows={query.data?.data ?? []} columns={columns(true)}/>}
    </Section></>
}
type Detail = Settlement & { allocations: {payable_id:string; amount:string; paid:boolean}[] }
export function SettlementDetail() {
  const { id } = useParams()
  const { user } = useSession()
  const go = useNavigate()
  const { portal } = useWorkspace()
  const path = '/payments/settlements/' + id
  const query = useResource<Detail>(path)
  const row = query.data?.data
  const etag = query.data?.etag
  return <><PageTitle title="Settlement details" detail={syntheticNotice} actions={<button className="button secondary"
      disabled={query.isFetching} onClick={()=>void query.refetch()}>Refresh settlement</button>}/><ErrorNotice error={query.error}/>
    {query.isLoading && <Loading/>}{row && <>
      <Section title={row.cycle_date} tools={<Badge value={row.status}/>}>
        <Details values={{Farmer:<Link to={'/farmers/' + row.farmer_id}>{row.farmer_id}</Link>,'Period start':row.period_start,
          'Opening balance':inr(row.opening),Earnings:inr(row.earnings),'Net settlement':inr(row.amount)}}/>
        <div className="actions">
          {row.status === 'prepared' && user?.role_code === 'R06' && <Operation title="Submit settlement" path={path + '/submit'} etag={etag} fresh/>}
          {row.status === 'submitted' && portal.screens.first_approval && <>
            <Operation title="First approval" path={path + '/approve'} etag={etag} fresh/>
            <Operation title="Reject settlement" path={path + '/reject'} etag={etag} fresh danger/>
          </>}
          {row.status === 'first_approved' && !row.payment_id && user?.role_code === 'R06' &&
            <Operation title="Create payment request" path="/payments/requests" fresh payload={()=>({settlement_id:row.id})}
              after={data=>go('/payments/' + (data as Payment).id)}/>}
          {row.payment_id && <Link className="button secondary" to={'/payments/' + row.payment_id}>Payment details</Link>}
        </div>
      </Section><Section title="Payable allocations"><DataTable rows={row.allocations} columns={[
        {title:'Payable',cell:r=>r.payable_id},{title:'Amount',cell:r=>inr(r.amount)},{title:'Status',cell:r=><Badge value={r.paid ? 'posted':'outstanding'}/>},
      ]}/></Section></>}
  </>
}
export function FarmerStatement({own = false, passbook = false}: {own?:boolean;passbook?:boolean}) {
  const { id } = useParams()
  const profile = useResource<Farmer>(own ? '/farmers/me' : undefined)
  const farmerId = own ? profile.data?.data.id : id
  const query = useResource<Statement>(farmerId ? '/farmers/' + farmerId + (passbook ? '/passbook':'/statement') : undefined)
  const row = query.data?.data
  return <><PageTitle title={passbook ? 'Passbook':'Financial statement'} detail={syntheticNotice}/>
    <ErrorNotice error={profile.error || query.error}/>{(profile.isLoading || query.isLoading) && <Loading/>}
    {row && <><Section title={row.farmer_code}><Details values={{Earnings:inr(row.earnings),'Verified payments':inr(row.verified_paid),Outstanding:inr(row.outstanding)}}/></Section>
      <Section title="Settlement history"><DataTable rows={row.settlements} columns={columns(!own)}/></Section>
      <Section title="Verified simulated payments"><DataTable rows={row.verified_payments} columns={[
        {title:'Payment',cell:payment=><Link to={(own ? '/passbook/receipts/' : '/payments/') + payment.id}>{payment.id.slice(0,8)}</Link>},
        {title:'Amount',cell:payment=>inr(payment.amount)},{title:'Status',cell:payment=><Badge value={payment.status}/>},
      ]}/></Section></>}
    {!row && !profile.isLoading && !query.isLoading && !query.error && !profile.error && <Empty/>}
  </>
}
