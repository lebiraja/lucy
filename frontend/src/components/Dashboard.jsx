import { useState, useEffect } from 'react';
import { apiGet } from '../hooks/useApi';
import { useWebSocket } from '../hooks/useWebSocket';
import './Dashboard.css';

export default function Dashboard({ onNavigate }) {
  const [fleet, setFleet] = useState(null);
  const [projects, setProjects] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [agentsHealth, setAgentsHealth] = useState([]);
  const [loading, setLoading] = useState(true);
  const { messages, isConnected } = useWebSocket('/api/ws/logs');

  useEffect(() => {
    const load = async () => {
      try {
        const [f, p, t, h] = await Promise.all([
          apiGet('/agents/fleet-status').catch(() => null),
          apiGet('/projects').catch(() => []),
          apiGet('/tasks?limit=8').catch(() => []),
          apiGet('/agents/health').catch(() => []),
        ]);
        setFleet(f);
        setProjects(p || []);
        setTasks(t || []);
        setAgentsHealth(h || []);
      } finally {
        setLoading(false);
      }
    };
    load();
    const i = setInterval(load, 12000);
    return () => clearInterval(i);
  }, []);

  const recent = messages.slice(-12).reverse();
  const online = agentsHealth.filter(a => a.is_online).length;
  const activeProjects = projects.filter(p => !['completed','failed'].includes(p.status)).length;
  const runningTasks = tasks.filter(t => t.status === 'running' || t.status === 'pending').length;

  if (loading) return <div className="dashboard fade-in"><div className="loading-state"><span className="spinner"></span> Loading overview...</div></div>;

  return (
    <div className="dashboard fade-in">
      <div className="page-header">
        <div>
          <h1>System Overview</h1>
          <p className="page-subtitle">Monitor fleet health, run tasks, and track agent communication in real time.</p>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" onClick={() => onNavigate?.('tasks')}>▶ Run Task</button>
          <button className="btn btn-ghost" onClick={() => onNavigate?.('progress')}>View Results</button>
        </div>
      </div>

      <div className="stats-grid simple">
        <div className="stat-card"><div className="stat-label">Agents Online</div><div className="stat-number ok">{online || fleet?.ready_count || 0}<span className="stat-denom">/{fleet?.total_agents ?? agentsHealth.length ?? 0}</span></div></div>
        <div className="stat-card"><div className="stat-label">Active Tasks</div><div className="stat-number">{runningTasks}</div></div>
        <div className="stat-card"><div className="stat-label">Active Projects</div><div className="stat-number">{activeProjects}</div></div>
        <div className="stat-card"><div className="stat-label">Live Stream</div><div className="stat-number"><span className={`pill-live ${isConnected ? 'on':'off'}`}>{isConnected ? 'Connected' : 'Reconnecting'}</span></div></div>
      </div>

      <div className="dashboard-panels clean">
        <section className="panel card">
          <div className="panel-header"><h2>Quick Start</h2></div>
          <div className="quick-steps">
            <div className="qstep"><span>1</span><div><strong>Check agents</strong><p>Confirm vLLM endpoints are online in Agents.</p></div></div>
            <div className="qstep"><span>2</span><div><strong>Run a task</strong><p>Use “Run Task” with parallel strategy to test all agents.</p></div></div>
            <div className="qstep"><span>3</span><div><strong>Watch communication</strong><p>Open Results/Live Monitor to see per-agent messages and logs in real time.</p></div></div>
          </div>
          <div className="quick-actions">
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate?.('agents')}>Manage Agents</button>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate?.('monitoring')}>Open Live Monitor</button>
          </div>
        </section>

        <section className="panel card">
          <div className="panel-header"><h2>Recent Tasks</h2><button className="btn btn-ghost btn-sm" onClick={() => onNavigate?.('progress')}>See all</button></div>
          <div className="simple-list">
            {tasks.length === 0 && <p className="text-muted">No tasks yet. Run your first task to validate agent communication.</p>}
            {tasks.map(t => (
              <div key={t.id} className="simple-row" onClick={() => onNavigate?.('progress')}>
                <div><div className="row-title">Task #{t.id} <span className="text-muted">· {t.strategy}</span></div><div className="row-sub">{(t.prompt || '').slice(0, 90)}{(t.prompt||'').length>90?'…':''}</div></div>
                <span className={`badge badge-${t.status}`}>{t.status}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="panel card span-2">
          <div className="panel-header"><h2>Live Activity</h2><span className={`live-badge ${isConnected ? 'connected':''}`}>{isConnected ? 'LIVE' : 'OFFLINE'}</span></div>
          <div className="feed compact">
            {recent.length === 0 && <p className="text-muted">Waiting for events... activity will appear here when agents run.</p>}
            {recent.map((m, i) => {
              const obj = m && typeof m === 'object' ? m : { message: String(m) };
              return <div key={i} className="feed-row"><span className="feed-time">{obj.timestamp ? new Date(obj.timestamp).toLocaleTimeString() : ''}</span><span className="feed-src">{obj.source || 'system'}</span><span className="feed-msg">{obj.message || obj.type || ''}</span></div>;
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
