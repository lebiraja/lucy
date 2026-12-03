import { useState } from 'react'
import { api } from '../lib/api.js'
import { roleLabel } from '../lib/format.js'
import { Button, Modal } from './UI.jsx'

const ROLE_OPTIONS = ['ceo', 'cto', 'manager', 'employee', 'ux_designer', 'architect', 'quality_critic', 'test_engineer', 'validator']

export default function AgentRetrainModal({ agent, agents, onClose, onSaved }) {
  const [form, setForm] = useState({
    role: agent.role,
    parent_id: agent.parent_id ?? '',
    description: agent.description || '',
    temperature: agent.temperature ?? 0.7,
    max_tokens: agent.max_tokens ?? 2048,
    system_context: '',
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const setField = (field, value) => setForm((current) => ({ ...current, [field]: value }))
  const parents = agents.filter((item) => item.id !== agent.id)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api(`/agents/${agent.id}/retrain`, {
        method: 'POST',
        body: JSON.stringify({
          role: form.role,
          parent_id: form.parent_id === '' ? null : Number(form.parent_id),
          description: form.description.trim() || null,
          temperature: Number(form.temperature),
          max_tokens: Number(form.max_tokens),
          system_context: form.system_context.trim() || null,
        }),
      })
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open wide onClose={onClose} title={`Retrain ${agent.name}`} description="Give this teammate a new role, manager, and working instructions. Lucy will update its role label.">
      <form className="form-stack" onSubmit={submit}>
        <div className="form-two">
          <label className="field">
            <span>New role</span>
            <select value={form.role} onChange={(event) => setField('role', event.target.value)}>
              {ROLE_OPTIONS.map((role) => <option key={role} value={role}>{roleLabel(role)}</option>)}
            </select>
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
          <span>New description</span>
          <textarea rows={3} value={form.description} onChange={(event) => setField('description', event.target.value)} placeholder="What this teammate should focus on now" />
        </label>
        <div className="form-two">
          <label className="field"><span>Temperature</span><input type="number" step="0.1" min="0" max="2" value={form.temperature} onChange={(event) => setField('temperature', event.target.value)} /></label>
          <label className="field"><span>Max output tokens</span><input type="number" min="1" max="128000" value={form.max_tokens} onChange={(event) => setField('max_tokens', event.target.value)} /></label>
        </div>
        <label className="field">
          <span>New working context <em>optional</em></span>
          <textarea rows={4} value={form.system_context} onChange={(event) => setField('system_context', event.target.value)} placeholder="Example: You now own frontend quality. Review accessibility and responsive behavior before handing work back." />
        </label>
        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon="spark" disabled={busy}>{busy ? 'Retraining…' : 'Retrain teammate'}</Button>
        </div>
      </form>
    </Modal>
  )
}
