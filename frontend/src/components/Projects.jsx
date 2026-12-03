import { useEffect, useState } from 'react'
import { api, usePolling } from '../lib/api.js'
import { formatDate, projectLabel, projectProgress, PROJECT_STAGES, readable, summarize, taskLabel, timeAgo, toneFor, truncate } from '../lib/format.js'
import { Badge, Button, Card, EmptyState, Icon, LoadingBlock, Modal, Progress, SectionHeader } from './UI.jsx'

export default function Projects({ onNewProject, notify, onNavigate }) {
  const projects = usePolling('/projects', 12000)
  const [selectedId, setSelectedId] = useState(null)
  const [starting, setStarting] = useState(false)
  const [lifecycleBusy, setLifecycleBusy] = useState(null)
  const [confirm, setConfirm] = useState(null)

  useEffect(() => {
    if (!selectedId && projects.data?.length) setSelectedId(projects.data[0].id)
  }, [projects.data, selectedId])

  const detail = usePolling(selectedId ? `/projects/${selectedId}` : null, 10000)
  const planning = usePolling(selectedId ? `/projects/${selectedId}/planning` : null, 10000)
  const work = usePolling(selectedId ? `/projects/${selectedId}/tasks` : null, 10000)
  const updates = usePolling(selectedId ? `/projects/${selectedId}/messages` : null, 10000)

  const startPlanning = async () => {
    setStarting(true)
    try {
      await api(`/projects/${selectedId}/start-planning`, { method: 'POST' })
      notify('Planning started. Lucy is putting together the plan.')
      detail.refresh()
      projects.refresh()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setStarting(false)
    }
  }

  const refreshDetail = () => {
    detail.refresh()
    projects.refresh()
    planning.refresh()
    work.refresh()
    updates.refresh()
  }

  const runLifecycle = async (action) => {
    setLifecycleBusy(action)
    try {
      await api(`/projects/${selectedId}/${action}`, { method: 'POST' })
      const messages = {
        pause: 'Project paused. You can resume it any time.',
        resume: 'Project resumed.',
        cancel: 'Project canceled and marked for attention.',
        retry: 'Project workflow restarted.',
        advance: 'Project moved to the next stage.',
      }
      notify(messages[action])
      setConfirm(null)
      refreshDetail()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setLifecycleBusy(null)
    }
  }

  const requestLifecycle = (action) => {
    if (action === 'cancel') {
      setConfirm('cancel')
      return
    }
    runLifecycle(action)
  }

  const stage = PROJECT_STAGES[Math.min(PROJECT_STAGES.length - 1, Math.max(0, Math.round((detail.data ? projectProgress(detail.data.status) : 0) / 20) - 1))]

  return (
    <div className="projects-page">
      <SectionHeader
        eyebrow="Outcomes"
        title="Projects"
        description="A project is a bigger goal that Lucy plans, assigns, and tracks for you."
        action={<Button icon="plus" onClick={onNewProject}>New project</Button>}
      />

      {projects.loading && !projects.data && <LoadingBlock label="Loading projects…" />}
      {projects.error && <div className="error-banner">{projects.error}</div>}

      {projects.data && projects.data.length === 0 && (
        <Card>
          <EmptyState
            icon="projects"
            title="Your project board is empty"
            description="Start a project by describing what you want to build. Lucy will create the plan and assign the work."
            action={<Button icon="plus" onClick={onNewProject}>Start a project</Button>}
          />
        </Card>
      )}

      {projects.data && projects.data.length > 0 && (
        <div className="projects-layout">
          <div className="projects-list">
            {projects.data.map((project) => (
              <button
                className={`project-row ${project.id === selectedId ? 'active' : ''}`}
                key={project.id}
                onClick={() => setSelectedId(project.id)}
              >
                <div className="project-row-top">
                  <strong>{project.title}</strong>
                  <Badge tone={toneFor(project.status)} dot>{projectLabel(project.status)}</Badge>
                </div>
                <p>{truncate(project.client_requirements, 110)}</p>
                <Progress value={projectProgress(project.status)} />
                <div className="project-row-foot"><span>{timeAgo(project.created_at)}</span><span>{stage || 'Request'}</span></div>
              </button>
            ))}
          </div>

          <div className="project-detail">
            {detail.loading && !detail.data && <LoadingBlock label="Opening project…" />}
            {detail.data && (
              <>
                <Card className="detail-hero">
                  <div className="detail-hero-top">
                    <div>
                      <div className="eyebrow">Project #{detail.data.id}</div>
                      <h2>{detail.data.title}</h2>
                    </div>
                    <Badge tone={toneFor(detail.data.status)} dot>{projectLabel(detail.data.status)}</Badge>
                  </div>
                  <p>{detail.data.client_requirements}</p>
                  <div className="detail-meta">
                    <span><Icon name="clock" size={15} /> Added {formatDate(detail.data.created_at)}</span>
                    {detail.data.deadline && <span><Icon name="clock" size={15} /> Due {formatDate(detail.data.deadline)}</span>}
                  </div>
                  {detail.data.status === 'intake' && (
                    <div className="detail-action">
                      <div><strong>Ready for a plan?</strong><span>Lucy will review your request and assign the right specialists.</span></div>
                      <Button icon="spark" onClick={startPlanning} disabled={starting}>{starting ? 'Starting…' : 'Start planning'}</Button>
                    </div>
                  )}

                  <div className="lifecycle-bar">
                    <div>
                      <strong>Project controls</strong>
                      <span>Pause, resume, retry, or move this project forward.</span>
                    </div>
                    <div className="lifecycle-actions">
                      {['planning', 'planning_review', 'technical_strategy', 'in_progress', 'monitoring'].includes(detail.data.status) && (
                        <Button variant="ghost" size="sm" icon="stop" onClick={() => requestLifecycle('pause')} disabled={Boolean(lifecycleBusy)}>
                          {lifecycleBusy === 'pause' ? 'Pausing…' : 'Pause'}
                        </Button>
                      )}
                      {detail.data.status === 'on_hold' && (
                        <Button variant="ghost" size="sm" icon="play" onClick={() => requestLifecycle('resume')} disabled={Boolean(lifecycleBusy)}>
                          {lifecycleBusy === 'resume' ? 'Resuming…' : 'Resume'}
                        </Button>
                      )}
                      {['failed', 'completed', 'on_hold'].includes(detail.data.status) && (
                        <Button variant="ghost" size="sm" icon="refresh" onClick={() => requestLifecycle('retry')} disabled={Boolean(lifecycleBusy)}>
                          {lifecycleBusy === 'retry' ? 'Retrying…' : 'Retry workflow'}
                        </Button>
                      )}
                      {['planning', 'planning_review', 'technical_strategy', 'in_progress', 'monitoring'].includes(detail.data.status) && (
                        <Button variant="ghost" size="sm" icon="arrow" onClick={() => requestLifecycle('advance')} disabled={Boolean(lifecycleBusy)}>
                          {lifecycleBusy === 'advance' ? 'Advancing…' : 'Advance stage'}
                        </Button>
                      )}
                      {detail.data.status !== 'completed' && detail.data.status !== 'failed' && (
                        <Button variant="ghost" size="sm" className="btn-danger" icon="trash" onClick={() => requestLifecycle('cancel')} disabled={Boolean(lifecycleBusy)}>
                          Cancel project
                        </Button>
                      )}
                    </div>
                  </div>
                </Card>

                <Card className="stage-card">
                  <div className="section-mini-title">Project journey</div>
                  <div className="stage-track">
                    {PROJECT_STAGES.map((item, index) => {
                      const current = PROJECT_STAGES.indexOf(stage)
                      return (
                        <div className={`stage ${index <= current ? 'reached' : ''}`} key={item}>
                          <span className="stage-dot">{index < current ? <Icon name="check" size={12} /> : index + 1}</span>
                          <small>{item}</small>
                        </div>
                      )
                    })}
                  </div>
                </Card>

                <div className="detail-columns">
                  <Card className="detail-panel">
                    <div className="panel-head"><h3>Work items</h3><Badge>{work.data?.length || 0}</Badge></div>
                    {(!work.data || work.data.length === 0) && <p className="muted">No work items yet. They appear once the plan is approved.</p>}
                    {(work.data || []).map((task) => (
                      <button className="mini-row" key={task.id} onClick={() => onNavigate('activity')}>
                        <span className={`status-dot ${task.status === 'completed' ? 'online' : task.status === 'failed' ? 'offline' : 'busy'}`} />
                        <span className="mini-main"><strong>{truncate(task.prompt, 92)}</strong><small>{task.steps?.length || 0} steps · {timeAgo(task.created_at)}</small></span>
                        <Badge tone={toneFor(task.status)}>{taskLabel(task.status)}</Badge>
                      </button>
                    ))}
                  </Card>

                  <Card className="detail-panel">
                    <div className="panel-head"><h3>The plan</h3><Badge>{planning.data?.length || 0}</Badge></div>
                    {(!planning.data || planning.data.length === 0) && <p className="muted">No plan yet. Start planning to see the approach here.</p>}
                    {(planning.data || []).map((session) => (
                      <div className="plan-block" key={session.id}>
                        <div className="plan-head"><strong>Plan #{session.id}</strong><Badge tone={toneFor(session.status)}>{readable(session.status)}</Badge></div>
                        <small>{formatDate(session.created_at)}</small>
                        <DetailList title="Approach" items={summarize(session.architecture, [])} />
                        <DetailList title="Team needed" items={summarize(session.workforce_estimate, [])} />
                        <DetailList title="Next steps" items={summarize(session.execution_plan, [])} />
                      </div>
                    ))}
                  </Card>
                </div>

                <Card className="detail-panel">
                  <div className="panel-head"><h3>Team updates</h3><Badge>{updates.data?.length || 0}</Badge></div>
                  {(!updates.data || updates.data.length === 0) && <p className="muted">Messages between agents will appear here as work moves forward.</p>}
                  {(updates.data || []).slice(-12).reverse().map((message) => (
                    <div className="update-row" key={message.id}>
                      <div className="update-head"><strong>{readable(message.message_type)}</strong><small>{timeAgo(message.timestamp)}</small></div>
                      <p>{readable(message.payload?.content, 'Status update')}</p>
                    </div>
                  ))}
                </Card>
              </>
            )}
          </div>
        </div>
      )}

      <Modal
        open={confirm === 'cancel'}
        onClose={() => setConfirm(null)}
        title="Cancel this project?"
        description={detail.data ? `${detail.data.title} · Project #${detail.data.id}` : ''}
      >
        <p className="confirm-copy">Lucy will stop advancing this project and mark it as needing attention. You can retry the workflow later.</p>
        <div className="form-actions">
          <Button variant="ghost" onClick={() => setConfirm(null)}>Keep project</Button>
          <Button className="btn-danger" icon="trash" onClick={() => runLifecycle('cancel')} disabled={lifecycleBusy === 'cancel'}>
            {lifecycleBusy === 'cancel' ? 'Canceling…' : 'Cancel project'}
          </Button>
        </div>
      </Modal>
    </div>
  )
}

function DetailList({ title, items }) {
  if (!items.length) return null
  return (
    <div className="detail-list">
      <strong>{title}</strong>
      <div className="detail-list-items">
        {items.map((item, index) => (
          <span key={`${item.label}-${index}`}>{item.value ? `${item.label}: ${item.value}` : item.label}</span>
        ))}
      </div>
    </div>
  )
}

