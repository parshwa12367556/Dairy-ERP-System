import { useState } from 'react'
import { Activity, Building2, Droplet, IndianRupee, Users } from 'lucide-react'
import { Badge, DataTable, Empty, ErrorNotice, Loading, Section } from '../../components/ui'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { useResource } from '../../hooks/useResource'
import { params } from '../../services/api'
import type { Collection, Farmer, Statement, Summary } from '../../types/domain'
import { businessDate, human, inr } from '../../utils/format'
import { useLanguage } from '../../localization/i18n'
import { Link } from 'react-router-dom'

export function Dashboard() {
  const { portal, branch } = useWorkspace()
  const { t } = useLanguage()
  const [date, setDate] = useState(businessDate)
  const summary = useResource<Summary>(portal.screens.collections && branch ? '/collections/summary' + params({ branch_id: branch.id, date }) : undefined)
  const recent = useResource<Collection[]>(portal.screens.collections && branch ? '/collections' + params({ branch_id: branch.id, date }) : undefined)
  const farmer = useResource<Farmer>(portal.screens.own_profile ? '/farmers/me' : undefined)
  const personal = useResource<Collection[]>(portal.screens.own_collections ? '/portal/farmer/collections' + params({date}) : undefined)
  const statement = useResource<Statement>(portal.screens.own_finance && farmer.data ? '/farmers/' + farmer.data.data.id + '/statement' : undefined)
  const settlements = useResource<{ status: string; count: number; amount: string }[]>(portal.screens.settlements ? '/payments/settlements/summary' + params({ branch_id: branch?.id }) : undefined)
  const totals = summary.data?.data
  const groups = totals?.finalized_groups ?? []
  const stats = [
    portal.counts.branches !== undefined && { label: 'Active branches', value: String(portal.counts.active_branches), detail: portal.counts.branches + ' branches in scope', icon: Building2 },
    portal.counts.farmers !== undefined && { label: 'Registered farmers', value: String(portal.counts.farmers), detail: portal.counts.active_farmers + ' active farmers', icon: Users },
    portal.screens.collections && { label: 'Finalized milk', value: totals ? Object.entries(totals.quantity_by_unit).map(([u, v]) => v + ' ' + u).join(' · ') || '0 L' : '—', detail: 'Selected branch and date', icon: Droplet },
    portal.screens.collections && { label: 'Eligible collection value', value: inr(totals?.eligible_amount), detail: 'Synthetic finalized collections', icon: IndianRupee },
    portal.screens.own_finance && { label: 'Milk earnings', value: inr(statement.data?.data.earnings), detail: 'Your synthetic statement', icon: Droplet },
    portal.screens.own_finance && { label: 'Outstanding balance', value: inr(statement.data?.data.outstanding), detail: 'Eligible balance', icon: IndianRupee },
    portal.screens.own_finance && { label: 'Verified payments', value: inr(statement.data?.data.verified_paid), detail: 'Synthetic payment history', icon: Activity },
  ].filter(item => item !== false)
  const rows = (portal.screens.own_collections ? personal.data?.data : recent.data?.data)?.filter(row => row.date === date) ?? []
  return <>
    <PageTitle title="Dashboard" detail={farmer.data ? farmer.data.data.name : branch ? branch.name : portal.organization} actions={<label className="date-filter">{t('Date')}<input type="date" value={date} onChange={e => { if (e.target.value) setDate(e.target.value) }}/></label>}/>
    <div className="metrics">{stats.map(card => <article className="metric" key={card.label}><span className="metric-icon"><card.icon size={21}/></span><p>{card.label}</p><strong>{card.value}</strong><small>{card.detail}</small></article>)}</div>
    <ErrorNotice error={summary.error ?? statement.error}/>
    {(portal.screens.collections || portal.screens.own_collections) && <div className="dashboard-grid">
      <Section title="Collection activity" detail="Final records for the selected date">
      {summary.isLoading ? <Loading/> : groups.length ? <div className="activity-chart">{groups.map(g => <div key={g.shift + g.milk_type + g.unit}><div><span>{t(human(g.shift))} · {t(human(g.milk_type))}</span><strong>{g.quantity} {g.unit}</strong></div><div className="bar-track"><div style={{ width: Math.max(6, 100 * Number(g.quantity) / Math.max(...groups.map(x => Number(x.quantity)), 1)) + '%' }}/></div><small>FAT {g.weighted_fat ?? '—'}% · SNF {g.weighted_snf ?? '—'}%</small></div>)}</div> : <Empty text="No finalized collection groups for this date"/>}
      </Section>
      <Section title="Daily status" detail={branch?.name ?? 'Your collections'}><div className="status-list">{totals ? Object.entries(totals.counts).map(([state, count]) => <div key={state}><Badge value={state}/><strong>{count}</strong></div>) : <Empty text="No branch status available"/>}
      {portal.counts.pending_farmers !== undefined && <div><span>Pending farmer verification</span><strong>{portal.counts.pending_farmers}</strong></div>}</div></Section>
    </div>}
    {(portal.screens.collections || portal.screens.own_collections) && <Section title="Recent collections" tools={<Link className="text-button" to={portal.screens.own_collections ? '/milk-history' : '/collections'}>View collections</Link>}>
      <ErrorNotice error={recent.error ?? personal.error}/><DataTable rows={rows.slice(0, 8)} columns={[
        { title: 'Date', cell: r => r.date }, { title: 'Shift', cell: r => t(human(r.shift)) },
        { title: 'Milk type', cell: r => t(human(r.milk_type)) }, { title: 'Quantity', cell: r => r.quantity + ' ' + r.unit },
        { title: 'Status', cell: r => <Badge value={r.status}/> },
      ]}/>
    </Section>}
    {portal.screens.settlements && <Section title="Settlement overview" detail="Synthetic financial records in current scope">
      <ErrorNotice error={settlements.error}/><DataTable rows={settlements.data?.data ?? []} columns={[
        { title: 'Status', cell: r => <Badge value={r.status}/> }, { title: 'Records', cell: r => r.count }, { title: 'Amount', cell: r => inr(r.amount) },
      ]}/>
    </Section>}
    {!stats.length && !portal.screens.settlements && <Empty text="No dashboard metrics are available for this account."/>}
  </>
}
