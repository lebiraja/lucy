import { useMemo, useState } from 'react'
import { api, usePolling } from '../lib/api.js'
import { formatDate, truncate } from '../lib/format.js'
import { Badge, Button, Card, EmptyState, Icon, LoadingBlock, Modal, Progress, SectionHeader, StatCard } from './UI.jsx'

const CHECK_TONES = { pass: 'success', warn: 'warning', fail: 'danger' }
const PRIORITIES = ['normal', 'high', 'critical', 'low']

export default function Quality({ notify }) {
  const dashboard = usePolling('/quality/dashboard?limit=30', 15000)
  const security = usePolling('/quality/security', 20000)
  const tasks = usePolling('/tasks?limit=50', 12000)
  const [reworkTask, setReworkTask] = useState(null)
  const [reason, setReason] = useState('')
  const [priority, setPriority] = useState('normal')
  const [busy, setBusy] = useState(false)

  const taskMap = useMemo(() => Object.fromEntries((tasks.data || []).map((task) => [task.id, task])), [tasks.data])
  const metrics = dashboard.data
  const posture = security.data

  const openRework = (taskId) => {
    setReworkTask(taskId)
    setReason('')
    setPriority('normal')
  }

  const submitRework = async (event) => {
    event.preventDefault()
    if (!reason.trim()) return
    setBusy(true)
    try {
      await api(`/quality/tasks/${reworkTask}/request-rework`, {
        method: 'POST',
        body: JSON.stringify({ task_id: reworkTask, reason: reason.trim(), priority, issues: [] }),
      })
      notify(`Rework requested for task #${reworkTask}.`, 'warning')
      setReworkTask(null)
      dashboard.refresh()
      security.refresh()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="quality-page">
      <SectionHeader
        eyebrow="Trust and safety"
        title="Quality"
        description="See how well the team is delivering, request rework, and review security posture."
        action={<Button variant="ghost" icon="refresh" onClick={() => { dashboard.refresh(); security.refresh(); tasks.refresh() }}>Refresh</Button>}
      />

      {(dashboard.loading || security.loading) && !metrics && !posture && <LoadingBlock label="Checking quality…" />}
      {dashboard.error && <div className="error-banner">{dashboard.error}</div>}
      {security.error && <div className="error-banner">{security.error}</div>}

      {metrics && (
        <div className="stat-grid quality-stats">
          <StatCard label="Average quality" value={`${metrics.average_quality_score}/10`} hint={`${metrics.total_tasks_evaluated} tasks evaluated`} icon="spark" tone={metrics.average_quality_score >= 8 ? 'success' : 'warning'} />
          <StatCard label="Approval rate" value={`${metrics.approval_rate}%`} hint="Deliverables meeting the gate" icon="check" tone={metrics.approval_rate >= 80 ? 'success' : 'warning'} />
          <StatCard label="Rework rate" value={`${metrics.rework_rate}%`} hint={`${metrics.average_rework_cycles} avg cycles`} icon="refresh" tone={metrics.rework_rate > 20 ? 'danger' : 'success'} />
          <StatCard label="Security score" value={posture ? `${posture.score}/100` : '—'} hint={posture ? `${posture.status} posture` : 'Checking…'} icon="shield" tone={posture?.status === 'healthy' ? 'success' : posture?.status === 'critical' ? 'danger' : 'warning'} />
        </div>
      )}

      <div className="quality-layout">
        <div className="quality-main">
          {posture && (
            <Card className="security-card">
              <div className="panel-head">
                <div>
                  <div className="eyebrow">Security posture</div>
                  <h3>{posture.status === 'healthy' ? 'Everything looks healthy' : posture.status === 'critical' ? 'Needs immediate attention' : 'A few items need attention'}</h3>
                </div>
                <Badge tone={posture.status === 'healthy' ? 'success' : posture.status === 'critical' ? 'danger' : 'warning'} dot>{posture.status}</Badge>
              </div>
              <Progress value={posture.score} />
              <div className="security-checks">
                {posture.checks.map((check) => (
                  <div className="security-check" key={check.key}>
                    <span className={`security-icon ${CHECK_TONES[check.status]}`}><Icon name={check.status === 'pass' ? 'check' : check.status === 'warn' ? 'alert' : 'shield'} size={15} /></span>
                    <div>
                      <strong>{check.label}</strong>
                      <span>{check.message}</span>
                      {check.items?.length > 0 && (
                        <div className="security-items">
                          {check.items.map((item) => <span key={`${check.key}-${item.id || item.task_id || item.name}`}>{item.name || item.title || `Task #${item.task_id}`}</span>)}
                        </div>
                      )}
                    </div>
                    <Badge tone={CHECK_TONES[check.status]}>{check.status}</Badge>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {metrics && (
            <Card className="detail-panel">
              <div className="panel-head"><h3>Recent deliverables</h3><Badge>{metrics.recent_ratings?.length || 0}</Badge></div>
              {(!metrics.recent_ratings || metrics.recent_ratings.length === 0) && (
                <EmptyState icon="spark" title="No quality reviews yet" description="Quality ratings appear after the team validates delivered work." />
              )}
              {(metrics.recent_ratings || []).map((rating) => {
                const task = taskMap[rating.task_id]
                return (
                  <div className="quality-row" key={rating.id}>
                    <div className="quality-score" data-tone={rating.overall_score >= 8 ? 'success' : rating.overall_score >= 5 ? 'warning' : 'danger'}>
                      {Number(rating.overall_score || 0).toFixed(1)}
                    </div>
                    <div className="quality-row-main">
                      <strong>{task ? truncate(task.prompt, 100) : `Task #${rating.task_id}`}</strong>
                      <small>Task #{rating.task_id} · {formatDate(rating.created_at)} · {rating.rework_count || 0} rework cycles</small>
                      {rating.detailed_feedback && <p>{truncate(rating.detailed_feedback, 160)}</p>}
                    </div>
                    <div className="quality-row-actions">
                      <Badge tone={rating.approved ? 'success' : 'warning'}>{rating.approved ? 'Approved' : 'Not approved'}</Badge>
                      {rating.rework_required && <Badge tone="danger">Rework</Badge>}
                      <Button size="sm" variant="ghost" icon="refresh" onClick={() => openRework(rating.task_id)}>Request rework</Button>
                    </div>
                  </div>
                )
              })}
            </Card>
          )}
        </div>

        <div className="quality-side">
          {metrics && (
            <Card className="detail-panel">
              <div className="panel-head"><h3>Score distribution</h3><Badge>latest review per task</Badge></div>
              <Distribution label="9–10 Excellent" value={metrics.scores_9_10} total={metrics.total_tasks_evaluated} tone="success" />
              <Distribution label="7–8 Good" value={metrics.scores_7_8} total={metrics.total_tasks_evaluated} tone="info" />
              <Distribution label="5–6 Needs work" value={metrics.scores_5_6} total={metrics.total_tasks_evaluated} tone="warning" />
              <Distribution label="Below 5 Poor" value={metrics.scores_below_5} total={metrics.total_tasks_evaluated} tone="danger" />
            </Card>
          )}

          {metrics && (
            <Card className="detail-panel">
              <div className="panel-head"><h3>Top performers</h3><Badge>quality</Badge></div>
              {(!metrics.top_performers || metrics.top_performers.length === 0) && <p className="muted">No agent quality data yet.</p>}
              {(metrics.top_performers || []).map((agent, index) => (
                <div className="performer-row" key={agent.agent_id}>
                  <span className="performer-rank">{index + 1}</span>
                  <div><strong>{agent.agent_name}</strong><small>{agent.tasks} rating(s)</small></div>
                  <Badge tone="success">{Number(agent.avg_score).toFixed(1)}/10</Badge>
                </div>
              ))}
            </Card>
          )}
        </div>
      </div>

      <Modal
        open={Boolean(reworkTask)}
        onClose={() => setReworkTask(null)}
        title={`Request rework for task #${reworkTask || ''}`}
        description="The team will see this as a quality issue and revisit the deliverable."
      >
        <form className="form-stack" onSubmit={submitRework}>
          <label className="field">
            <span>What needs to change?</span>
            <textarea rows={4} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain the issue clearly so the team can fix it." autoFocus />
          </label>
          <label className="field">
            <span>Priority</span>
            <select value={priority} onChange={(event) => setPriority(event.target.value)}>
              {PRIORITIES.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </label>
          <div className="form-actions">
            <Button type="button" variant="ghost" onClick={() => setReworkTask(null)}>Cancel</Button>
            <Button type="submit" icon="refresh" disabled={busy || !reason.trim()}>{busy ? 'Requesting…' : 'Request rework'}</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}

function Distribution({ label, value, total, tone }) {
  const percent = total ? Math.round((value / total) * 100) : 0
  return (
    <div className="distribution-row">
      <div><span>{label}</span><strong>{value}</strong></div>
      <div className={`distribution-bar tone-${tone}`}><span style={{ width: `${percent}%` }} /></div>
    </div>
  )
}
