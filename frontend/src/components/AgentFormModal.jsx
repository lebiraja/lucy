import { useState } from 'react'
import { api } from '../lib/api.js'
import { roleLabel } from '../lib/format.js'
import { Button, Icon, Modal } from './UI.jsx'

const ROLE_OPTIONS = ['ceo', 'cto', 'manager', 'employee', 'ux_designer', 'architect', 'quality_critic', 'test_engineer', 'validator']

const EMPTY = {
  name: '',
  endpoint: '',
  role: 'employee',
  parent_id: '',
  model_name: '',
  description: '',
  temperature: 0.7,
  max_tokens: 2048,
  top_p: 0.95,
  context_window_tokens: 4096,
  max_iterations: 10,
  timeout_seconds: 300,
  is_active: true,
  is_orchestrator: false,
}

function initialForm(agent) {
  if (!agent) return { ...EMPTY }
  return {
    name: agent.name || '',
    endpoint: agent.endpoint || '',
    role: agent.role || 'employee',
    parent_id: agent.parent_id ?? '',
    model_name: agent.model_name || '',
    description: agent.description || '',
    temperature: agent.temperature ?? 0.7,
    max_tokens: agent.max_tokens ?? 2048,
    top_p: agent.top_p ?? 0.95,
    context_window_tokens: agent.context_window_tokens ?? 4096,
    max_iterations: agent.max_iterations ?? 10,
    timeout_seconds: agent.timeout_seconds ?? 300,
    is_active: agent.is_active ?? true,
    is_orchestrator: agent.is_orchestrator ?? false,
  }
}

