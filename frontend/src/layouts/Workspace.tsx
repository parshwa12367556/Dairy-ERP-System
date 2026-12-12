import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Banknote, Building2, ChevronRight, CircleUserRound, ClipboardCheck, Droplets, House, IndianRupee, LayoutDashboard, LogOut, Menu, Package, Settings, Truck, Users, Warehouse, WifiOff, X } from 'lucide-react'
import { useLanguage, LanguageSelect } from '../localization/i18n'
import { useSession } from '../app/session'
import { useResource } from '../hooks/useResource'
import { Empty, ErrorNotice, Loading } from '../components/ui'
import type { Branch, Portal } from '../types/domain'

export const navigation = [
  { path: '/', label: 'Dashboard', key: '', icon: LayoutDashboard },
  { path: '/branches', label: 'Branches', key: 'branches', icon: Building2 },
  { path: '/farmers', label: 'Farmers', key: 'farmers', icon: Users },
  { path: '/collections', label: 'Collections', key: 'collections', icon: Droplets },
  { path: '/quality', label: 'Quality', key: 'quality', icon: ClipboardCheck },
  { path: '/pricing', label: 'Pricing', key: 'pricing', icon: IndianRupee },
  { path: '/settlements', label: 'Settlements', key: 'settlements', icon: Banknote },
  { path: '/accounting', label: 'Accounting', key: 'accounting', icon: ClipboardCheck },
  { path: '/inventory', label: 'Inventory', key: 'inventory', icon: Warehouse },
  { path: '/suppliers', label: 'Suppliers', key: 'suppliers', icon: Package },
  { path: '/procurement', label: 'Procurement', key: 'procurement', icon: Truck },
  { path: '/profile', label: 'My profile', key: 'own_profile', icon: CircleUserRound },
  { path: '/milk-history', label: 'Collections', key: 'own_collections', icon: Droplets },
  { path: '/passbook', label: 'Passbook', key: 'own_finance', icon: Banknote },
  { path: '/settings', label: 'Settings', key: '', icon: Settings },
]
export const visibleNavigation = (screens: Record<string, boolean>) => navigation.filter(nav => !nav.key || screens[nav.key])
const Context = createContext<{ portal: Portal; branch: Branch | undefined; setBranch: (id: string) => void } | null>(null)
export function useWorkspace() { const value = useContext(Context); if (!value) throw Error('Workspace provider missing'); return value }
export function Guard({ screen, children }: { screen: string; children: ReactNode }) {
  const { portal } = useWorkspace()
  return portal.screens[screen] ? children : <Empty text="This page is unavailable for your current access."/>
}
export function Workspace() {
  const { user, logout } = useSession()
  const { t } = useLanguage()
  const portalQuery = useResource<Portal>('/portal')
  const [chosen, setBranch] = useState('')
  const [menu, show] = useState(false)
  const [online, setOnline] = useState(navigator.onLine)
  const location = useLocation()
  useEffect(() => {
    const change = () => setOnline(navigator.onLine)
    window.addEventListener('online', change); window.addEventListener('offline', change)
    return () => { window.removeEventListener('online', change); window.removeEventListener('offline', change) }
  }, [])
  if (portalQuery.isPending) return <main className="center-state"><Loading/></main>
  if (!portalQuery.data) return <main className="center-state"><ErrorNotice error={portalQuery.error}/><button className="button secondary" onClick={logout}>{t('Sign out')}</button></main>
  const portal = portalQuery.data.data
  const branch = portal.branches.find(b => b.id === chosen) ?? portal.branches[0]
  const entries = visibleNavigation(portal.screens)
  const label = entries.find(e => e.path === '/' + location.pathname.split('/')[1])?.label ?? 'Dashboard'
  return <Context.Provider value={{ portal, branch, setBranch }}>
    <div className="workspace" data-offline={!online}>
      {menu && <button className="scrim" aria-label="Close navigation" onClick={() => show(false)}/>}
      <aside className={'sidebar' + (menu ? ' is-open' : '')}>
        <div className="brand"><span className="brand-mark"><Droplets size={23}/></span><div>Shree Milk Bank<small>DAIRY ERP</small></div><button className="mobile-close icon-button" aria-label="Close navigation" onClick={() => show(false)}><X size={18}/></button></div>
        <div className="sidebar-body"><nav aria-label="Main navigation">{entries.map(({ path, label, icon: Icon }) => <NavLink end={path === '/'} key={path} to={path} onClick={() => show(false)}><Icon size={18}/><span>{t(label)}</span></NavLink>)}</nav></div>
        <div className="sidebar-bottom"><div className="account-avatar"><CircleUserRound size={21}/></div><div><strong>{user?.role_code === 'R01' ? 'Main Admin' : user?.role_code === 'R03' ? 'Branch Manager' : user?.role_code === 'R11' ? 'Farmer' : 'Staff account'}</strong><small>{user?.role_code}</small></div><button className="icon-button" aria-label={t('Sign out')} onClick={logout}><LogOut size={18}/></button></div>
      </aside>
      <div className="workspace-body"><header className="topbar"><div className="breadcrumbs"><button className="icon-button mobile-toggle" onClick={() => show(!menu)} aria-label="Open navigation" aria-expanded={menu}><Menu size={21}/></button><Link to="/" aria-label="Dashboard"><House size={17}/></Link><ChevronRight size={14}/><span>{t(label)}</span></div>
      <div className="header-filters">{portal.branches.length > 0 && <select aria-label="Workspace branch" value={branch?.id} onChange={e => setBranch(e.target.value)}>{portal.branches.map(b => <option value={b.id} key={b.id}>{b.code} · {b.name}</option>)}</select>}<LanguageSelect/></div></header>
      {!online && <div className="offline" role="status"><WifiOff size={17}/> Connection lost. Changes and payment actions require an online connection.</div>}
      <main className="page"><Outlet/></main></div>
    </div>
  </Context.Provider>
}
export function PageTitle({ title, detail, actions }: { title: string; detail?: string; actions?: ReactNode }) {
  const { t } = useLanguage()
  return <header className="page-title"><div><h1>{t(title)}</h1>{detail && <p>{detail}</p>}</div>{actions}</header>
}
