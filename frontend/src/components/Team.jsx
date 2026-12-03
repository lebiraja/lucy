import { useMemo, useState } from 'react'
import { api, usePolling } from '../lib/api.js'
import { ROLE_GROUPS, agentStatus, formatLatency, roleLabel, taskLabel, timeAgo, titleCase, toneFor, truncate } from '../lib/format.js'
import AgentBulkModal from './AgentBulkModal.jsx'
import AgentDetailModal from './AgentDetailModal.jsx'
import AgentFormModal from './AgentFormModal.jsx'
import AgentHierarchyModal from './AgentHierarchyModal.jsx'
import AgentRetrainModal from './AgentRetrainModal.jsx'
import { Avatar, Badge, Button, Card, EmptyState, Icon, LoadingBlock, Modal, SectionHeader } from './UI.jsx'

const FILTERS = ['All', 'Leadership', 'Workers', 'Specialists']

const ACTION_LABELS = {
  pause: 'paused',
  resume: 'resumed',
  stop: 'stopped',
  delete: 'removed',
}

export default function Team({ notify }) {
  const agents = usePolling('/agents', 15000)
  const summary = usePolling('/agents/fleet-summary', 20000)
  const tasks = usePolling('/tasks?limit=40', 10000)
  const [filter, setFilter] = useState('All')
  const [search, setSearch] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [formAgent, setFormAgent] = useState(null)
  const [detailId, setDetailId] = useState(null)
  const [bulkOpen, setBulkOpen] = useState(false)
  const [hierarchyOpen, setHierarchyOpen] = useState(false)
  const [retrainAgent, setRetrainAgent] = useState(null)
  const [healthMap, setHealthMap] = useState({})
  const [healthBusy, setHealthBusy] = useState(false)
  const [busyId, setBusyId] = useState(null)
  const [confirm, setConfirm] = useState(null)

  const allAgents = useMemo(() => agents.data || [], [agents.data])
  const selectedAgent = allAgents.find((agent) => agent.id === detailId) || null

  const workByAgent = useMemo(() => {
    const map = {}
    for (const task of tasks.data || []) {
      for (const step of task.steps || []) {
        if (!step.agent_id) continue
        const entry = map[step.agent_id] || { current: null, recent: [] }
        const item = { task, step }
        entry.recent.push(item)
        if (step.status === 'running') {
          const currentTime = new Date(step.created_at || task.created_at || 0).getTime()
          const previousTime = new Date(entry.current?.step.created_at || entry.current?.task.created_at || 0).getTime()
          if (!entry.current || currentTime >= previousTime) entry.current = item
        }
        map[step.agent_id] = entry
      }
    }
    for (const entry of Object.values(map)) {
      entry.recent.sort((a, b) => {
        const aTime = new Date(a.step.created_at || a.task.created_at || 0).getTime()
        const bTime = new Date(b.step.created_at || b.task.created_at || 0).getTime()
        return bTime - aTime
      })
      entry.recent = entry.recent.slice(0, 6)
    }
    return map
  }, [tasks.data])

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()
    return allAgents.filter((agent) => {
      const matchesFilter = filter === 'All' || ROLE_GROUPS[agent.role] === filter
      const matchesSearch = !term || `${agent.name} ${agent.model_name || ''} ${roleLabel(agent.role)} ${agent.endpoint}`.toLowerCase().includes(term)
      return matchesFilter && matchesSearch
    })
  }, [allAgents, filter, search])

  const refreshAll = () => {
    agents.refresh()
    summary.refresh()
    tasks.refresh()
  }

  const openAdd = () => {
    setFormAgent(null)
    setFormOpen(true)
  }

  const openEdit = (agent) => {
    setDetailId(null)
    setFormAgent(agent)
    setFormOpen(true)
  }

  const copyEndpoint = async (agent) => {
    try {
      await navigator.clipboard.writeText(agent.endpoint)
      notify('Endpoint copied.')
    } catch {
      notify('Could not copy the endpoint.', 'error')
    }
  }

  const performAction = async (agent, action) => {
    setBusyId(agent.id)
    try {
      if (action === 'delete') {
        await api(`/agents/${agent.id}`, { method: 'DELETE' })
        if (detailId === agent.id) setDetailId(null)
      } else {
        await api(`/agents/${agent.id}/${action}`, { method: 'POST' })
      }
      notify(`${agent.name} ${ACTION_LABELS[action] || action}.`)
      refreshAll()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setBusyId(null)
      setConfirm(null)
    }
  }

  const requestAction = (agent, action) => {
    if (action === 'stop' || action === 'delete') {
      setConfirm({ agent, action })
      return
    }
    performAction(agent, action)
  }

  const checkHealth = async () => {
    setHealthBusy(true)
    try {
      const results = await api('/agents/health')
      setHealthMap(Object.fromEntries(results.map((item) => [item.id, item])))
      const online = results.filter((item) => item.is_online).length
      notify(`${online} of ${results.length} teammates are online.`, online === results.length ? 'success' : 'warning')
      refreshAll()
    } catch (error) {
      notify(error.message, 'error')
    } finally {
      setHealthBusy(false)
    }
  }

  const formSaved = (agent) => {
    const savedName = agent?.name || formAgent?.name || 'Teammate'
    notify(formAgent ? `${savedName} updated.` : `${savedName} joined your company.`)
    setFormOpen(false)
    setFormAgent(null)
    refreshAll()
  }

  const openRetrain = (agent) => {
    setDetailId(null)
    setRetrainAgent(agent)
  }

  const retrainSaved = () => {
    notify(`${retrainAgent.name} retrained.`)
    setRetrainAgent(null)
    refreshAll()
  }

  const bulkSaved = (result) => {
    if (result.failed > 0) notify(`${result.registered} added, ${result.failed} failed.`, 'warning')
    else notify(`${result.registered} teammates added.`)
    refreshAll()
  }

  return (
    <div className="team-page">
      <SectionHeader
        eyebrow="Your people"
        title="The team"
        description="These are the AI agents that make up your company. Each one has a role and a model behind it."
        action={(
          <div className="team-actions">
            <Button variant="ghost" icon="heart" onClick={checkHealth} disabled={healthBusy}>{healthBusy ? 'Checking…' : 'Check health'}</Button>
            <Button variant="ghost" icon="hierarchy" onClick={() => setHierarchyOpen(true)}>Organization</Button>
            <Button variant="ghost" icon="plus" onClick={() => setBulkOpen(true)}>Add several</Button>
            <Button icon="plus" onClick={openAdd}>Add teammate</Button>
          </div>
        )}
      />

      <div className="team-summary">
        <div><strong>{summary.data?.total_agents ?? allAgents.length ?? '—'}</strong><span>teammates</span></div>
        <div><strong className="text-success">{summary.data?.ready_count ?? '—'}</strong><span>ready to work</span></div>
        <div><strong className="text-warning">{summary.data?.busy_count ?? '—'}</strong><span>working now</span></div>
        <div><strong className="text-muted">{summary.data?.offline_count ?? '—'}</strong><span>offline</span></div>
      </div>

      <Card className="toolbar">
        <div className="filter-row">
          {FILTERS.map((item) => (
            <button key={item} className={`filter-chip ${filter === item ? 'active' : ''}`} onClick={() => setFilter(item)}>{item}</button>
          ))}
        </div>
        <input className="search-input" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, model, IP…" aria-label="Search teammates" />
      </Card>

      {agents.loading && !agents.data && <LoadingBlock label="Loading your team…" />}
      {agents.error && <div className="error-banner">{agents.error}</div>}

      {agents.data && visible.length === 0 && (
        <Card>
          <EmptyState icon="team" title="No teammates found" description="Try another search or add a new teammate to your company." action={<Button icon="plus" onClick={openAdd}>Add teammate</Button>} />
        </Card>
      )}

      <div className="agent-grid">
        {visible.map((agent) => {
          const status = agentStatus(agent)
          const statusLabel = status === 'idle' ? 'Ready' : titleCase(status)
          const paused = ['paused', 'stopped', 'inactive'].includes(agent.operational_status) || !agent.is_active
          const health = healthMap[agent.id]
          const work = workByAgent[agent.id]
          const latest = work?.recent?.[0]
          return (
            <Card className="agent-card" key={agent.id}>
              <div className="agent-top">
                <Avatar name={agent.name} role={agent.role} />
                <div className="agent-identity">
                  <strong>{agent.name}</strong>
                  <span>{roleLabel(agent.role)}</span>
                </div>
                <Badge tone={toneFor(status)} dot>{statusLabel}</Badge>
              </div>
              <p className="agent-description">{agent.description || 'No description yet. This teammate is ready to take on work.'}</p>

              <div className="agent-endpoint-line">
                <Icon name="server" size={14} />
                <code title={agent.endpoint}>{agent.endpoint}</code>
                <button type="button" className="icon-button endpoint-copy" onClick={() => copyEndpoint(agent)} aria-label={`Copy endpoint for ${agent.name}`} title="Copy endpoint">
                  <Icon name="copy" size={14} />
                </button>
              </div>

              <div className="agent-facts">
                <span><Icon name="bolt" size={14} /> {agent.model_name || 'Model auto-detected'}</span>
                <span><Icon name="activity" size={14} /> {formatLatency(agent.avg_response_time_ms)}</span>
                <span><Icon name="clock" size={14} /> Seen {timeAgo(agent.last_heartbeat)}</span>
              </div>
              <div className="agent-meta">
                <span>{Number(agent.context_window_tokens || 0).toLocaleString()} ctx</span>
                <span>{agent.crash_count || 0} crashes</span>
                <span>{agent.is_warm ? 'Warm' : 'Cold'}</span>
              </div>
              <div className={`agent-current-work ${work?.current ? 'active' : ''}`}>
                <Icon name={work?.current ? 'bolt' : 'clock'} size={14} />
                <span>
                  {work?.current
                    ? `Working on ${truncate(work.current.task.prompt, 72)}`
                    : latest
                      ? `Last: ${truncate(latest.task.prompt, 64)} · ${taskLabel(latest.step.status)}`
                      : 'No tasks assigned yet'}
                </span>
              </div>
              {health && (
                <div className={`agent-health ${health.is_online ? 'ok' : 'fail'}`}>
                  <Icon name={health.is_online ? 'check' : 'alert'} size={14} />
                  {health.is_online ? `Healthy · ${formatLatency(health.latency_ms)}` : health.error || 'Not responding'}
                </div>
              )}

              <div className="agent-actions">
                <Button variant="ghost" size="sm" icon={paused ? 'play' : 'stop'} onClick={() => requestAction(agent, paused ? 'resume' : 'pause')} disabled={busyId === agent.id}>
                  {paused ? 'Resume' : 'Pause'}
                </Button>
                <Button variant="ghost" size="sm" icon="server" onClick={() => setDetailId(agent.id)}>Manage</Button>
              </div>
            </Card>
          )
        })}
      </div>

      {formOpen && (
        <AgentFormModal
          agent={formAgent}
          agents={allAgents}
          onClose={() => { setFormOpen(false); setFormAgent(null) }}
          onSaved={formSaved}
        />
      )}

      {selectedAgent && (
        <AgentDetailModal
          agent={selectedAgent}
          agents={allAgents}
          work={workByAgent[selectedAgent.id]}
          busy={busyId === selectedAgent.id}
          onClose={() => setDetailId(null)}
          onEdit={openEdit}
          onRetrain={openRetrain}
          onAction={requestAction}
          notify={notify}
        />
      )}

      {retrainAgent && (
        <AgentRetrainModal
          agent={retrainAgent}
          agents={allAgents}
          onClose={() => setRetrainAgent(null)}
          onSaved={retrainSaved}
        />
      )}

      {bulkOpen && <AgentBulkModal onClose={() => setBulkOpen(false)} onSaved={bulkSaved} />}
      {hierarchyOpen && <AgentHierarchyModal onClose={() => setHierarchyOpen(false)} />}

      <Modal
        open={Boolean(confirm)}
        onClose={() => setConfirm(null)}
        title={confirm?.action === 'delete' ? 'Remove this teammate?' : 'Stop this teammate?'}
        description={confirm ? `${confirm.agent.name} · ${confirm.agent.endpoint}` : ''}
      >
        <p className="confirm-copy">
          {confirm?.action === 'delete'
            ? 'This removes the agent from your company. Its past work stays in activity.'
            : 'Stopping halts all new work for this teammate. You can resume it later.'}
        </p>
        <div className="form-actions">
          <Button variant="ghost" onClick={() => setConfirm(null)}>Cancel</Button>
          <Button
            className={confirm?.action === 'delete' ? 'btn-danger' : ''}
            icon={confirm?.action === 'delete' ? 'trash' : 'stop'}
            onClick={() => performAction(confirm.agent, confirm.action)}
            disabled={busyId === confirm?.agent.id}
          >
            {busyId === confirm?.agent.id ? 'Working…' : confirm?.action === 'delete' ? 'Remove teammate' : 'Stop teammate'}
          </Button>
        </div>
      </Modal>
    </div>
  )
}
