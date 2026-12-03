import { useEffect, useState } from 'react'
import { api } from '../lib/api.js'
import { Button, Modal } from './UI.jsx'

export default function NewProjectModal({ open, onClose, onCreated }) {
  const [title, setTitle] = useState('')
  const [requirements, setRequirements] = useState('')
  const [deadline, setDeadline] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setTitle('')
    setRequirements('')
    setDeadline('')
    setError('')
  }, [open])

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const payload = { title: title.trim(), client_requirements: requirements.trim() }
      if (deadline) payload.deadline = new Date(deadline).toISOString()
      const project = await api('/projects', { method: 'POST', body: JSON.stringify(payload) })
      onCreated(project)
      onClose()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title="Start a new project" description="Explain the outcome you want. Your AI team will turn it into a plan and a set of tasks.">
      <form className="form-stack" onSubmit={submit}>
        <label className="field">
          <span>Project name</span>
          <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Customer portal redesign" required />
        </label>
        <label className="field">
          <span>What should the team build?</span>
          <textarea value={requirements} onChange={(event) => setRequirements(event.target.value)} placeholder="Describe the pages, features, and what a successful result looks like…" rows={6} required />
        </label>
        <label className="field">
          <span>Target date <em>optional</em></span>
          <input type="date" value={deadline} onChange={(event) => setDeadline(event.target.value)} />
        </label>
        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" icon="spark" disabled={busy}>{busy ? 'Creating…' : 'Create project'}</Button>
        </div>
      </form>
    </Modal>
  )
}
