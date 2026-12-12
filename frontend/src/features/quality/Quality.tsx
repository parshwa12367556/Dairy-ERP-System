import { Link, useNavigate, useParams } from 'react-router-dom'
import { useSession } from '../../app/session'
import { Operation, nonblank } from '../../components/Operation'
import { Badge, choice, DataTable, Details, ErrorNotice, Loading, Section } from '../../components/ui'
import { useResource } from '../../hooks/useResource'
import { PageTitle, useWorkspace } from '../../layouts/Workspace'
import { params } from '../../services/api'
import type { Sample } from '../../types/domain'
import { readingFields, readingsPayload } from '../collections/Collections'

export function Quality() {
  const { branch } = useWorkspace()
  const { user } = useSession()
  const go = useNavigate()
  const query = useResource<Sample[]>(branch && '/quality/samples' + params({ branch_id: branch.id }))
  return <><PageTitle title="Quality" detail={branch?.name} actions={['R03','R04'].includes(user?.role_code ?? '') &&
    <Operation title="Create sample" path="/quality/samples" fields={[{ name: 'collection_id', label: 'Collection ID' }, { name: 'source', label: 'Source', options: choice(['manual']) }]} defaults={{source:'manual'}} after={data => go('/quality/' + (data as Sample).id)}/>}/>
    <Section title="Quality samples"><ErrorNotice error={query.error}/>{query.isLoading ? <Loading/> : <DataTable rows={query.data?.data ?? []} columns={[
      { title: 'Sample', cell: row => <Link to={'/quality/' + row.id}>{row.id.slice(0,8)}</Link> },
      { title: 'Collection', cell: row => row.collection_id.slice(0,8) }, { title: 'Source', cell: row => row.source },
      { title: 'Status', cell: row => <Badge value={row.status}/> },
    ]}/>}</Section></>
}
export function SampleDetail() {
  const { id } = useParams()
  const { user } = useSession()
  const path = '/quality/samples/' + id
  const query = useResource<Sample>(path)
  const row = query.data?.data
  const etag = query.data?.etag
  return <><PageTitle title="Quality sample" detail={id}/><ErrorNotice error={query.error}/>
    {query.isLoading && <Loading/>}{row && <Section title="Sample results" tools={<Badge value={row.status}/>}>
      <Details values={{ Collection: row.collection_id, Source: row.source, Evidence: row.evidence_reference, Reason: row.reason, ...row.results }}/>
      <div className="actions">{row.status === 'draft' && ['R03','R04'].includes(user?.role_code ?? '') && <>
        <Operation title="Record readings" path={path + '/results'} etag={etag} fields={readingFields}
          defaults={{...Object.fromEntries(Object.entries(row.results).map(([k,v]) => [k,v ?? ''])), evidence: row.evidence_reference ?? ''}} payload={readingsPayload}/>
        <Operation title="Submit sample" path={path + '/submit'} etag={etag}/>
      </>}{row.status === 'submitted' && user?.role_code === 'R05' && <Operation title="Review sample" path={path + '/review'} etag={etag} fresh
        fields={[{ name: 'decision', label: 'Decision', options: choice(['accepted','held','rejected']) }, { name: 'reason', label: 'Reason', required: false }]} payload={values=>{
          if (values.decision !== 'accepted' && !values.reason?.trim()) throw new Error('Enter a reason for holding or rejecting this sample.')
          return nonblank(values)
        }}/>}</div>
    </Section>}</>
}
