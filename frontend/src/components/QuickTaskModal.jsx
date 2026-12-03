import { useEffect, useState } from 'react'
import { api } from '../lib/api.js'
import { roleLabel } from '../lib/format.js'
import { Avatar, Button, Modal } from './UI.jsx'

const STRATEGIES = [
  { value: 'sequential', label: 'Step by step', hint: 'One teammate hands the work to the next.' },
  { value: 'parallel', label: 'Everyone at once', hint: 'Several teammates work independently.' },
  { value: 'dynamic', label: 'Let Lucy decide', hint: 'The CEO agent picks the best approach.' },
  { value: 'council', label: 'Team discussion', hint: 'Teammates debate and combine their answers.' },
  { value: 'hierarchical', label: 'Full company workflow', hint: 'CEO plans, leads assign, workers build, reviewers check.' },
]

const EXAMPLE = 'Write a short launch announcement for our new AI orchestration platform. Include the problem it solves, three benefits, and a call to action.'

export default function QuickTaskModal({ open, onClose, agents = [], onCreated }) {
  const [prompt, setPrompt] = useState('')
  const [mode, setMode] = useState('auto')
  const [strategy, setStrategy] = useState('sequential')
  const [selected, setSelected] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const readyAgents = agents.filter((agent) => agent.infrastructure_status === 'online' || agent.operational_status === 'active')

  useEffect(() => {
    if (!open) return
    setPrompt('')
    setMode('auto')
    setStrategy('sequential')
    setSelected([])
    setError('')
  }, [open])

  const toggleAgent = (id) => {
    setSelected((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id])
  }

  const submit = async (event) => {
    event.preventDefault()
    if (mode === 'specific' && selected.length === 0) {
      setError('Choose at least one teammate, or let Lucy choose.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const payload = {
        prompt: prompt.trim(),
        strategy,
        agent_ids: mode === 'specific' ? selected : null,
      }
      const task = await api('/tasks', { method: 'POST', body: JSON.stringify(payload) })
      onCreated(task)
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Give your team a task" description="Write it like you would brief a colleague. No technical setup needed.">
      <form className="form-stack" onSubmit={submit}>
        <label className="field">
          <span>What needs to be done?</span>
          <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Draft a proposal, review a design, summarize research…" rows={5} required />
        </label>
        <button type="button" className="example-link" onClick={() => setPrompt(EXAMPLE)}>Use an example brief</button>

        <div className="field">
          <span>Who should work on it?</span>
          <div className="choice-row">
            <button type="button" className={`choice ${mode === 'auto' ? 'selected' : ''}`} onClick={() => setMode('auto')}>
              <strong>Let Lucy choose</strong>
              <small>Uses available teammates automatically</small>
            </button>
            <button type="button" className={`choice ${mode === 'specific' ? 'selected' : ''}`} onClick={() => setMode('specific')}>
              <strong>Choose teammates</strong>
              <small>Pick the people you want involved</small>
            </button>
          </div>
        </div>

        {mode === 'specific' && (
          <div className="agent-picker">
            {readyAgents.length === 0 && <div className="form-error">No teammates are online right now. You can still let Lucy choose.</div>}
            {readyAgents.map((agent) => (
              <label key={agent.id} className={`agent-option ${selected.includes(agent.id) ? 'selected' : ''}`}>
                <input type="checkbox" checked={selected.includes(agent.id)} onChange={() => toggleAgent(agent.id)} />
                <Avatar name={agent.name} role={agent.role} />
                <span><strong>{agent.name}</strong><small>{roleLabel(agent.role)}</small></span>
              </label>
            ))}
          </div>
        )}

        <label className="field">
          <span>How should they work?</span>
          <select value={strategy} onChange={(event) => setStrategy(event.target.value)}>
            {STRATEGIES.map((item) => <option key={item.value} value={item.value}>{item.label} — {item.hint}</option>)}
          </select>
        </label>

        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon="play" disabled={busy}>{busy ? 'Starting…' : 'Start work'}</Button>
        </div>
      </form>
    </Modal>
  )
}
