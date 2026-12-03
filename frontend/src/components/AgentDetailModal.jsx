import { useState } from 'react'
import { api, usePolling } from '../lib/api.js'
import { agentStatus, formatLatency, formatPercent, roleLabel, taskLabel, timeAgo, titleCase, toneFor, truncate } from '../lib/format.js'
import { Badge, Button, Icon, LoadingBlock, Modal } from './UI.jsx'

export default function AgentDetailModal({ agent, agents, work, busy, onClose, onEdit, onRetrain, onAction, notify }) {
  const performance = usePolling(`/agents/${agent.id}/performance`, 15000)
  const parent = agents.find((item) => item.id === agent.parent_id)
  const status = agentStatus(agent)
  const paused = ['paused', 'stopped', 'inactive'].includes(agent.operational_status) || !agent.is_active
  const stats = performance.data?.performance

  const copyEndpoint = async () => {
    try {
      await navigator.clipboard.writeText(agent.endpoint)
      notify('Endpoint copied.')
    } catch {
      notify('Could not copy the endpoint.', 'error')
    }
  }

  return (
    <Modal open onClose={onClose} wide title={agent.name} description={`${roleLabel(agent.role)} · ${agent.endpoint}`}>
      <div className="agent-detail">
        <div className="endpoint-panel">
          <div className="endpoint-panel-main">
            <span className="eyebrow">Model address / IP</span>
            <code>{agent.endpoint}</code>
          </div>
          <Button variant="ghost" size="sm" icon="copy" onClick={copyEndpoint}>Copy</Button>
        </div>

        <div className="detail-facts">
          <Fact label="Status" value={<Badge tone={toneFor(status)} dot>{titleCase(status)}</Badge>} />
          <Fact label="Role" value={roleLabel(agent.role)} />
          <Fact label="Model" value={agent.model_name || 'Not detected'} />
          <Fact label="Reports to" value={parent ? parent.name : 'No parent'} />
          <Fact label="Context window" value={`${Number(agent.context_window_tokens || 0).toLocaleString()} tokens`} />
          <Fact label="Max output" value={`${Number(agent.max_tokens || 0).toLocaleString()} tokens`} />
          <Fact label="Average latency" value={formatLatency(agent.avg_response_time_ms)} />
          <Fact label="Crashes" value={agent.crash_count || 0} />
          <Fact label="Last seen" value={timeAgo(agent.last_heartbeat)} />
          <Fact label="Warm" value={agent.is_warm ? 'Yes, model loaded' : 'No'} />
          <Fact label="Temperature" value={agent.temperature} />
          <Fact label="Top P" value={agent.top_p} />
        </div>

        <section className="detail-section">
          <div className="panel-head">
            <h3>Current work</h3>
            {work?.current ? <Badge tone="warning" dot>Active task</Badge> : <Badge>Idle</Badge>}
          </div>
          {work?.current ? (
            <div className="current-work-card">
              <strong>{truncate(work.current.task.prompt, 220)}</strong>
              <span>{work.current.step.step_label || 'Working step'} · started {timeAgo(work.current.step.created_at || work.current.task.created_at)}</span>
              <div className="current-work-meta">
                <Badge tone={toneFor(work.current.step.status)}>{taskLabel(work.current.step.status)}</Badge>
                <Badge>Task #{work.current.task.id}</Badge>
                {work.current.task.project_id && <Badge>Project #{work.current.task.project_id}</Badge>}
              </div>
            </div>
          ) : (
            <p className="muted">No active task right now. This teammate is available for new work.</p>
          )}
          {work?.recent?.length > 0 && (
            <div className="recent-work-list">
              {work.recent.slice(0, 4).map(({ task, step }) => (
                <div className="work-row" key={`${task.id}-${step.id}`}>
                  <span className={`status-dot ${step.status === 'completed' ? 'online' : step.status === 'failed' ? 'offline' : 'busy'}`} />
                  <div>
                    <strong>{truncate(task.prompt, 100)}</strong>
                    <small>{step.step_label || 'Step'} · Task #{task.id} · {timeAgo(step.created_at || task.created_at)}</small>
                  </div>
                  <Badge tone={toneFor(step.status)}>{taskLabel(step.status)}</Badge>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="detail-section">
          <div className="panel-head"><h3>Performance</h3><Badge>last 100 responses</Badge></div>
          {performance.loading && !performance.data && <LoadingBlock label="Loading performance…" />}
          {performance.error && <div className="form-error">{performance.error}</div>}
          {stats && (
            <div className="performance-grid">
              <Fact label="Requests" value={stats.total_requests || 0} />
              <Fact label="Success rate" value={formatPercent(stats.success_rate)} />
              <Fact label="Average response" value={formatLatency(stats.avg_response_ms)} />
              <Fact label="Last 24 hours" value={stats.last_24h || 0} />
            </div>
          )}
          {stats && !stats.total_requests && <p className="muted">No requests have been recorded for this teammate yet.</p>}
        </section>

        <TokenPolicyPanel agent={agent} notify={notify} />

        <div className="agent-detail-actions">
          <Button
            variant="ghost"
            icon={paused ? 'play' : 'stop'}
            onClick={() => onAction(agent, paused ? 'resume' : 'pause')}
            disabled={busy}
          >
            {paused ? 'Resume' : 'Pause'}
          </Button>
          <Button variant="ghost" icon="stop" onClick={() => onAction(agent, 'stop')} disabled={busy || agent.operational_status === 'stopped'}>Stop</Button>
          <Button variant="ghost" icon="spark" onClick={() => onRetrain(agent)} disabled={busy}>Retrain</Button>
          <Button variant="ghost" icon="edit" onClick={() => onEdit(agent)} disabled={busy}>Edit</Button>
          <Button variant="ghost" className="btn-danger" icon="trash" onClick={() => onAction(agent, 'delete')} disabled={busy}>Delete</Button>
        </div>
      </div>
    </Modal>
  )
}

function TokenPolicyPanel({ agent, notify }) {
  const tokenConfig = usePolling(`/agents/${agent.id}/token-config`, 20000)
  const [draft, setDraft] = useState(null)
  const [saving, setSaving] = useState(false)
  const policy = tokenConfig.data
  const values = draft || {
    min: policy?.min_output_tokens ?? '',
    max: policy?.max_output_tokens ?? '',
    auto: policy?.auto_reference_context ?? true,
  }

  const save = async () => {
    setSaving(true)
    try {
      await api(`/agents/${agent.id}/token-config`, {
        method: 'PUT',
        body: JSON.stringify({
          min_output_tokens: Number(values.min),
          max_output_tokens: Number(values.max),
          auto_reference_context: Boolean(values.auto),
        }),
      })
      setDraft(null)
      tokenConfig.refresh()
      notify('Token policy saved.')
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="detail-section">
      <div className="panel-head"><h3>Token policy</h3><Badge>{policy ? `${Number(policy.context_window_tokens).toLocaleString()} ctx` : 'Loading'}</Badge></div>
      {tokenConfig.loading && !policy && <LoadingBlock label="Loading token policy…" />}
      {tokenConfig.error && <div className="form-error">{tokenConfig.error}</div>}
      {policy && (
        <>
          <div className="token-grid">
            <label className="field"><span>Minimum output</span><input type="number" min="64" value={values.min} onChange={(event) => setDraft({ ...values, min: event.target.value })} /></label>
            <label className="field"><span>Maximum output</span><input type="number" min="64" value={values.max} onChange={(event) => setDraft({ ...values, max: event.target.value })} /></label>
            <label className="check-line token-check"><input type="checkbox" checked={Boolean(values.auto)} onChange={(event) => setDraft({ ...values, auto: event.target.checked })} /> Auto-size context references</label>
          </div>
          <p className="token-note">Currently using {Number(policy.current_max_tokens).toLocaleString()} max output tokens. Recommended: {Number(policy.recommended_max_tokens).toLocaleString()}.</p>
          <div className="form-actions">
            <Button size="sm" variant="ghost" icon="check" onClick={save} disabled={saving || !draft}>{saving ? 'Saving…' : 'Save token policy'}</Button>
          </div>
        </>
      )}
    </section>
  )
}

function Fact({ label, value }) {
  return (
    <div className="detail-fact">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}
