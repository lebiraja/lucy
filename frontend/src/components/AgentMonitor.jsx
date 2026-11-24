import { useState, useEffect, useCallback } from 'react';
import { apiGet } from '../hooks/useApi';
import { useWebSocket } from '../hooks/useWebSocket';
import TaskChat from './TaskChat';
import './AgentMonitor.css';

export default function AgentMonitor() {
  const [tasks, setTasks] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [selected, setSelected] = useState(null);
  const [agents, setAgents] = useState([]);
  const { messages, isConnected } = useWebSocket('/api/ws/logs');

  const load = useCallback(async () => {
    try {
      const [t, a] = await Promise.all([apiGet('/tasks?limit=30').catch(()=>[]), apiGet('/agents').catch(()=>[])]);
      setTasks(t||[]); setAgents(a||[]);
      if (!selectedId && t?.length) setSelectedId(t[0].id);
    } catch { return; }
  }, [selectedId]);
  useEffect(() => {
    queueMicrotask(load);
    const i = setInterval(load, 8000);
    return () => clearInterval(i);
  }, [load]);
  useEffect(() => {
    if (!selectedId) return;
    let p; const f = async () => { try { setSelected(await apiGet(`/tasks/${selectedId}`)); } catch { return; } };
    queueMicrotask(f);
    p = setInterval(f, 3000);
    return () => clearInterval(p);
  }, [selectedId]);

  const feed = messages.slice(-40).reverse();
  const online = agents.filter(a => a.infrastructure_status === 'online').length;

  return (
    <div className="monitor-page fade-in">
      <div className="page-header">
        <div><h1>Live Monitor</h1><p className="page-subtitle">Real-time agent activity, task progress, and communication.</p></div>
        <div className="monitor-stats"><span className={`badge ${isConnected ? 'badge-success':'badge-danger'}`}>{isConnected ? 'Stream Live':'Disconnected'}</span><span className="badge badge-info">{online}/{agents.length} agents online</span></div>
      </div>

      <div className="monitor-grid">
        <section className="card monitor-card">
          <div className="panel-header"><h2>Active & Recent Tasks</h2></div>
          <div className="simple-list scroll">
            {tasks.length===0 && <p className="text-muted">No tasks yet.</p>}
            {tasks.map(t => (
              <button key={t.id} className={`task-pick ${selectedId===t.id?'active':''}`} onClick={()=>setSelectedId(t.id)}>
                <div><strong>#{t.id}</strong> <span className="text-muted">{t.strategy}</span></div>
                <span className={`badge badge-${t.status}`}>{t.status}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="card monitor-card">
          <div className="panel-header"><h2>Global Live Feed</h2></div>
          <div className="feed scroll">
            {feed.length===0 && <p className="text-muted">Waiting for events...</p>}
            {feed.map((m,i)=>{const o=m&&typeof m==='object'?m:{message:String(m)};return <div key={i} className="feed-row"><span className="feed-time">{o.timestamp?new Date(o.timestamp).toLocaleTimeString():''}</span><span className="feed-src">{o.source||'system'}</span><span className="feed-msg">{o.message||''}</span></div>;})}
          </div>
        </section>

        <section className="monitor-card span-2">
          {!selected ? <div className="card empty-state">Select a task to view live agent communication and step-by-step progress.</div> : (
            <div className="task-live-wrap">
              <div className="card detail-header">
                <div className="detail-meta-row"><span className="badge badge-info">Task #{selected.id}</span><span className={`badge badge-${selected.status}`}>{selected.status}</span><span className="text-muted">{selected.strategy}</span></div>
                <div className="detail-prompt">{selected.prompt}</div>
              </div>
              <div className="card steps-card">
                <div className="panel-header"><h2>Agent Steps</h2></div>
                <div className="steps-mini">
                  {(selected.steps||[]).length===0 && <p className="text-muted">Steps will appear as agents respond.</p>}
                  {(selected.steps||[]).map(s => (
                    <div key={s.id} className="step-mini-row">
                      <span className={`badge badge-${s.status}`}>{s.status}</span>
                      <strong>{s.agent_name || `Agent ${s.agent_id}`}</strong>
                      <span className="text-muted">{s.agent_role || ''} · {s.duration_ms ? `${s.duration_ms}ms` : ''}</span>
                    </div>
                  ))}
                </div>
              </div>
              <TaskChat projectId={selected.project_id || null} taskId={selected.id} />
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
