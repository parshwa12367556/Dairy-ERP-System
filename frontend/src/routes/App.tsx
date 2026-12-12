import { type ReactNode } from 'react'
import { Route, Routes } from 'react-router-dom'
import { useSession } from '../app/session'
import { ActionProvider } from '../app/actions'
import { Operation } from '../components/Operation'
import { Empty, Loading, Section } from '../components/ui'
import { Guard, PageTitle, Workspace } from '../layouts/Workspace'
import { Login } from '../features/auth/Login'
import { Dashboard } from '../features/dashboard/Dashboard'
import { BranchesPage, BranchDetail, FarmersPage, FarmerDetail } from '../features/directory/Directory'
import { CollectionsPage, CollectionDetail, OwnCollections, OwnReceipt } from '../features/collections/Collections'
import { Quality, SampleDetail } from '../features/quality/Quality'
import { Pricing, RateDetail } from '../features/pricing/Pricing'
import { Settlements, SettlementDetail, FarmerStatement } from '../features/settlements/Settlements'
import { PaymentDetail } from '../features/payments/Payments'
import { Accounting, Journal } from '../features/accounting/Accounting'
import { InventoryPage, ProcurementPage, SuppliersPage } from '../features/supply/Supply'

function Settings() {
  const { logout } = useSession()
  return <><PageTitle title="Settings"/><Section title="Account security">
    <div className="actions">
      <Operation title="Change password" path="/auth/password" fresh after={()=>void logout()} fields={[
        {name:'current_password',label:'Current password',type:'password'},
        {name:'new_password',label:'New password',type:'password',min:12},
      ]}/>
      <Operation title="Sign out everywhere" path="/auth/logout-all" fresh after={()=>void logout()} />
      <button className="button secondary" onClick={()=>void logout()}>Sign out</button>
    </div></Section></>
}
const guarded = (screen: string, page: ReactNode) => <Guard screen={screen}>{page}</Guard>
export function App() {
  const { user, loading } = useSession()
  if (loading) return <main className="center-state"><Loading/></main>
  if (!user) return <Login/>
  return <ActionProvider key={user.account_id}><Routes><Route element={<Workspace/>}>
    <Route index element={<Dashboard/>}/>
    <Route path="branches" element={guarded('branches',<BranchesPage/>)}/>
    <Route path="branches/:id" element={guarded('branches',<BranchDetail/>)}/>
    <Route path="farmers" element={guarded('farmers',<FarmersPage/>)}/>
    <Route path="farmers/:id" element={guarded('farmers',<FarmerDetail/>)}/>
    <Route path="farmers/:id/statement" element={guarded('settlements',<FarmerStatement/>)}/>
    <Route path="farmers/:id/passbook" element={guarded('settlements',<FarmerStatement passbook/>)}/>
    <Route path="collections" element={guarded('collections',<CollectionsPage/>)}/>
    <Route path="collections/:id" element={guarded('collections',<CollectionDetail/>)}/>
    <Route path="quality" element={guarded('quality',<Quality/>)}/>
    <Route path="quality/:id" element={guarded('quality',<SampleDetail/>)}/>
    <Route path="pricing" element={guarded('pricing',<Pricing/>)}/>
    <Route path="pricing/:id" element={guarded('pricing',<RateDetail/>)}/>
    <Route path="settlements" element={guarded('settlements',<Settlements/>)}/>
    <Route path="settlements/:id" element={guarded('settlements',<SettlementDetail/>)}/>
    <Route path="payments/:id" element={guarded('settlements',<PaymentDetail/>)}/>
    <Route path="accounting" element={guarded('accounting',<Accounting/>)}/>
    <Route path="accounting/journals/:id" element={guarded('accounting',<Journal/>)}/>
    <Route path="inventory" element={guarded('inventory',<InventoryPage/>)} />
    <Route path="suppliers" element={guarded('suppliers',<SuppliersPage/>)} />
    <Route path="procurement" element={guarded('procurement',<ProcurementPage/>)} />
    <Route path="profile" element={guarded('own_profile',<FarmerDetail own/>)}/>
    <Route path="milk-history" element={guarded('own_collections',<OwnCollections/>)}/>
    <Route path="milk-history/:id" element={guarded('own_collections',<OwnReceipt/>)}/>
    <Route path="passbook" element={guarded('own_finance',<FarmerStatement own passbook/>)}/>
    <Route path="passbook/receipts/:id" element={guarded('own_finance',<PaymentDetail own/>)}/>
    <Route path="settings" element={<Settings/>}/>
    <Route path="*" element={<Empty text="Page unavailable."/>}/>
  </Route></Routes></ActionProvider>
}
