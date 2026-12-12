import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { Operation, nonblank } from '../../components/Operation'
import { Badge, choice, DataTable, Details, ErrorNotice, FieldsForm, Loading, Section, type Field } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { api, params } from '../../services/api'
import type { Rate } from '../../types/domain'
import { businessDate, inr } from '../../utils/format'
import { decimalPattern } from '../collections/Collections'

const milk: Field = { name: 'milk_type', label: 'Milk type', options: choice(['cow','buffalo']) }
const units = [{ value: 'L', label: 'Litres' }, { value:'kg', label:'Kilograms' }]
const decimal = (name: string, label: string, required = true): Field => ({ name, label, required, pattern: decimalPattern })
const fields: Field[] = [milk, { name:'method', label:'Pricing method', options: choice(['fat_only','fat_snf']) },
  { name:'basis', label:'Unit', options:units }, { name:'start_date', label:'Effective from', type:'date' }, { name:'end_date', label:'Effective until', type:'date', required:false },
  decimal('fat_rate','FAT rate'), decimal('snf_rate','SNF rate'), { name:'precision', label:'Decimal places', type:'number', min:0 },
  { name:'rounding', label:'Rounding', options:choice(['half_up','half_even']) }, { name:'allow_density', label:'Allow density conversion', options:choice(['false','true']) },
  decimal('divisor','CLR divisor',false), decimal('fat_factor','CLR FAT factor',false), decimal('offset','CLR offset',false),
]
type Calculation = { amount: string; rate: string; snf: string | null }
export function Pricing() {
  const { branch, portal } = useWorkspace()
  const { user } = useSession()
  const go = useNavigate()
  const [preview, setPreview] = useState<{ result: Calculation; branch: string }>()
  const [applicable, setApplicable] = useState<{ rate: Rate; branch: string }>()
  const catalog = ['R01','R02'].includes(user?.role_code ?? '')
  const query = useResource<Rate[]>(catalog ? '/pricing/rate-charts' : undefined)
  return <><PageTitle title="Pricing" detail="Synthetic rate charts and backend-calculated estimates." actions={user?.role_code === 'R01' &&
    <Operation title="Create rate chart" path="/pricing/rate-charts" fresh fields={[{name:'branch_id',label:'Branch (blank for organization-wide)',required:false,options:portal.branches.map(b=>({value:b.id,label:b.name}))}, ...fields]}
      defaults={{milk_type:'cow',method:'fat_snf',basis:'L',start_date:businessDate(),precision:'2',rounding:'half_up',allow_density:'false',snf_rate:'0'}}
      payload={({ divisor,fat_factor,offset,precision,allow_density,...values }) => {
        const formula = [divisor,fat_factor,offset]
        if (formula.some(Boolean) && !formula.every(Boolean)) throw new Error('Enter all CLR formula fields.')
        return { ...nonblank(values), precision:Number(precision), allow_density:allow_density === 'true', ...(divisor && {clr_formula:{divisor,fat_factor,offset}}) }
      }} after={data => go('/pricing/' + (data as Rate).id)}/>}/>
    {branch && <Section title="Calculate collection value" detail={branch.name}><FieldsForm key={branch.id} fields={[milk,
      {name:'date',label:'Date',type:'date'}, decimal('quantity','Quantity'), {name:'unit',label:'Unit',options:units},
      decimal('fat','FAT %'), decimal('snf','SNF %',false), decimal('clr','CLR',false), decimal('density','Density (kg/L)',false)]}
      defaults={{milk_type:'cow',date:businessDate(),unit:'L'}} label="Calculate" submit={async values=>{
        setPreview(undefined); setApplicable(undefined)
        const chart = await api<Rate>('/pricing/applicable-rates' + params({branch_id:branch.id,milk_type:values.milk_type,date:values.date}))
        setApplicable({rate:chart.data,branch:branch.id})
        const result = await api<Calculation>('/pricing/calculate',{method:'POST',body:{...nonblank(values),branch_id:branch.id}})
        setPreview({result:result.data,branch:branch.id})
      }}/>
      {applicable?.branch === branch.id && <Details values={{'Applicable rate chart':applicable.rate.id,'Rate method':applicable.rate.method}}/>}
      {preview?.branch === branch.id && <Details values={{'Provisional value':inr(preview.result.amount),Rate:inr(preview.result.rate),SNF:preview.result.snf}}/>}
    </Section>}
    {catalog && <Section title="Rate chart history"><ErrorNotice error={query.error}/>{query.isLoading ? <Loading/> : <DataTable rows={query.data?.data ?? []} columns={[
      {title:'Milk type',cell:row=><Link to={'/pricing/' + row.id}>{row.milk_type}</Link>}, {title:'From',cell:row=>row.start_date},
      {title:'Until',cell:row=>row.end_date}, {title:'Status',cell:row=><Badge value={rateStatus(row)}/>}, {title:'Version',cell:row=>row.version},
    ]}/>}</Section>}</>
}
function rateStatus(rate: Rate) {
  if (rate.status !== 'approved') return rate.status
  return rate.start_date > businessDate() ? 'future' : rate.end_date && rate.end_date <= businessDate() ? 'historical' : rate.status
}
export function RateDetail() {
  const { id } = useParams()
  const { user } = useSession()
  const path = '/pricing/rate-charts/' + id
  const query = useResource<Rate>(['R01','R02'].includes(user?.role_code ?? '') ? path : undefined)
  const row = query.data?.data
  const etag = query.data?.etag
  return <><PageTitle title="Rate chart" detail="Synthetic development pricing"/><ErrorNotice error={query.error}/>
    {query.isLoading && <Loading/>}{row && <Section title={row.milk_type} tools={<Badge value={rateStatus(row)}/>}>
      <Details values={{ Method:row.method, Basis:row.basis, From:row.start_date, Until:row.end_date, 'FAT rate':row.fat_rate, 'SNF rate':row.snf_rate, Version:row.version }}/>
      <div className="actions">{row.status === 'draft' && user?.role_code === 'R01' && <Operation title="Submit rate chart" path={path + '/submit'} etag={etag} fresh/>}
        {row.status === 'submitted' && user?.role_code === 'R02' && <>
          <Operation title="Approve rate chart" path={path + '/approve'} etag={etag} fresh/>
          <Operation title="Reject rate chart" path={path + '/reject'} etag={etag} fresh danger/>
        </>}</div></Section>}</>
}
