import { Badge, Button, Card, EmptyState, Icon, Progress, SectionHeader, StatCard } from './UI.jsx'
import { useLiveLogs, usePolling } from '../lib/api.js'
import { projectLabel, projectProgress, readable, roleLabel, taskLabel, timeAgo, toneFor, truncate } from '../lib/format.js'

const STEPS = [
  { icon: 'spark', title: 'Describe the outcome', text: 'Tell Lucy what you need in plain language.' },
  { icon: 'projects', title: 'A plan appears', text: 'The team breaks it into clear pieces of work.' },
  { icon: 'team', title: 'Agents get to work', text: 'Specialists handle their part and report back.' },
  { icon: 'shield', title: 'Results are reviewed', text: 'Quality checks catch problems before delivery.' },
]

export default function Overview({ onNewProject, onQuickTask, onNavigate }) {
  const fleet = usePolling('/agents/fleet-status', 15000)
  const projects = usePolling('/projects', 15000)
  const tasks = usePolling('/tasks?limit=50', 10000)
  const quality = usePolling('/quality/dashboard', 30000)
  const { logs, connected } = useLiveLogs(6)

  const activeProjects = (projects.data || []).filter((project) => !['completed', 'failed'].includes(project.status))
  const recentTasks = (tasks.data || []).slice(0, 4)
  const completedRecently = (tasks.data || []).filter((task) => task.status === 'completed').length
  const rated = quality.data?.total_tasks_evaluated || 0

  return (
    <div className="overview">
      <section className="hero">
        <div className="hero-copy">
          <Badge tone="light"><Icon name="spark" size={13} /> Your virtual AI company</Badge>
          <h1>Describe the work.<br />Let your AI team do it.</h1>
          <p>Lucy acts like the CEO of your AI company. She understands the request, builds a plan, assigns the right agents, and reviews the result.</p>
          <div className="hero-actions">
            <Button icon="plus" onClick={onNewProject}>Start a project</Button>
            <Button variant="light" icon="play" onClick={onQuickTask}>Give a quick task</Button>
          </div>
        </div>
        <div className="hero-flow" aria-label="How work flows through the company">
          <div className="flow-node"><span className="flow-icon you">You</span><strong>Request</strong><small>Your idea</small></div>
          <div className="flow-line"><Icon name="arrow" size={16} /></div>
          <div className="flow-node"><span className="flow-icon lucy"><Icon name="spark" size={22} /></span><strong>Lucy</strong><small>CEO agent</small></div>
          <div className="flow-line"><Icon name="arrow" size={16} /></div>
          <div className="flow-node"><span className="flow-icon team"><Icon name="team" size={20} /></span><strong>Team</strong><small>Specialists</small></div>
          <div className="flow-line"><Icon name="arrow" size={16} /></div>
          <div className="flow-node"><span className="flow-icon done"><Icon name="check" size={20} /></span><strong>Result</strong><small>Reviewed work</small></div>
        </div>
      </section>

      <div className="stat-grid">
        <StatCard label="Teammates ready" value={fleet.data?.ready_count ?? '—'} hint={`of ${fleet.data?.total_agents ?? '—'} in your company`} icon="team" tone="violet" />
        <StatCard label="Active projects" value={activeProjects.length} hint="currently moving forward" icon="projects" tone="blue" />
        <StatCard label="Tasks finished" value={completedRecently} hint="in recent activity" icon="check" tone="green" />
        <StatCard label="Quality score" value={rated ? `${quality.data.average_quality_score.toFixed(1)}/10` : 'Not rated'} hint={rated ? `${rated} deliverables reviewed` : 'reviews appear after tasks finish'} icon="shield" tone="amber" />
      </div>

      <section>
        <SectionHeader
          eyebrow="The simple version"
          title="How your AI company works"
          description="Every project follows the same four steps, so you always know what is happening."
        />
        <div className="steps-grid">
          {STEPS.map((step, index) => (
            <Card className="step-card" key={step.title}>
              <span className="step-number">0{index + 1}</span>
              <div className="step-icon"><Icon name={step.icon} size={20} /></div>
              <h3>{step.title}</h3>
              <p>{step.text}</p>
            </Card>
          ))}
        </div>
      </section>

      <div className="two-column">
        <section>
          <SectionHeader
            eyebrow="Work in progress"
            title="Active projects"
            description="The outcomes your company is currently working toward."
            action={<Button variant="ghost" size="sm" onClick={() => onNavigate('projects')}>View all <Icon name="chevron" size={14} /></Button>}
          />
          <Card className="list-card">
            {projects.loading && !projects.data && <div className="loading-block"><span className="spinner" />Loading projects…</div>}
            {projects.data && activeProjects.length === 0 && (
              <EmptyState
                icon="projects"
                title="No projects yet"
                description="Start with a project when you want Lucy to plan and manage a larger piece of work."
                action={<Button size="sm" icon="plus" onClick={onNewProject}>Start your first project</Button>}
              />
            )}
            {activeProjects.slice(0, 4).map((project) => (
              <button className="list-row" key={project.id} onClick={() => onNavigate('projects')}>
                <div className="list-icon"><Icon name="projects" size={18} /></div>
                <div className="list-main">
                  <strong>{project.title}</strong>
                  <span>{truncate(project.client_requirements, 90)}</span>
                  <Progress value={projectProgress(project.status)} />
                </div>
                <div className="list-side">
                  <Badge tone={toneFor(project.status)}>{projectLabel(project.status)}</Badge>
                  <small>{timeAgo(project.created_at)}</small>
                </div>
              </button>
            ))}
          </Card>
        </section>

        <section>
          <SectionHeader
            eyebrow="Your people"
            title="Team at a glance"
            description="A quick look at who is available to help."
            action={<Button variant="ghost" size="sm" onClick={() => onNavigate('team')}>Manage team <Icon name="chevron" size={14} /></Button>}
          />
          <Card className="list-card">
            {(fleet.data?.by_role || []).map((entry) => (
              <div className="role-row" key={entry.role}>
                <div className="role-name">
                  <span className={`status-dot ${entry.ready > 0 ? 'online' : 'offline'}`} />
                  <strong>{roleLabel(entry.role)}</strong>
                </div>
                <div className="role-count">
                  <strong>{entry.ready ?? 0}</strong><span> / {entry.total ?? 0} ready</span>
                </div>
              </div>
            ))}
            {fleet.data && (fleet.data.by_role || []).length === 0 && <EmptyState icon="team" title="No teammates yet" description="Add agents to build your company." action={<Button size="sm" onClick={() => onNavigate('team')}>Add a teammate</Button>} />}
          </Card>
        </section>
      </div>

      <div className="two-column">
        <section>
          <SectionHeader eyebrow="Latest work" title="Recent tasks" description="Small jobs and experiments your team has handled." />
          <Card className="list-card">
            {tasks.loading && !tasks.data && <div className="loading-block"><span className="spinner" />Loading tasks…</div>}
            {recentTasks.length === 0 && <EmptyState icon="bolt" title="No tasks yet" description="Give your team a quick task to see work appear here." action={<Button size="sm" onClick={onQuickTask}>Give a task</Button>} />}
            {recentTasks.map((task) => (
              <button className="list-row" key={task.id} onClick={() => onNavigate('activity')}>
                <div className="list-icon"><Icon name="bolt" size={18} /></div>
                <div className="list-main">
                  <strong>{truncate(task.prompt, 100)}</strong>
                  <span>{task.steps?.length || 0} agent steps · {timeAgo(task.created_at)}</span>
                </div>
                <div className="list-side"><Badge tone={toneFor(task.status)}>{taskLabel(task.status)}</Badge></div>
              </button>
            ))}
          </Card>
        </section>

        <section>
          <SectionHeader
            eyebrow="Happening now"
            title="Live activity"
            description="A simple feed of what the platform is doing behind the scenes."
            action={<span className={`live-pill ${connected ? 'on' : ''}`}><span />{connected ? 'Live' : 'Connecting'}</span>}
          />
          <Card className="list-card feed-card">
            {logs.length === 0 && <EmptyState icon="activity" title="Waiting for activity" description="Events from your agents will show up here as work runs." />}
            {logs.slice().reverse().map((log, index) => (
              <div className="feed-row" key={`${log.timestamp || log.id || index}-${index}`}>
                <span className={`feed-dot ${toneFor(log.level)}`} />
                <div><strong>{readable(log.message, log.type || 'System event')}</strong><small>{timeAgo(log.timestamp)} · {log.source || log.level || 'system'}</small></div>
              </div>
            ))}
          </Card>
        </section>
      </div>
    </div>
  )
}
