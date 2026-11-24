import { useState, useEffect, useRef, useCallback } from 'react';
import { apiGet } from '../hooks/useApi';
import { useWebSocket } from '../hooks/useWebSocket';
import './TaskChat.css';

export default function TaskChat({ projectId, taskId, onClose }) {
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const endRef = useRef(null);
  const timerRef = useRef(null);
  const chatPath = projectId ? `/projects/${projectId}/tasks/${taskId}/chat` : `/tasks/${taskId}/chat`;
  const { messages: wsEvents, isConnected } = useWebSocket(`/api/ws/logs/${taskId}`);

  const loadMessages = useCallback(async () => {
    if (!taskId) return;
    try { setMessages(await apiGet(chatPath)); } catch (e) { console.error(e); } finally { setLoading(false); }
  }, [chatPath, taskId]);

  useEffect(() => { queueMicrotask(loadMessages); }, [loadMessages]);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);
  useEffect(() => {
    if (!autoRefresh || !wsEvents.length || timerRef.current) return;
    timerRef.current = setTimeout(() => { timerRef.current = null; loadMessages(); }, 500);
  }, [wsEvents.length, autoRefresh, loadMessages]);
  useEffect(() => {
    if (!autoRefresh) return;
    const i = setInterval(loadMessages, 5000);
    return () => clearInterval(i);
  }, [autoRefresh, loadMessages]);
  useEffect(() => () => { if (timerRef.current) clearTimeout(timerRef.current); }, []);

  const fmt = (t) => t ? new Date(t).toLocaleTimeString() : '';
  const typeClass = (t) => (t === 'system' || t === 'notification') ? 'meta' : 'agent';

  return (
    <div className="task-chat card">
      <div className="task-chat-header">
        <div>
          <h3>Agent Communication</h3>
          <p className="chat-subtitle">Task #{taskId} · {isConnected ? 'live stream connected' : 'reconnecting'} · updates in real time</p>
        </div>
        <div className="chat-header-right">
          <label className="auto-refresh-toggle"><input type="checkbox" checked={autoRefresh} onChange={e => setAutoRefresh(e.target.checked)} /> Auto-refresh</label>
          {onClose && <button className="btn btn-ghost btn-sm" onClick={onClose}>Close</button>}
        </div>
      </div>

      <div className="task-chat-messages">
        {loading ? <div className="empty-state"><span className="spinner"></span> Loading conversation...</div> : messages.length === 0 ? (
          <div className="empty-state">No agent messages yet. They will appear here during execution.</div>
        ) : messages.map((msg, i) => (
          <div key={msg.id || i} className={`chat-message ${typeClass(msg.message_type)}`}>
            <div className="message-header">
              <div className="message-sender-info">
                <span className="message-sender">{msg.sender_name || 'System'}</span>
                {msg.sender_role && <span className="sender-role">{String(msg.sender_role).toUpperCase()}</span>}
                {msg.message_type && <span className="msg-type">{msg.message_type}</span>}
              </div>
              <span className="message-time">{fmt(msg.timestamp)}</span>
            </div>
            <div className="message-content"><p>{msg.message}</p></div>
          </div>
        ))}
        <div ref={endRef} />
      </div>
    </div>
  );
}
