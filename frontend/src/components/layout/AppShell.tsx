import { Component, type ReactNode, useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity, Aperture, ArrowLeft, ArrowRight, ArrowUpRight, ChartNoAxesCombined, ChevronRight, Database,
  Eye, FileText, FlaskConical, GitFork, History, LayoutDashboard, Menu, PanelLeftClose, PanelLeftOpen,
  Presentation, Settings2, X,
} from 'lucide-react'
import { type ModelStatus } from '../../api'
import { ThemeSelector } from '../../theme'
import { Notice, Pill, useApi } from '../../ui'

const sections = [
  { label: 'Workspace', items: [
    { to: '/', label: 'Overview', icon: LayoutDashboard },
    { to: '/analysis', label: 'Retinal Analysis', icon: Eye },
    { to: '/explainability', label: 'Explainable AI', icon: Aperture },
    { to: '/vascular', label: 'Vascular Intelligence', icon: GitFork },
  ] },
  { label: 'Research', items: [
    { to: '/performance', label: 'Model Performance', icon: ChartNoAxesCombined },
    { to: '/dataset', label: 'Dataset Intelligence', icon: Database },
    { to: '/training', label: 'Training Center', icon: FlaskConical },
  ] },
  { label: 'Records', items: [
    { to: '/history', label: 'Prediction History', icon: History },
    { to: '/reports', label: 'Research Reports', icon: FileText },
    { to: '/settings', label: 'System Settings', icon: Settings2 },
  ] },
]

const stages = [
  { path: '/', label: 'Research overview' },
  { path: '/dataset', label: 'Dataset intelligence' },
  { path: '/analysis', label: 'Retinal analysis' },
  { path: '/analysis#result', label: 'Prediction results' },
  { path: '/explainability?recent=1', label: 'Grad-CAM explainability' },
  { path: '/vascular?recent=1', label: 'Vascular intelligence' },
  { path: '/performance', label: 'Model performance' },
  { path: '/reports?recent=1', label: 'Research report' },
]

type Health = { status: string; version: string }

function getStoredFlag(key: string) {
  try { return localStorage.getItem(key) === 'yes' } catch { return false }
}

function SidebarContent({ model, modelPending, health, offline, onNavigate }: {
  model?: ModelStatus; modelPending: boolean; health?: Health; offline: boolean; onNavigate?: () => void
}) {
  const modelLabel = model?.available ? 'Checkpoint ready' : modelPending ? 'Checking checkpoint' : 'Checkpoint unavailable'
  return <>
    <NavLink to="/" className="brand" aria-label="CardioVision AI overview" onClick={onNavigate}>
      <span className="brand-icon"><Activity size={22} strokeWidth={2} aria-hidden="true" /></span>
      <span className="brand-copy"><strong>CardioVision<span> AI</span></strong><small>Retinal Intelligence Platform</small></span>
    </NavLink>
    <nav className="sidebar-nav" aria-label="Main navigation">
      {sections.map(group => <div key={group.label} className="nav-group">
        <p>{group.label}</p>
        {group.items.map(({ to, label, icon: Icon }) =>
          <NavLink key={to} to={to} end={to === '/'} onClick={onNavigate} aria-label={label} data-tooltip={label}>
            <Icon size={17} strokeWidth={1.8} aria-hidden="true" /><span>{label}</span>
          </NavLink>,
        )}
      </div>)}
    </nav>
    <div className="workspace-panel">
      <div className="workspace-identity">
        <span className="workspace-icon"><FlaskConical size={17} aria-hidden="true" /></span>
        <div><strong>Local workspace</strong><small>CIMT research</small></div>
        {health?.version && <span className="workspace-version">v{health.version}</span>}
      </div>
      <div className="workspace-status">
        <span title={modelLabel}><i className={model?.available ? 'status-live' : ''} />{modelLabel}</span>
        <span title={health ? 'Backend connected' : offline ? 'Backend disconnected' : 'Connecting to backend'}><i className={health ? 'status-live' : ''} />{health ? 'Backend connected' : offline ? 'Backend disconnected' : 'Connecting to backend'}</span>
      </div>
    </div>
  </>
}

function MobileNavigation({ open, close, children }: { open: boolean; close: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (open && !element.open) element.showModal()
    if (!open && element.open) element.close()
  }, [open])
  return <dialog className="mobile-drawer" ref={dialog} id="mobile-navigation" aria-label="Workspace navigation"
    onCancel={event => { event.preventDefault(); close() }}
    onClick={event => { if (event.target === event.currentTarget) close() }}>
    <div className="mobile-drawer-content">
      <button className="icon-button drawer-close" type="button" aria-label="Close navigation" onClick={close}><X size={19} /></button>
      {open && children}
    </div>
  </dialog>
}

class PageErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (!this.state.failed) return this.props.children
    return <section className="panel"><Notice error>This view could not be displayed. Reload it to try again.</Notice>
      <button type="button" className="button secondary-button" onClick={() => location.reload()}>Reload view</button>
    </section>
  }
}

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [compact, setCompact] = useState(() => getStoredFlag('cardiovision-compact-sidebar'))
  const [presenting, setPresenting] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const health = useApi<Health>('/health', 15_000)
  const model = useApi<ModelStatus>('/model/status', 25_000)
  const group = sections.find(section => section.items.some(item => item.to === location.pathname))
  const current = group?.items.find(item => item.to === location.pathname)?.label ?? 'Workspace'
  const stagePath = location.pathname === '/analysis' && ['#result', '#gradcam'].includes(location.hash)
    ? '/analysis#result' : location.pathname
  const stageIndex = stages.findIndex(({ path }) => path.split('?')[0] === stagePath)
  const connected = !health.isError ? health.data : undefined
  const apiLabel = health.isError ? 'API offline' : connected ? 'API online' : 'Connecting'
  const sidebarProps = { model: model.isError ? undefined : model.data, modelPending: model.isPending, health: connected, offline: health.isError }
  const CloseIcon = compact ? PanelLeftOpen : PanelLeftClose

  useEffect(() => {
    const resize = matchMedia('(min-width: 1001px)')
    const closeDrawer = () => { if (resize.matches) setMobileOpen(false) }
    resize.addEventListener('change', closeDrawer)
    return () => resize.removeEventListener('change', closeDrawer)
  }, [])

  useEffect(() => {
    if (!location.hash) window.scrollTo({ top: 0, behavior: 'instant' })
  }, [location.pathname, location.hash])

  function toggleCompact() {
    const next = !compact
    setCompact(next)
    try { localStorage.setItem('cardiovision-compact-sidebar', next ? 'yes' : 'no') } catch {}
  }

  function startPresentation() {
    setPresenting(true)
    navigate(stages[0].path)
  }

  return <div className={`shell${compact ? ' shell-compact' : ''}${presenting ? ' shell-presentation' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    {!presenting && <>
      <aside className="sidebar" id="desktop-navigation"><SidebarContent {...sidebarProps} /></aside>
      <MobileNavigation open={mobileOpen} close={() => setMobileOpen(false)}>
        <SidebarContent {...sidebarProps} onNavigate={() => setMobileOpen(false)} />
      </MobileNavigation>
    </>}
    <div className="main-area">
      <header className="topbar">
        <div className="topbar-context">
          {!presenting && <>
            <button className="header-control mobile-menu" type="button" aria-label="Open navigation" aria-expanded={mobileOpen}
              aria-controls="mobile-navigation" onClick={() => setMobileOpen(true)}><Menu size={20} /></button>
            <button className="header-control sidebar-toggle" type="button" aria-pressed={compact}
              aria-label={compact ? 'Expand sidebar' : 'Collapse sidebar'} aria-controls="desktop-navigation" onClick={toggleCompact}><CloseIcon size={18} /></button>
          </>}
          <nav aria-label="Breadcrumb" className="breadcrumb">
            {presenting ? <span className="presentation-context"><Presentation size={17} /> Presentation</span> :
              <Link to="/" aria-label="Workspace overview">{group?.label ?? 'Workspace'}</Link>}
            <ChevronRight size={14} aria-hidden="true" />
            <span aria-current="page">{presenting && stageIndex >= 0 ? stages[stageIndex].label : current}</span>
          </nav>
        </div>
        <div className="topbar-links">
          <Pill good={Boolean(connected)} tone={health.isError ? 'danger' : undefined}>{apiLabel}</Pill>
          <ThemeSelector />
          {!presenting && <a className="header-control api-link" href="/docs" target="_blank" rel="noreferrer" aria-label="API documentation">
            <span>API docs</span><ArrowUpRight size={15} aria-hidden="true" />
          </a>}
          {presenting
            ? <button className="header-control exit-presentation" type="button" onClick={() => setPresenting(false)} aria-label="Exit presentation"><X size={17} /><span>Exit</span></button>
            : <button className="header-control presentation-button" type="button" onClick={startPresentation} aria-label="Start presentation"><Presentation size={17} /><span>Present</span></button>}
        </div>
      </header>
      <main id="main-content" className="content" tabIndex={-1}>
        <PageErrorBoundary key={location.pathname}>{children}</PageErrorBoundary>
      </main>
    </div>
    {presenting && <nav className="presentation-bar" aria-label="Presentation controls">
      <button type="button" className="button secondary-button" disabled={stageIndex <= 0}
        onClick={() => navigate(stages[stageIndex - 1].path)} aria-label="Previous presentation stage"><ArrowLeft size={17} /><span>Previous</span></button>
      <label className="presentation-select"><span>{stageIndex < 0 ? 'Sections' : `${stageIndex + 1} / ${stages.length}`}</span>
        <select aria-label="Presentation stage" value={stageIndex} onChange={event => navigate(stages[Number(event.target.value)].path)}>
          {stageIndex < 0 && <option value={-1} disabled>Select stage</option>}
          {stages.map((stage, index) => <option key={stage.path} value={index}>{stage.label}</option>)}
        </select>
      </label>
      <button type="button" className="button primary" disabled={stageIndex === stages.length - 1}
        onClick={() => navigate(stages[stageIndex + 1].path)} aria-label="Next presentation stage"><span>Next</span><ArrowRight size={17} /></button>
    </nav>}
  </div>
}
