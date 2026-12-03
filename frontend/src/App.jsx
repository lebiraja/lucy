import { useEffect, useState } from 'react'
import Activity from './components/Activity.jsx'
import CeoUpdates from './components/CeoUpdates.jsx'
import Flow from './components/Flow.jsx'
import NewProjectModal from './components/NewProjectModal.jsx'
import Overview from './components/Overview.jsx'
import Projects from './components/Projects.jsx'
import Quality from './components/Quality.jsx'
import QuickTaskModal from './components/QuickTaskModal.jsx'
import Team from './components/Team.jsx'
import { Button, Icon } from './components/UI.jsx'
import { usePolling } from './lib/api.js'

const NAV = [
  { id: 'overview', label: 'Overview', icon: 'home', title: 'Overview', subtitle: 'Your AI company at a glance.' },
  { id: 'projects', label: 'Projects', icon: 'projects', title: 'Projects', subtitle: 'Bigger goals, planned and tracked end to end.' },
  { id: 'team', label: 'The team', icon: 'team', title: 'The team', subtitle: 'The agents that make up your company.' },
  { id: 'activity', label: 'Activity', icon: 'activity', title: 'Activity', subtitle: 'See what your team is doing right now.' },
  { id: 'flow', label: 'Flow', icon: 'hierarchy', title: 'Flow', subtitle: 'Watch work move through projects, CI/CD, and delegation.' },
  { id: 'quality', label: 'Quality', icon: 'shield', title: 'Quality', subtitle: 'Delivery quality, rework, and security posture.' },
]

function sectionFromHash() {
  const value = window.location.hash.replace('#/', '')
  return NAV.some((item) => item.id === value) ? value : 'overview'
}

export default function App() {
  const [section, setSection] = useState(sectionFromHash)
  const [menuOpen, setMenuOpen] = useState(false)
  const [projectModal, setProjectModal] = useState(false)
  const [taskModal, setTaskModal] = useState(false)
  const [toast, setToast] = useState(null)
  const fleet = usePolling('/agents/fleet-status', 20000)
  const agents = usePolling('/agents', 20000)

  useEffect(() => {
    const onHashChange = () => {
      setSection(sectionFromHash())
      setMenuOpen(false)
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    if (!toast) return undefined
    const timer = setTimeout(() => setToast(null), 4000)
    return () => clearTimeout(timer)
  }, [toast])

  const navigate = (id) => {
    window.location.hash = `#/${id}`
    setSection(id)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const notify = (message, tone = 'success') => setToast({ message, tone })
  const current = NAV.find((item) => item.id === section) || NAV[0]

  return (
    <div className="app-shell">
      {menuOpen && <div className="menu-scrim" onClick={() => setMenuOpen(false)} />}
      <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
        <div className="brand">
          <div className="brand-mark"><Icon name="spark" size={22} /></div>
          <div><strong>Lucy</strong><span>Your AI company</span></div>
        </div>

        <div className="nav-label">Workspace</div>
        <nav className="sidebar-nav">
          {NAV.map((item) => (
            <a
              key={item.id}
              href={`#/${item.id}`}
              className={`nav-item ${section === item.id ? 'active' : ''}`}
              onClick={() => setMenuOpen(false)}
            >
              <Icon name={item.icon} size={18} />
              <span>{item.label}</span>
              {section === item.id && <span className="nav-active-dot" />}
            </a>
          ))}
        </nav>

        <div className="sidebar-spacer" />

        <div className="sidebar-guide">
          <div className="guide-icon"><Icon name="bolt" size={18} /></div>
          <strong>New here?</strong>
          <p>Give your team one small task first. When it works, turn it into a project.</p>
          <button onClick={() => setTaskModal(true)}>Try a task <Icon name="arrow" size={14} /></button>
        </div>

        <div className="sidebar-status">
          <span className={`status-dot ${fleet.data?.ready_count > 0 ? 'online' : 'offline'}`} />
          <span>{fleet.data?.ready_count ?? '—'} teammates ready</span>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu" onClick={() => setMenuOpen(true)} aria-label="Open menu"><Icon name="menu" /></button>
          <div className="topbar-title">
            <h1>{current.title}</h1>
            <p>{current.subtitle}</p>
          </div>
          <div className="topbar-actions">
            <CeoUpdates notify={notify} />
            <Button variant="ghost" icon="play" onClick={() => setTaskModal(true)}>Give a task</Button>
            <Button icon="plus" onClick={() => setProjectModal(true)}>New project</Button>
          </div>
        </header>

        <div className="page-content">
          {section === 'overview' && <Overview onNewProject={() => setProjectModal(true)} onQuickTask={() => setTaskModal(true)} onNavigate={navigate} />}
          {section === 'projects' && <Projects onNewProject={() => setProjectModal(true)} notify={notify} onNavigate={navigate} />}
          {section === 'team' && <Team notify={notify} />}
          {section === 'activity' && <Activity onQuickTask={() => setTaskModal(true)} notify={notify} />}
          {section === 'flow' && <Flow />}
          {section === 'quality' && <Quality notify={notify} />}
        </div>
      </main>

      <NewProjectModal
        open={projectModal}
        onClose={() => setProjectModal(false)}
        onCreated={(project) => {
          notify(`Project “${project.title}” created.`)
          navigate('projects')
        }}
      />
      <QuickTaskModal
        open={taskModal}
        onClose={() => setTaskModal(false)}
        agents={agents.data || []}
        onCreated={() => {
          notify('Work started. Follow it in Activity.')
          navigate('activity')
        }}
      />

      {toast && <div className={`toast toast-${toast.tone}`}><Icon name={toast.tone === 'error' ? 'alert' : 'check'} size={16} />{toast.message}</div>}
    </div>
  )
}
