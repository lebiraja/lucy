import { useState } from 'react'
import { api, useLiveLogs, usePolling } from '../lib/api.js'
import { readable, roleLabel, taskLabel, timeAgo, toneFor, truncate } from '../lib/format.js'
import { Badge, Button, Card, EmptyState, Icon, LoadingBlock, Modal, SectionHeader } from './UI.jsx'

export default function Activity({ onQuickTask, notify }) {
  const tasks = usePolling('/tasks?limit=20', 8000)
  const [selectedId, setSelectedId] = useState(null)
  const [busyAction, setBusyAction] = useState(null)
  const [confirmCancel, setConfirmCancel] = useState(false)
  const { logs, connected } = useLiveLogs(14)
  const activeId = selectedId ?? tasks.data?.[0]?.id ?? null
  const detail = usePolling(activeId ? `/tasks/${activeId}` : null, 4000)
  const chat = usePolling(activeId ? `/tasks/${activeId}/chat` : null, 8000)

  const retryTask = async (task) => {
    setBusyAction('retry')
    try {
      const retried = await api(`/tasks/${task.id}/retry`, { method: 'POST' })
      notify(`Task #${task.id} queued again as task #${retried.id}.`)
      tasks.refresh()
      setSelectedId(retried.id)
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const cancelTask = async (task) => {
    setBusyAction('cancel')
    try {
      await api(`/tasks/${task.id}/cancel`, { method: 'POST' })
      notify(`Task #${task.id} canceled.`, 'warning')
      setConfirmCancel(false)
      tasks.refresh()
      detail.refresh()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setBusyAction(null)
    }
  }

  return (
    <div className="activity-page">
      <SectionHeader
        eyebrow="What is happening"
        title="Activity"
        description="Follow work as it runs, see what each teammate did, and read the final answer."
        action={<Button icon="play" onClick={onQuickTask}>Give a task</Button>}
      />

      <div className="activity-layout">
        <div className="activity-list">
          <Card className="list-head"><strong>Recent work</strong><Badge>{tasks.data?.length || 0}</Badge></Card>
          <Card className="activity-rows">
            {tasks.loading && !tasks.data && <LoadingBlock label="Loading activity…" />}
            {tasks.data && tasks.data.length === 0 && (
              <EmptyState icon="activity" title="Nothing here yet" description="Give your team a task and its progress will show up here." action={<Button size="sm" onClick={onQuickTask}>Give a task</Button>} />
            )}
            {(tasks.data || []).map((task) => (
              <button className={`activity-row ${activeId === task.id ? 'active' : ''}`} key={task.id} onClick={() => setSelectedId(task.id)}>
                <div className="activity-row-top">
                  <strong>{truncate(task.prompt, 80)}</strong>
                  <Badge tone={toneFor(task.status)}>{taskLabel(task.status)}</Badge>
                </div>
                <small>{task.steps?.length || 0} steps · {timeAgo(task.created_at)}</small>
              </button>
            ))}
          </Card>
        </div>

        <div className="activity-detail">
          {detail.loading && !detail.data && <LoadingBlock label="Opening work item…" />}
          {detail.data && (
            <>
              <Card className="detail-hero compact">
                <div className="detail-hero-top">
                  <div>
                    <div className="eyebrow">Task #{detail.data.id}</div>
                    <h2>{truncate(detail.data.prompt, 160)}</h2>
                  </div>
                  <div className="detail-hero-actions">
                    <Badge tone={toneFor(detail.data.status)} dot>{taskLabel(detail.data.status)}</Badge>
                    {['pending', 'running'].includes(detail.data.status) && (
                      <Button size="sm" variant="ghost" icon="stop" onClick={() => setConfirmCancel(true)} disabled={Boolean(busyAction)}>Cancel</Button>
                    )}
                    {['completed', 'failed'].includes(detail.data.status) && (
                      <Button size="sm" variant="ghost" icon="refresh" onClick={() => retryTask(detail.data)} disabled={Boolean(busyAction)}>
                        {busyAction === 'retry' ? 'Queueing…' : 'Retry task'}
                      </Button>
                    )}
                  </div>
                </div>
                <div className="detail-meta">
                  <span><Icon name="clock" size={15} /> Started {timeAgo(detail.data.created_at)}</span>
                  <span><Icon name="team" size={15} /> {detail.data.steps?.length || 0} teammate steps</span>
                </div>
              </Card>

              {detail.data.final_output && (
                <Card className="output-card">
                  <div className="panel-head"><h3>Final answer</h3><Badge tone="success"><Icon name="check" size={12} /> Ready</Badge></div>
                  <pre className="output-text">{detail.data.final_output}</pre>
                </Card>
              )}

              <Card className="detail-panel">
                <div className="panel-head"><h3>Who did what</h3><Badge>{detail.data.steps?.length || 0}</Badge></div>
                {(!detail.data.steps || detail.data.steps.length === 0) && <p className="muted">Steps will appear as teammates start working.</p>}
                {(detail.data.steps || []).map((step) => (
                  <div className="step-row" key={step.id}>
                    <span className={`step-marker ${toneFor(step.status)}`}>{step.status === 'completed' ? <Icon name="check" size={13} /> : step.step_order + 1}</span>
                    <div className="step-body">
                      <div className="step-head"><strong>{step.agent_name || 'Teammate'}</strong><Badge tone="neutral">{roleLabel(step.agent_role)}</Badge>{step.duration_ms && <small>{(step.duration_ms / 1000).toFixed(1)}s</small>}</div>
                      <p>{truncate(step.response || step.input_prompt, 180)}</p>
                      {step.response && step.response.length > 180 && (
                        <details><summary>Read full response</summary><pre className="output-text small">{step.response}</pre></details>
                      )}
                    </div>
                  </div>
                ))}
              </Card>

              <Card className="detail-panel">
                <div className="panel-head"><h3>Conversation</h3><Badge>{chat.data?.length || 0}</Badge></div>
                {(!chat.data || chat.data.length === 0) && <p className="muted">Messages between teammates will appear here.</p>}
                {(chat.data || []).map((message) => (
                  <div className="chat-row" key={message.id}>
                    <strong>{message.sender_name || 'System'}</strong>
                    {message.sender_role && <small>{roleLabel(message.sender_role)}</small>}
                    <p>{readable(message.message)}</p>
                  </div>
                ))}
              </Card>
            </>
          )}
        </div>
      </div>

      <Modal
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        title="Cancel this task?"
        description={detail.data ? `Task #${detail.data.id}` : ''}
      >
        <p className="confirm-copy">This is a best-effort stop. Lucy will mark the task as failed and ignore any late result from the current step.</p>
        <div className="form-actions">
          <Button variant="ghost" onClick={() => setConfirmCancel(false)}>Keep running</Button>
          <Button className="btn-danger" icon="stop" onClick={() => cancelTask(detail.data)} disabled={busyAction === 'cancel'}>
            {busyAction === 'cancel' ? 'Canceling…' : 'Cancel task'}
          </Button>
        </div>
      </Modal>

      <section className="activity-feed">
        <SectionHeader
          eyebrow="Behind the scenes"
          title="Live system feed"
          description="Technical events shown in plain language as they happen."
          action={<span className={`live-pill ${connected ? 'on' : ''}`}><span />{connected ? 'Live' : 'Connecting'}</span>}
        />
        <Card className="feed-grid">
          {logs.length === 0 && <p className="muted feed-empty">Waiting for events…</p>}
          {logs.slice().reverse().map((log, index) => (
            <div className="feed-item" key={`${log.id || log.timestamp || index}-${index}`}>
              <span className={`feed-dot ${toneFor(log.level)}`} />
              <div><strong>{readable(log.message, log.type || 'System event')}</strong><small>{timeAgo(log.timestamp)} · {log.source || log.level || 'system'}</small></div>
            </div>
          ))}
        </Card>
      </section>
    </div>
  )
}