export default function AgentFormModal({ agent, agents, onClose, onSaved }) {
  const [form, setForm] = useState(() => initialForm(agent))
  const [probing, setProbing] = useState(false)
  const [probe, setProbe] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const setField = (field, value) => {
    setForm((current) => {
      const next = { ...current, [field]: value }
      if (field === 'role') next.is_orchestrator = value === 'ceo'
      return next
    })
    if (field === 'endpoint') setProbe(null)
  }

  const probeEndpoint = async () => {
    if (!form.endpoint.trim()) {
      setError('Enter the model address first.')
      return
    }
    setProbing(true)
    setError('')
    setProbe(null)
    try {
      const result = await api('/agents/probe', { method: 'POST', body: JSON.stringify({ endpoint: form.endpoint.trim() }) })
      if (!result.success) {
        setProbe({ error: result.error || 'The endpoint did not respond.' })
        return
      }
      setProbe(result)
      setForm((current) => ({
        ...current,
        model_name: result.model_name || current.model_name,
        context_window_tokens: result.context_window || current.context_window_tokens,
        max_tokens: result.context_window ? Math.max(256, Math.min(2048, Math.floor(result.context_window * 0.4))) : current.max_tokens,
      }))
    } catch (err) {
      setProbe({ error: err.message })
    } finally {
      setProbing(false)
    }
  }

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const payload = {
        ...form,
        name: form.name.trim(),
        endpoint: form.endpoint.trim(),
        model_name: form.model_name.trim() || null,
        description: form.description.trim() || null,
        parent_id: form.parent_id === '' ? null : Number(form.parent_id),
        temperature: Number(form.temperature),
        max_tokens: Number(form.max_tokens),
        top_p: Number(form.top_p),
        context_window_tokens: Number(form.context_window_tokens),
        max_iterations: Number(form.max_iterations),
        timeout_seconds: Number(form.timeout_seconds),
        is_orchestrator: form.role === 'ceo' && form.is_orchestrator,
      }
      const saved = await api(agent ? `/agents/${agent.id}` : '/agents', {
        method: agent ? 'PUT' : 'POST',
        body: JSON.stringify(payload),
      })
      onSaved(saved)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const parents = agents.filter((item) => item.id !== agent?.id)

  return (
    <Modal
      open
      onClose={onClose}
      wide
      title={agent ? `Edit ${agent.name}` : 'Add a teammate'}
      description={agent ? 'Update how this agent connects and works.' : 'Connect a vLLM endpoint. The model and context window are detected automatically.'}
    >
      <form className="form-stack" onSubmit={submit}>
        <div className="form-two">
          <label className="field">
            <span>Name</span>
            <input value={form.name} onChange={(event) => setField('name', event.target.value)} placeholder="Research assistant" required />
          </label>
          <label className="field">
            <span>Role</span>
            <select value={form.role} onChange={(event) => setField('role', event.target.value)}>
              {ROLE_OPTIONS.map((role) => <option key={role} value={role}>{roleLabel(role)}</option>)}
            </select>
          </label>
        </div>

        <label className="field">
          <span>Model address / IP</span>
          <div className="endpoint-input-row">
            <input value={form.endpoint} onChange={(event) => setField('endpoint', event.target.value)} placeholder="http://192.168.73.41:9002" required />
            <Button type="button" variant="ghost" icon="heart" onClick={probeEndpoint} disabled={probing}>{probing ? 'Testing…' : 'Test connection'}</Button>
          </div>
        </label>

        {probe && !probe.error && (
          <div className="probe-result success">
            <Icon name="check" size={16} />
            <div>
              <strong>Connected</strong>
              <span>{probe.model_name || 'Model detected'}{probe.context_window ? ` · ${probe.context_window.toLocaleString()} token context` : ''}</span>
              {probe.models?.length > 1 && <small>Also available: {probe.models.slice(1).join(', ')}</small>}
            </div>
          </div>
        )}
        {probe?.error && <div className="probe-result error"><Icon name="alert" size={16} /><div><strong>Could not connect</strong><span>{probe.error}</span></div></div>}

        <div className="form-two">
          <label className="field">
            <span>Model name <em>detected automatically</em></span>
            <input value={form.model_name} onChange={(event) => setField('model_name', event.target.value)} placeholder="Detected after testing" />
          </label>
          <label className="field">
            <span>Reports to <em>optional</em></span>
            <select value={form.parent_id} onChange={(event) => setField('parent_id', event.target.value)}>
              <option value="">No parent</option>
              {parents.map((item) => <option key={item.id} value={item.id}>{item.name} · {roleLabel(item.role)}</option>)}
            </select>
          </label>
        </div>

        <label className="field">
          <span>What is this teammate good at? <em>optional</em></span>
          <textarea rows={3} value={form.description} onChange={(event) => setField('description', event.target.value)} placeholder="Writes clear product copy and marketing briefs" />
        </label>

        <details className="advanced-block">
          <summary>Advanced settings</summary>
          <div className="advanced-grid">
            <label className="field"><span>Temperature</span><input type="number" step="0.1" min="0" max="2" value={form.temperature} onChange={(event) => setField('temperature', event.target.value)} /></label>
            <label className="field"><span>Top P</span><input type="number" step="0.05" min="0" max="1" value={form.top_p} onChange={(event) => setField('top_p', event.target.value)} /></label>
            <label className="field"><span>Context window</span><input type="number" min="512" value={form.context_window_tokens} onChange={(event) => setField('context_window_tokens', event.target.value)} /></label>
            <label className="field"><span>Max output tokens</span><input type="number" min="1" value={form.max_tokens} onChange={(event) => setField('max_tokens', event.target.value)} /></label>
            <label className="field"><span>Max iterations</span><input type="number" min="1" value={form.max_iterations} onChange={(event) => setField('max_iterations', event.target.value)} /></label>
            <label className="field"><span>Timeout seconds</span><input type="number" min="10" value={form.timeout_seconds} onChange={(event) => setField('timeout_seconds', event.target.value)} /></label>
          </div>
          <div className="check-row">
            <label className="check-line"><input type="checkbox" checked={form.is_active} onChange={(event) => setField('is_active', event.target.checked)} /> Active and available for work</label>
            <label className="check-line"><input type="checkbox" checked={form.is_orchestrator} onChange={(event) => setField('is_orchestrator', event.target.checked)} disabled={form.role !== 'ceo'} /> Acts as the orchestrator</label>
          </div>
        </details>

        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon={agent ? 'check' : 'plus'} disabled={busy}>{busy ? 'Saving…' : agent ? 'Save changes' : 'Add teammate'}</Button>
        </div>
      </form>
    </Modal>
  )
}
