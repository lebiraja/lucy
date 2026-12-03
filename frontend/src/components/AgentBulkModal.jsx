import { useState } from 'react'
import { api } from '../lib/api.js'
import { Badge, Button, Icon, Modal } from './UI.jsx'

const EXAMPLE = 'Research-1 | http://192.168.73.46:9002\nResearch-2 | http://192.168.73.47:9002\nhttp://192.168.73.48:9002'

export default function AgentBulkModal({ onClose, onSaved }) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  const submit = async (event) => {
    event.preventDefault()
    const lines = text.split('\n').map((line) => line.trim()).filter(Boolean)
    if (lines.length === 0) {
      setError('Add at least one endpoint.')
      return
    }
    const agents = lines.map((line, index) => {
      const parts = line.split('|').map((part) => part.trim())
      if (parts.length >= 2) return { name: parts[0], endpoint: parts[1] }
      return { name: `Agent-${index + 1}`, endpoint: parts[0] }
    })
    setBusy(true)
    setError('')
    try {
      const response = await api('/agents/bulk-register', { method: 'POST', body: JSON.stringify({ agents }) })
      setResult(response)
      onSaved(response)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal open wide onClose={onClose} title="Add several teammates" description="Paste one endpoint per line. Use name | endpoint when you want a specific name.">
      <form className="form-stack" onSubmit={submit}>
        <label className="field">
          <span>Endpoints</span>
          <textarea rows={7} value={text} onChange={(event) => { setText(event.target.value); setResult(null); setError('') }} placeholder={EXAMPLE} />
        </label>
        <button type="button" className="example-link" onClick={() => setText(EXAMPLE)}>Use an example list</button>

        {result && (
          <div className="bulk-results">
            <div className="bulk-result-head">
              <strong>{result.registered} added</strong>
              <Badge tone={result.failed ? 'warning' : 'success'}>{result.failed} failed</Badge>
            </div>
            {result.results.map((item) => (
              <div className={`bulk-result-row ${item.success ? 'ok' : 'fail'}`} key={`${item.endpoint}-${item.name}`}>
                <Icon name={item.success ? 'check' : 'alert'} size={15} />
                <div><strong>{item.name}</strong><small>{item.endpoint}</small>{item.error && <span>{item.error}</span>}</div>
                {item.success && <Badge tone="success">Added</Badge>}
              </div>
            ))}
          </div>
        )}

        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          <Button type="button" variant="ghost" onClick={onClose}>{result ? 'Done' : 'Cancel'}</Button>
          <Button type="submit" icon="plus" disabled={busy || !text.trim()}>{busy ? 'Adding…' : 'Add teammates'}</Button>
        </div>
      </form>
    </Modal>
  )
}
