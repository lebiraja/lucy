export const ROLE_LABELS = {
  ceo: 'CEO agent',
  cto: 'Architecture lead',
  manager: 'Team lead',
  employee: 'Worker',
  ux_designer: 'Designer',
  architect: 'Architect',
  quality_critic: 'Reviewer',
  test_engineer: 'Tester',
  validator: 'Validator',
}

export const ROLE_GROUPS = {
  ceo: 'Leadership',
  cto: 'Leadership',
  manager: 'Leadership',
  employee: 'Workers',
  ux_designer: 'Specialists',
  architect: 'Specialists',
  quality_critic: 'Specialists',
  test_engineer: 'Specialists',
  validator: 'Specialists',
}

export const PROJECT_STAGES = ['Request', 'Plan', 'Assign', 'Build', 'Review']

export function roleLabel(role) {
  return ROLE_LABELS[role] || String(role || 'Teammate').replace(/_/g, ' ')
}

export function titleCase(value) {
  return String(value || '')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function endpointLabel(value) {
  if (!value) return 'No endpoint'
  return String(value).replace(/^https?:\/\//, '').replace(/\/+$/, '')
}

export function agentStatus(agent) {
  if (!agent) return 'offline'
  if (agent.infrastructure_status !== 'online') return 'offline'
  if (!agent.is_active) return 'inactive'
  if (['paused', 'stopped', 'inactive'].includes(agent.operational_status)) return agent.operational_status
  return agent.state || 'idle'
}

export function formatLatency(value) {
  const number = Number(value)
  return Number.isFinite(number) && number > 0 ? `${Math.round(number)}ms` : '—'
}

export function formatPercent(value) {
  const number = Number(value)
  return Number.isFinite(number) && number > 0 ? `${Math.round(number * 100)}%` : '—'
}

export function projectLabel(status) {
  const labels = {
    intake: 'Just added',
    planning: 'Planning',
    planning_review: 'Reviewing plan',
    technical_strategy: 'Preparing tasks',
    in_progress: 'Building',
    monitoring: 'Checking quality',
    completed: 'Done',
    failed: 'Needs attention',
    on_hold: 'On hold',
  }
  return labels[status] || titleCase(status)
}

export function taskLabel(status) {
  const labels = { pending: 'Queued', running: 'Working', completed: 'Done', failed: 'Needs attention' }
  return labels[status] || titleCase(status)
}

export function toneFor(status) {
  if (['completed', 'online', 'ready', 'active', 'approved'].includes(status)) return 'success'
  if (['failed', 'offline', 'critical', 'error'].includes(status)) return 'danger'
  if (['running', 'planning', 'in_progress', 'monitoring', 'busy', 'warning'].includes(status)) return 'warning'
  if (['intake', 'pending', 'paused', 'stopped', 'inactive', 'on_hold'].includes(status)) return 'neutral'
  return 'info'
}

export function projectProgress(status) {
  const stages = {
    intake: 1,
    planning: 2,
    planning_review: 2,
    technical_strategy: 3,
    in_progress: 4,
    monitoring: 5,
    completed: 5,
    failed: 4,
    on_hold: 3,
  }
  return ((stages[status] || 1) / PROJECT_STAGES.length) * 100
}

export function timeAgo(value) {
  if (!value) return 'just now'
  const timestamp = new Date(value).getTime()
  if (Number.isNaN(timestamp)) return 'just now'
  const seconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000))
  if (seconds < 60) return 'just now'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d ago`
  return new Date(timestamp).toLocaleDateString()
}

export function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

export function truncate(value, max = 140) {
  const text = String(value || '')
  return text.length > max ? `${text.slice(0, max).trimEnd()}…` : text
}

export function readable(value, fallback = 'Not provided') {
  if (value === null || value === undefined || value === '') return fallback
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map((item) => readable(item, '')).filter(Boolean).join(', ') || fallback
  if (typeof value === 'object') {
    return Object.entries(value)
      .filter(([, item]) => ['string', 'number', 'boolean'].includes(typeof item))
      .map(([key, item]) => `${titleCase(key)}: ${item}`)
      .join(' · ') || fallback
  }
  return String(value)
}

export function summarize(value, fallback = [{ label: 'No details yet', value: '' }]) {
  if (!value) return fallback
  if (Array.isArray(value)) {
    const items = value.slice(0, 6).map((item, index) => ({
      label: readable(item, `Item ${index + 1}`),
      value: '',
    }))
    return items.length ? items : fallback
  }
  if (typeof value === 'object') {
    const items = Object.entries(value)
      .slice(0, 8)
      .filter(([, item]) => item !== null && item !== undefined && item !== '')
      .map(([key, item]) => ({
        label: titleCase(key),
        value: ['string', 'number', 'boolean'].includes(typeof item) ? String(item) : readable(item, ''),
      }))
    return items.length ? items : fallback
  }
  return [{ label: String(value), value: '' }]
}
