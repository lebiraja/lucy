import { useMemo, useState } from 'react'
import { usePolling } from '../lib/api.js'
import {
  PROJECT_STAGES, agentStatus, projectLabel, projectProgress, roleLabel, taskLabel,
  timeAgo, titleCase, toneFor, truncate,
} from '../lib/format.js'
import { Badge, Card, EmptyState, Icon, LoadingBlock, Progress, SectionHeader } from './UI.jsx'

const TABS = [
  { id: 'project', label: 'Project flow', icon: 'projects' },
  { id: 'cicd', label: 'CI/CD pipeline', icon: 'bolt' },
  { id: 'delegation', label: 'Agent delegation', icon: 'hierarchy' },
]

const CICD_STAGES = [
  { key: 'pending', label: 'Intake', hint: 'Queued work', icon: 'clock' },
  { key: 'running', label: 'Build', hint: 'Agents working', icon: 'activity' },
  { key: 'quality', label: 'Quality gate', hint: 'Review and approval', icon: 'spark' },
  { key: 'tests', label: 'Browser tests', hint: 'Playwright checks', icon: 'shield' },
  { key: 'completed', label: 'Delivered', hint: 'Finished work', icon: 'check' },
]

export default function Flow() {
  const [tab, setTab] = useState('project')
  const [selectedProjectId, setSelectedProjectId] = useState(null)
  const projects = usePolling('/projects', 12000)
  const agents = usePolling('/agents', 20000)
  const hierarchy = usePolling('/agents/hierarchy', 20000)
  const tasks = usePolling('/tasks?limit=40', 10000)
  const quality = usePolling('/quality/dashboard?limit=30', 20000)
  const security = usePolling('/quality/security', 20000)

  const activeProjectId = selectedProjectId ?? projects.data?.[0]?.id ?? null
  const project = (projects.data || []).find((item) => item.id === activeProjectId)
  const planning = usePolling(tab === 'project' && activeProjectId ? `/projects/${activeProjectId}/planning` : null, 15000)
  const projectTasks = usePolling(tab === 'project' && activeProjectId ? `/projects/${activeProjectId}/tasks` : null, 12000)
  const projectDetail = usePolling(tab === 'project' && activeProjectId ? `/projects/${activeProjectId}/workflow-status` : null, 15000)

  const allTasks = useMemo(() => tasks.data || [], [tasks.data])
  const counts = useMemo(() => ({
    pending: allTasks.filter((task) => task.status === 'pending').length,
    running: allTasks.filter((task) => task.status === 'running').length,
    completed: allTasks.filter((task) => task.status === 'completed').length,
    failed: allTasks.filter((task) => task.status === 'failed').length,
  }), [allTasks])

  const workByAgent = useMemo(() => {
    const map = {}
    for (const task of allTasks) {
      for (const step of task.steps || []) {
        if (!step.agent_id) continue
        const entry = map[step.agent_id] || { current: null, recent: [] }
        const item = { task, step }
        entry.recent.push(item)
        if (step.status === 'running') entry.current = item
        map[step.agent_id] = entry
      }
    }
    return map
  }, [allTasks])

  const stage = PROJECT_STAGES[Math.min(PROJECT_STAGES.length - 1, Math.max(0, Math.round((project ? projectProgress(project.status) : 0) / 20) - 1))]
  const stageIndex = PROJECT_STAGES.indexOf(stage)

  return (
    <div className="flow-page">
      <SectionHeader
        eyebrow="How work moves"
        title="Flow"
        description="Follow work from request to delivery, through CI/CD checks, and across the agent organization."
      />

      <div className="flow-tabs">
        {TABS.map((item) => (
          <button key={item.id} className={`flow-tab ${tab === item.id ? 'active' : ''}`} onClick={() => setTab(item.id)}>
            <Icon name={item.icon} size={16} /> {item.label}
          </button>
        ))}
      </div>

      {tab === 'project' && (
        <div className="flow-panel">
          {projects.loading && !projects.data && <LoadingBlock label="Loading project flow…" />}
          {projects.error && <div className="error-banner">{projects.error}</div>}
          {projects.data && projects.data.length === 0 && (
            <Card><EmptyState icon="projects" title="No projects to visualize" description="Start a project and its workflow will appear here." /></Card>
          )}
          {projects.data && projects.data.length > 0 && (
            <>
              <Card className="flow-hero">
                <div>
                  <div className="eyebrow">Project flow</div>
                  <h2>{project?.title || 'Select a project'}</h2>
                  <p>{project ? truncate(project.client_requirements, 220) : ''}</p>
                </div>
                <div className="flow-hero-controls">
                  <select value={activeProjectId || ''} onChange={(event) => setSelectedProjectId(Number(event.target.value))}>
                    {projects.data.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
                  </select>
                  {project && <Badge tone={toneFor(project.status)} dot>{projectLabel(project.status)}</Badge>}
                </div>
              </Card>

              <Card className="flow-diagram">
                <div className="stage-flow">
                  {PROJECT_STAGES.map((item, index) => (
                    <div className={`stage-flow-node ${index <= stageIndex ? 'reached' : ''} ${index === stageIndex ? 'current' : ''}`} key={item}>
                      <span className="stage-flow-dot">{index < stageIndex ? <Icon name="check" size={14} /> : index + 1}</span>
                      <strong>{item}</strong>
                      <small>{item === 'Request' ? 'Intake' : item === 'Plan' ? `${planning.data?.length || 0} plan(s)` : item === 'Assign' ? `${projectDetail.data?.role_assignments?.length || 0} assignment(s)` : item === 'Build' ? `${projectTasks.data?.filter((task) => task.status === 'running').length || 0} running` : `${projectTasks.data?.filter((task) => task.status === 'completed').length || 0} done`}</small>
                      {index < PROJECT_STAGES.length - 1 && <span className="stage-flow-line"><Icon name="chevron" size={16} /></span>}
                    </div>
                  ))}
                </div>
                <Progress value={projectProgress(project?.status)} />
              </Card>

              <div className="flow-columns">
                <Card className="detail-panel">
                  <div className="panel-head"><h3>Plan</h3><Badge>{planning.data?.length || 0}</Badge></div>
                  {(!planning.data || planning.data.length === 0) && <p className="muted">No planning sessions yet.</p>}
                  {(planning.data || []).map((session) => (
                    <div className="flow-list-row" key={session.id}>
                      <span className="flow-node-icon"><Icon name="spark" size={15} /></span>
                      <div><strong>Plan #{session.id}</strong><small>{titleCase(session.status)} · {timeAgo(session.created_at)}</small></div>
                    </div>
                  ))}
                </Card>

                <Card className="detail-panel">
                  <div className="panel-head"><h3>Assigned team</h3><Badge>{projectDetail.data?.role_assignments?.length || 0}</Badge></div>
                  {(!projectDetail.data?.role_assignments || projectDetail.data.role_assignments.length === 0) && <p className="muted">No assignments yet.</p>}
                  {(projectDetail.data?.role_assignments || []).map((assignment) => (
                    <div className="flow-list-row" key={assignment.assignment_id}>
                      <span className="flow-node-icon"><Icon name="team" size={15} /></span>
                      <div><strong>{assignment.agent_name}</strong><small>{roleLabel(assignment.assigned_role)} · {assignment.status}</small></div>
                    </div>
                  ))}
                </Card>

                <Card className="detail-panel">
                  <div className="panel-head"><h3>Work items</h3><Badge>{projectTasks.data?.length || 0}</Badge></div>
                  {(!projectTasks.data || projectTasks.data.length === 0) && <p className="muted">No work items yet.</p>}
                  {(projectTasks.data || []).map((task) => (
                    <div className="flow-list-row" key={task.id}>
                      <span className={`status-dot ${task.status === 'completed' ? 'online' : task.status === 'failed' ? 'offline' : 'busy'}`} />
                      <div><strong>{truncate(task.prompt, 90)}</strong><small>{task.steps?.length || 0} steps · {timeAgo(task.created_at)}</small></div>
                      <Badge tone={toneFor(task.status)}>{taskLabel(task.status)}</Badge>
                    </div>
                  ))}
                </Card>
              </div>
            </>
          )}
        </div>
      )}

      {tab === 'cicd' && (
        <div className="flow-panel">
          <Card className="pipeline-card">
            <div className="panel-head"><div><div className="eyebrow">Delivery pipeline</div><h3>From queue to delivered work</h3></div><Badge>{allTasks.length} recent tasks</Badge></div>
            <div className="pipeline">
              {CICD_STAGES.map((item, index) => {
                const value = item.key === 'quality'
                  ? `${quality.data?.approval_rate ?? 0}%`
                  : item.key === 'tests'
                    ? `${security.data?.checks?.find((check) => check.key === 'browser_tests')?.status || '—'}`
                    : counts[item.key] ?? 0
                const tone = item.key === 'failed' ? 'danger' : item.key === 'tests' && security.data?.checks?.find((check) => check.key === 'browser_tests')?.status === 'warn' ? 'warning' : 'success'
                return (
                  <div className="pipeline-stage" key={item.key}>
                    <span className="pipeline-icon"><Icon name={item.icon} size={18} /></span>
                    <strong>{item.label}</strong>
                    <b>{value}</b>
                    <small>{item.hint}</small>
                    {index < CICD_STAGES.length - 1 && <span className={`pipeline-line ${tone === 'danger' ? 'danger' : ''}`}><Icon name="arrow" size={16} /></span>}
                  </div>
                )
              })}
            </div>
          </Card>

          <div className="flow-columns">
            <Card className="detail-panel">
              <div className="panel-head"><h3>Active builds</h3><Badge>{counts.running}</Badge></div>
              {allTasks.filter((task) => task.status === 'running').map((task) => (
                <div className="flow-list-row" key={task.id}>
                  <span className="status-dot busy" />
                  <div><strong>{truncate(task.prompt, 95)}</strong><small>{task.steps?.filter((step) => step.status === 'running').length || 0} active step(s)</small></div>
                </div>
              ))}
              {counts.running === 0 && <p className="muted">Nothing is building right now.</p>}
            </Card>

            <Card className="detail-panel">
              <div className="panel-head"><h3>Quality gate</h3><Badge>{quality.data?.average_quality_score ?? 0}/10</Badge></div>
              <div className="flow-quality-grid">
                <div><strong>{quality.data?.approval_rate ?? 0}%</strong><span>approved</span></div>
                <div><strong>{quality.data?.rework_rate ?? 0}%</strong><span>rework</span></div>
                <div><strong>{quality.data?.total_tasks_evaluated ?? 0}</strong><span>evaluated</span></div>
              </div>
            </Card>

            <Card className="detail-panel">
              <div className="panel-head"><h3>Recent runs</h3><Badge>{allTasks.length}</Badge></div>
              {allTasks.slice(0, 8).map((task) => (
                <div className="flow-list-row" key={task.id}>
                  <span className={`status-dot ${task.status === 'completed' ? 'online' : task.status === 'failed' ? 'offline' : 'busy'}`} />
                  <div><strong>{truncate(task.prompt, 95)}</strong><small>{taskLabel(task.status)} · {timeAgo(task.created_at)}</small></div>
                </div>
              ))}
            </Card>
          </div>
        </div>
      )}

      {tab === 'delegation' && (
        <div className="flow-panel">
          {hierarchy.loading && !hierarchy.data && <LoadingBlock label="Mapping the organization…" />}
          {hierarchy.error && <div className="error-banner">{hierarchy.error}</div>}
          {hierarchy.data && hierarchy.data.length === 0 && (
            <Card><EmptyState icon="hierarchy" title="No delegation map yet" description="Add teammates and parent relationships to visualize delegation." /></Card>
          )}
          {hierarchy.data && hierarchy.data.length > 0 && (
            <div className="delegation-grid">
              {hierarchy.data.map((node) => (
                <DelegationCard key={node.id} node={node} workByAgent={workByAgent} tasks={allTasks} />
              ))}
            </div>
          )}
          <Card className="delegation-legend">
            <Icon name="hierarchy" size={18} />
            <div><strong>How to read this</strong><span>Top cards are orchestrators or leads. Lines inside each card show who reports to them and what they are doing.</span></div>
            <Badge>{agents.data?.length || 0} agents</Badge>
          </Card>
        </div>
      )}

      {tab === 'cicd' && security.error && <div className="error-banner">{security.error}</div>}
    </div>
  )
}

function DelegationCard({ node, workByAgent, tasks }) {
  const status = agentStatus(node)
  const directChildren = node.children || []
  const subtree = flatten(node)
  const activeCount = subtree.filter((item) => workByAgent[item.id]?.current).length
  const currentTaskIds = new Set(subtree.map((item) => workByAgent[item.id]?.current?.task.id).filter(Boolean))
  const recentTasks = tasks.filter((task) => currentTaskIds.has(task.id)).slice(0, 3)

  return (
    <Card className="delegation-card">
      <div className="delegation-head">
        <span className="delegation-avatar"><Icon name={node.is_orchestrator ? 'spark' : 'team'} size={18} /></span>
        <div><strong>{node.name}</strong><span>{roleLabel(node.role)}{node.is_orchestrator ? ' · Orchestrator' : ''}</span></div>
        <Badge tone={toneFor(status)} dot>{titleCase(status)}</Badge>
      </div>
      <div className="delegation-facts">
        <div><strong>{directChildren.length}</strong><span>direct reports</span></div>
        <div><strong>{subtree.length}</strong><span>in subtree</span></div>
        <div><strong>{activeCount}</strong><span>active now</span></div>
      </div>
      {directChildren.length > 0 && (
        <div className="delegation-report-list">
          {directChildren.map((child) => (
            <div className="delegation-report" key={child.id}>
              <span className={`status-dot ${agentStatus(child) === 'offline' ? 'offline' : workByAgent[child.id]?.current ? 'busy' : 'online'}`} />
              <div><strong>{child.name}</strong><span>{roleLabel(child.role)} · {workByAgent[child.id]?.current ? truncate(workByAgent[child.id].current.task.prompt, 48) : 'Ready'}</span></div>
              {child.children?.length > 0 && <Badge>{child.children.length} reports</Badge>}
            </div>
          ))}
        </div>
      )}
      {recentTasks.length > 0 && (
        <div className="delegation-active">
          <span>Active work</span>
          {recentTasks.map((task) => (
            <div key={task.id}><strong>{truncate(task.prompt, 70)}</strong><small>{task.steps?.filter((step) => step.status === 'running').length || 0} running step(s)</small></div>
          ))}
        </div>
      )}
    </Card>
  )
}

function flatten(node) {
  const items = [node]
  for (const child of node.children || []) items.push(...flatten(child))
  return items
}
