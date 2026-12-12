import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { Operation } from '../../components/Operation'
import { Badge, DataTable, Details, Empty, ErrorNotice, Loading, Section } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { human, inr } from '../../utils/format'
import { syntheticNotice } from '../settlements/Settlements'

type RecordRow = Record<string,string | null>
type Trial = { accounts: RecordRow[]; debit:string; credit:string; balanced:boolean }
const tabs = ['accounts','journals','ledger','trial-balance'] as const
const labels = {accounts:'Chart of accounts', journals:'Journal entries', ledger:'General ledger', 'trial-balance':'Trial balance'}
const fields = {accounts:['code','name','category'],journals:['id','debit_account','debit','credit_account','credit','reversal_of'],
  ledger:['journal_id','account','side','amount'],'trial-balance':['code','debit','credit']}
export function Accounting() {
  const [tab,setTab] = useState<typeof tabs[number]>('accounts')
  const query = useResource<RecordRow[] | Trial>('/accounting/' + tab)
  const result = query.data?.data
  const trial = result && !Array.isArray(result) ? result : undefined
  return <><PageTitle title="Accounting" detail={syntheticNotice}/><div className="actions tab-list" aria-label="Accounting reports">
    {tabs.map(value=><button key={value} aria-pressed={tab===value} className={'button ' + (tab===value?'primary':'secondary')} onClick={()=>setTab(value)}>{labels[value]}</button>)}</div>
    <Section title={labels[tab]}><ErrorNotice error={query.error}/>{query.isLoading ? <Loading/> : <DataTable rows={Array.isArray(result) ? result : trial?.accounts ?? []}
      columns={fields[tab].map(name=>({title:human(name),cell:(row:RecordRow)=>{
        if (name === 'id' || name === 'journal_id') return <Link to={'/accounting/journals/' + row[name]}>{row[name]?.slice(0,8)}</Link>
        return ['debit','credit','amount'].includes(name) ? inr(row[name]) : row[name]
      }}))}/>}
      {trial && <Details values={{'Total debit':inr(trial.debit),'Total credit':inr(trial.credit),Status:<Badge value={trial.balanced?'balanced':'out_of_balance'}/>}}/>}</Section>
  </>
}
export function Journal() {
  const { id } = useParams()
  const { user } = useSession()
  const { portal } = useWorkspace()
  const [reference,setReference] = useState('')
  const [approved,setApproved] = useState(false)
  const query = useResource<RecordRow[]>('/accounting/journals')
  const row = query.data?.data.find(record=>record.id===id)
  const path = '/accounting/journals/' + id + '/reversal-requests'
  return <><PageTitle title="Journal entry" detail={syntheticNotice}/><ErrorNotice error={query.error}/>
    {query.isLoading ? <Loading/> : row ? <Section title={row.reversal_of ? 'Posted reversal':'Posted journal'}>
      <Details values={{ID:id,'Debit account':row.debit_account,Debit:inr(row.debit),'Credit account':row.credit_account,Credit:inr(row.credit),'Source':row.source_key,'Reversal of':row.reversal_of}}/>
      <div className="actions">{!row.reversal_of && user?.role_code === 'R06' && !reference && <Operation title="Request reversal" path={path} fresh
        fields={[{name:'reason',label:'Reason'}]} after={data=>setReference((data as {id:string}).id)}/>}
        {!row.reversal_of && portal.screens.reverse_journal && !approved && <label>Reversal request ID <input value={reference} onChange={e=>setReference(e.target.value.trim())}/></label>}
        {!row.reversal_of && portal.screens.reverse_journal && !approved && /^[0-9a-f-]{36}$/i.test(reference) &&
          <Operation title="Independently approve reversal" path={path + '/' + reference + '/approve'} fresh after={()=>setApproved(true)}/>}
      </div>{reference && user?.role_code === 'R06' && <p>Reversal request ID <code>{reference}</code>. Share it with the independent approver.</p>}
    </Section> : <Empty text="Journal is outside the available recent register."/>}
  </>
}
