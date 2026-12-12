import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Printer } from 'lucide-react'
import { useAction } from '../../app/actions'
import { useSession } from '../../app/session'
import { Operation } from '../../components/Operation'
import { Badge, choice, Details, ErrorNotice, FieldsForm, Loading, Modal, Section } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import type { Payment } from '../../types/domain'
import { inr, pendingOperation } from '../../utils/format'
import { syntheticNotice } from '../settlements/Settlements'

function Execute({path,etag,retry}: {path:string;etag?:string;retry:boolean}) {
  const run = useAction()
  const { user } = useSession()
  const [open,setOpen] = useState(false)
  const previous = useRef<string>(undefined)
  const title = retry ? 'Retry verified failure' : 'Execute simulated payment'
  return <><button className="button primary" onClick={()=>setOpen(true)}>{title}</button>{open &&
    <Modal title={title} close={()=>setOpen(false)}><p>{syntheticNotice} If the outcome is uncertain, reconcile before taking any further action.</p>
      <FieldsForm compact fields={[{name:'scenario',label:'Simulated provider outcome',options:choice(['success','failed','pending','timeout','unknown','duplicate','mismatch'])}]}
        defaults={{scenario:'success'}} label="Confirm simulated execution" submit={async values=>{
          if (previous.current && previous.current !== values.scenario) throw new Error('Keep the original provider scenario and verify the payment status.')
          previous.current = values.scenario
          const intent = await pendingOperation(user!.account_id,path,values)
          await run({path,etag,body:values,operation:intent.key,fresh:true})
          intent.complete()
          previous.current = undefined
          setOpen(false)
        }}/></Modal>}</>
}
export function PaymentDetail({own = false}: {own?:boolean}) {
  const { id } = useParams()
  const { user } = useSession()
  const { portal } = useWorkspace()
  const path = '/payments/requests/' + id
  const query = useResource<Payment>(own ? undefined : path)
  const row = query.data?.data
  const receipt = useResource<Payment>(own || row?.status === 'posted' ? path + '/receipt' : undefined)
  const etag = query.data?.etag
  const value = receipt.data?.data
  return <><PageTitle title={own ? 'Verified simulated payment receipt':'Payment details'} detail={syntheticNotice} actions={!own && <button className="button secondary"
      disabled={query.isFetching} onClick={()=>void query.refetch()}>Refresh payment</button>}/>
    <ErrorNotice error={query.error || receipt.error}/>{(query.isLoading || receipt.isLoading) && <Loading/>}
    {row && <Section title="Payment request" tools={<Badge value={row.status}/>}>
      <Details values={{ID:row.id, Amount:inr(row.amount), Settlement:<Link to={'/settlements/' + row.settlement_id}>{row.settlement_id}</Link>}}/>
      {['processing','reconciliation_required'].includes(row.status) && <p className="offline">Provider outcome requires reconciliation. Do not submit another payment.</p>}
      <div className="actions">
        {row.status === 'pending_second' && portal.screens.second_authorization && <Operation title="Second authorization" path={path + '/second-authorize'} etag={etag} fresh/>}
        {user?.role_code === 'R01' && row.status === 'second_authorized' && <Execute key="execute" path={path + '/execute'} etag={etag} retry={false}/>}
        {user?.role_code === 'R01' && row.status === 'failed' && <Execute key="retry" path={path + '/retry-request'} etag={etag} retry/>}
        {user?.role_code === 'R01' && ['processing','reconciliation_required'].includes(row.status) &&
          <Operation title="Reconcile payment" path={path + '/reconcile'} etag={etag} fresh/>}
      </div></Section>}
    {value && <section className="panel receipt"><h2>Shree Milk Bank</h2><p>Verified simulated payment receipt</p><p>{syntheticNotice}</p>
      <Details values={{Receipt:value.receipt_number, Amount:inr(value.amount), Posted:value.posted_at, Journal:value.journal_id}}/>
      <button className="button secondary no-print" onClick={()=>window.print()}><Printer size={16}/> Print receipt</button>
    </section>}</>
}
