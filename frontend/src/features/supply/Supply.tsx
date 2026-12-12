import { useResource } from '../../hooks/useResource'
import { PageTitle } from '../../layouts/Workspace'
import { ErrorNotice, Loading, Section } from '../../components/ui'

type InventoryData = {
  warehouses: Array<{ id: string; code: string; name: string }>
  positions: Array<{ id: string; location_id: string; batch_id: string; on_hand: string; reserved: string; available: string }>
}

export function InventoryPage() {
  const query = useResource<InventoryData>('/inventory')
  if (query.isPending) return <Loading />
  if (!query.data) return <ErrorNotice error={query.error} />
  const data = query.data.data
  return <>
    <PageTitle title="Inventory" detail="Warehouse stock and balances"/>
    <Section title="Warehouses">
      {data.warehouses.length ? <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>ID</th></tr></thead><tbody>
        {data.warehouses.map(row => <tr key={row.id}><td>{row.code}</td><td>{row.name}</td><td>{row.id}</td></tr>)}
      </tbody></table></div> : <p>No authorized warehouses.</p>}
    </Section>
    <Section title="Stock balances">
      {data.positions.length ? <div className="table-wrap"><table><thead><tr><th>Batch</th><th>On hand</th><th>Reserved</th><th>Available</th></tr></thead><tbody>
        {data.positions.map(row => <tr key={row.id}><td>{row.batch_id}</td><td>{row.on_hand}</td><td>{row.reserved}</td><td>{row.available}</td></tr>)}
      </tbody></table></div> : <p>No stock positions.</p>}
    </Section>
  </>
}

type Supplier = { id: string; code: string; name: string; category: string; contact: string; status: string }
export function SuppliersPage() {
  const query = useResource<Supplier[]>('/suppliers')
  if (query.isPending) return <Loading />
  if (!query.data) return <ErrorNotice error={query.error} />
  const rows = query.data.data
  return <>
    <PageTitle title="Suppliers" detail="Supplier registration and verification"/>
    <Section title="Supplier accounts">
      {rows.length ? <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Category</th><th>Contact</th><th>Status</th></tr></thead><tbody>
        {rows.map(row => <tr key={row.id}><td>{row.code}</td><td>{row.name}</td><td>{row.category}</td><td>{row.contact}</td><td>{row.status}</td></tr>)}
      </tbody></table></div> : <p>No suppliers found.</p>}
    </Section>
  </>
}

type Requisition = { id: string; branch_id: string; item_id: string; quantity: string; reason: string; approved: boolean }
export function ProcurementPage() {
  const query = useResource<Requisition[]>('/procurement/requisitions')
  if (query.isPending) return <Loading />
  if (!query.data) return <ErrorNotice error={query.error} />
  const rows = query.data.data
  return <>
    <PageTitle title="Procurement" detail="Purchase requisitions and receipt workflow"/>
    <Section title="Purchase requisitions">
      {rows.length ? <div className="table-wrap"><table><thead><tr><th>ID</th><th>Item</th><th>Quantity</th><th>Reason</th><th>Status</th></tr></thead><tbody>
        {rows.map(row => <tr key={row.id}><td>{row.id}</td><td>{row.item_id}</td><td>{row.quantity}</td><td>{row.reason}</td><td>{row.approved ? 'Approved' : 'Pending'}</td></tr>)}
      </tbody></table></div> : <p>No purchase requisitions found.</p>}
    </Section>
  </>
}
