import { useState, useEffect, useCallback } from 'react';
import { apiGet } from '../hooks/useApi';
import OutputPanel from './OutputPanel';
import LogViewer from './LogViewer';
import TaskChat from './TaskChat';
import './Progress.css';

export default function Progress() {
  const [tasks, setTasks] = useState([]);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [selectedTaskDetails, setSelectedTaskDetails] = useState(null);
  const [taskLogs, setTaskLogs] = useState([]);
  const [loadingTasks, setLoadingTasks] = useState(true);

  const fetchTasks = useCallback(async () => {
    try {
      const data = await apiGet('/tasks?limit=50');
      setTasks(data || []);
      setSelectedTaskId(prev => (data?.length > 0 && !prev ? data[0].id : prev));
    } catch (e) { console.error(e); }
    finally { setLoadingTasks(false); }
  }, []);

  useEffect(() => {
    queueMicrotask(fetchTasks);
    const interval = setInterval(fetchTasks, 6000);
    return () => clearInterval(interval);
  }, [fetchTasks]);

  useEffect(() => {
    if (!selectedTaskId) return;
    let poll;
    const fetchDetails = async () => {
      try {
        const [taskData, logsData] = await Promise.all([
          apiGet(`/tasks/${selectedTaskId}`),
          apiGet(`/tasks/${selectedTaskId}/logs`).catch(() => []),
        ]);
        setSelectedTaskDetails(taskData);
        setTaskLogs(logsData || []);
        if (taskData.status === 'completed' || taskData.status === 'failed') clearInterval(poll);
      } catch (e) { console.error(e); }
    };
    fetchDetails();
    poll = setInterval(fetchDetails, 2500);
    return () => clearInterval(poll);
  }, [selectedTaskId]);

  return (
    <div className="progress-page fade-in">
      <div className="page-header compact">
        <div><h1>Results & Communication</h1><p className="page-subtitle">Select a task to inspect agent steps, chat, and logs in real time.</p></div>
        <button className="btn btn-ghost" onClick={fetchTasks}>↻ Refresh</button>
      </div>

      <div className="progress-layout">
        <aside className="progress-sidebar card">
          <div className="sidebar-title">Task History</div>
          {loadingTasks && tasks.length === 0 ? <div className="empty-state">Loading...</div> : tasks.length === 0 ? <div className="empty-state">No tasks yet. Run one from “Run Task”.</div> : (
            <div className="task-list">
              {tasks.map(task => (
                <button key={task.id} className={`task-list-item ${selectedTaskId === task.id ? 'active':''}`} onClick={() => setSelectedTaskId(task.id)}>
                  <div className="task-item-top"><span className="task-id">#{task.id}</span><span className={`badge badge-${task.status}`}>{task.status}</span></div>
                  <div className="task-prompt">{task.prompt}</div>
                  <div className="task-meta"><span>{task.strategy}</span><span>{task.created_at ? new Date(task.created_at).toLocaleTimeString() : ''}</span></div>
                </button>
              ))}
            </div>
          )}
        </aside>

        <main className="progress-main">
          {!selectedTaskDetails ? <div className="card empty-state">Select a task to view details, agent communication, and outputs.</div> : (
            <div className="task-detail-view">
              <div className="detail-header card">
                <div className="detail-meta-row"><span className="badge badge-info">{selectedTaskDetails.strategy}</span><span className={`badge badge-${selectedTaskDetails.status}`}>{selectedTaskDetails.status}</span><span className="text-muted">Task #{selectedTaskDetails.id}</span></div>
                <div className="detail-prompt-label">Prompt</div>
                <div className="detail-prompt">{selectedTaskDetails.prompt}</div>
              </div>
              <div className="detail-grid">
                <OutputPanel task={selectedTaskDetails} />
                <LogViewer messages={taskLogs} />
              </div>
              <TaskChat projectId={selectedTaskDetails.project_id || null} taskId={selectedTaskDetails.id} />
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
