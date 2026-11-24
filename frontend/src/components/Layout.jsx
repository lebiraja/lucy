import { useState, useEffect } from 'react';
import { apiGet } from '../hooks/useApi';
import './Layout.css';

const tabs = [
  { id: 'dashboard', label: 'Overview', icon: '◈', desc: 'Status & health' },
  { id: 'tasks', label: 'Run Task', icon: '▶', desc: 'Prompt agents' },
  { id: 'progress', label: 'Results', icon: '▤', desc: 'History & chat' },
  { id: 'monitoring', label: 'Live Monitor', icon: '◉', desc: 'Real-time feed' },
  { id: 'agents', label: 'Agents', icon: '⬡', desc: 'Fleet setup' },
  { id: 'projects', label: 'Projects', icon: '▣', desc: 'Workflows' },
];

export default function Layout({ activeTab, onTabChange, children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [fleet, setFleet] = useState(null);

  useEffect(() => {
    const load = async () => {
      try {
        const data = await apiGet('/agents/fleet-status');
        setFleet(data);
      } catch { return; }
    };
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, []);

  const handleTabClick = (id) => {
    onTabChange(id);
    setSidebarOpen(false);
  };

  return (
    <div className="layout">
      <button className="hamburger" onClick={() => setSidebarOpen(!sidebarOpen)} aria-label="Toggle menu">
        <span className={`hamburger-line ${sidebarOpen ? 'open' : ''}`}></span>
        <span className={`hamburger-line ${sidebarOpen ? 'open' : ''}`}></span>
        <span className={`hamburger-line ${sidebarOpen ? 'open' : ''}`}></span>
      </button>
      {sidebarOpen && <div className="sidebar-overlay" onClick={() => setSidebarOpen(false)}></div>}

      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-header">
          <div className="logo"><span className="logo-icon">✦</span><span className="logo-text">Lucy</span></div>
          <p className="sidebar-subtitle">Multi-Agent Control Center</p>
        </div>

        <nav className="sidebar-nav">
          {tabs.map(tab => (
            <button key={tab.id} className={`nav-item ${activeTab === tab.id ? 'active' : ''}`} onClick={() => handleTabClick(tab.id)}>
              <span className="nav-icon">{tab.icon}</span>
              <span className="nav-text"><span className="nav-label">{tab.label}</span><span className="nav-desc">{tab.desc}</span></span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="fleet-mini">
            <div className="fleet-mini-stat"><span className="fms-value">{fleet?.total_agents ?? '-'}</span><span className="fms-label">Agents</span></div>
            <div className="fleet-mini-stat"><span className="fms-value online-text">{fleet?.ready_count ?? fleet?.online_count ?? '-'}</span><span className="fms-label">Online</span></div>
            <div className="fleet-mini-stat"><span className="fms-value warn-text">{fleet?.under_review_count ?? fleet?.busy_count ?? 0}</span><span className="fms-label">Busy</span></div>
          </div>
          <div className="status-indicator"><span className="status-dot online"></span><span>Backend connected</span></div>
        </div>
      </aside>

      <main className="main-content">{children}</main>
    </div>
  );
}
