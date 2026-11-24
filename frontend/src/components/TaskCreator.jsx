import { useState, useEffect } from 'react';
import { apiGet, apiPost } from '../hooks/useApi';
import { useWebSocket } from '../hooks/useWebSocket';
import { useSSE } from '../hooks/useSSE';
import LogViewer from './LogViewer';
import OutputPanel from './OutputPanel';
import TaskChat from './TaskChat';
import './TaskCreator.css';

const DEFAULT_PROMPT = `Agent health and communication test.

1) Reply with: STATUS (OK/FAIL), MODEL name/ID, and one short confirmation sentence.
2) State your agent name and role clearly.
3) If asked by another agent, respond concisely so communication is visible.

Keep responses short and clear.`;

export default function TaskCreator() {
  const [agents, setAgents] = useState([]);
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [strategy, setStrategy] = useState('parallel');
  const [selectedAgentIds, setSelectedAgentIds] = useState([]);
  const [useAll, setUseAll] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [activeTask, setActiveTask] = useState(null);
  const [sseUrl, setSseUrl] = useState(null);
  const [error, setError] = useState(null);

  const { messages, isConnected, clearMessages } = useWebSocket('/api/ws/logs');
  const { isDone: sseDone } = useSSE(sseUrl);

  useEffect(() => { apiGet('/agents').then(setAgents).catch(()=>{}); }, []);

  const activeTaskId = activeTask?.id;
  useEffect(() => {
    if (!sseDone || !activeTaskId) return;
    apiGet(`/tasks/${activeTaskId}`).then(setActiveTask).catch(()=>{});
    setSseUrl(null);
  }, [sseDone, activeTaskId]);

  const onlineAgents = agents.filter(a => a.is_active && a.infrastructure_status === 'online');

  const selectOnline = () => {
    setUseAll(false);
    setSelectedAgentIds(onlineAgents.map(a => a.id));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    setSubmitting(true); setError(null); clearMessages(); setActiveTask(null); setSseUrl(null);
    try {
      const body = { prompt: prompt.trim(), strategy, agent_ids: useAll ? null : selectedAgentIds };
      const task = await apiPost('/tasks', body);
      setActiveTask(task);
      setSseUrl(`/api/tasks/${task.id}/events`);
    } catch (e) { setError(e.message); }
    finally { setSubmitting(false); }
  };

  const toggleAgent = (id) => setSelectedAgentIds(prev => prev.includes(id) ? prev.filter(a => a !== id) : [...prev, id]);
  const taskMessages = messages.filter(m => !activeTask || m.task_id === activeTask.id || m.type === 'heartbeat' || m.type === 'connected');

  return (
    <div className="task-creator fade-in">
      <div className="page-header">
        <div>
          <h1>Run Task</h1>
          <p className="page-subtitle">Send a prompt to agents and watch live responses, logs, and chat.</p>
        </div>
        <div className="ws-status"><span className={`status-dot ${isConnected ? 'online':'offline'}`}></span><span>{isConnected ? 'Live stream connected' : 'Stream reconnecting'}</span></div>
      </div>

      {error && <div className="error-banner">{error} <button onClick={() => setError(null)}>✕</button></div>}

      <form className="task-form card" onSubmit={handleSubmit}>
        <div className="form-group">
          <label>Task prompt</label>
          <textarea value={prompt} onChange={e => setPrompt(e.target.value)} rows={6} placeholder="Describe what agents should do..." required />
        </div>

        <div className="form-grid compact">
          <div className="form-group">
            <label>Execution strategy</label>
            <select value={strategy} onChange={e => setStrategy(e.target.value)}>
              <option value="parallel">Parallel — run all selected agents at once (best for testing/visibility)</option>
              <option value="sequential">Sequential — pass output agent-to-agent</option>
              <option value="dynamic">Dynamic — orchestrator decides</option>
              <option value="council">Council — debate + synthesis</option>
              <option value="hierarchical">Hierarchical — role-based workflow</option>
            </select>
          </div>
          <div className="form-group">
            <label>Target agents</label>
            <div className="agent-selector card-subtle">
              <label className="checkbox-label"><input type="checkbox" checked={useAll} onChange={e => setUseAll(e.target.checked)} /><span>Use all active agents</span></label>
              {!useAll && (
                <>
                  <div className="selector-actions"><button type="button" className="btn btn-ghost btn-sm" onClick={selectOnline}>Select online ({onlineAgents.length})</button><span className="text-muted">{selectedAgentIds.length} selected</span></div>
                  <div className="agent-checkboxes">
                    {agents.filter(a => a.is_active).map(agent => (
                      <label key={agent.id} className="checkbox-label agent-check">
                        <input type="checkbox" checked={selectedAgentIds.includes(agent.id)} onChange={() => toggleAgent(agent.id)} />
                        <span className={`mini-dot ${agent.infrastructure_status === 'online' ? 'online':'offline'}`}></span>
                        <span>{agent.name}</span>
                        <span className="text-muted">{agent.model_name ? `· ${agent.model_name.split('/').pop()}` : ''}</span>
                      </label>
                    ))}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="form-actions">
          <button type="button" className="btn btn-ghost" onClick={() => setPrompt(DEFAULT_PROMPT)}>Reset prompt</button>
          <button type="submit" className="btn btn-primary btn-execute" disabled={submitting || !prompt.trim()}>{submitting ? <><span className="spinner"></span> Starting...</> : '▶ Start Task'}</button>
        </div>
      </form>

      {(activeTask || messages.length > 0) && (
        <div className="execution-results">
          {activeTask && (
            <div className="run-banner card">
              <div><strong>Task #{activeTask.id}</strong> <span className={`badge badge-${activeTask.status}`}>{activeTask.status}</span></div>
              <div className="text-muted">Strategy: {strategy} · {useAll ? 'all active agents' : `${selectedAgentIds.length} selected agents`} · Open Results tab for full history</div>
            </div>
          )}
          {activeTask && activeTask.status !== 'completed' && activeTask.status !== 'failed' && !sseDone && (
            <div className="running-indicator card"><span className="spinner"></span><span>Task running — live updates below (chat, logs, output)</span></div>
          )}
          <div className="results-grid">
            <div className="results-col"><LogViewer messages={taskMessages} /></div>
            <div className="results-col">
              {activeTask ? <OutputPanel task={activeTask} /> : <div className="card" style={{padding:16}}><p className="text-muted">Output will appear when task completes.</p></div>}
            </div>
          </div>
          {activeTask && <TaskChat projectId={activeTask.project_id || null} taskId={activeTask.id} />}
        </div>
      )}
    </div>
  );
}
