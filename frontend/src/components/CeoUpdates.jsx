import { useEffect, useRef, useState } from 'react'
import { usePolling } from '../lib/api.js'
import { timeAgo, truncate } from '../lib/format.js'
import { Badge, Icon } from './UI.jsx'

const KIND_ICONS = { alert: 'alert', briefing: 'spark', task: 'check', project: 'projects' }

export default function CeoUpdates({ notify }) {
  const updates = usePolling('/streaming/ceo/updates?limit=20', 15000)
  const [open, setOpen] = useState(false)
  const [unseen, setUnseen] = useState(0)
  const seenRef = useRef(null)

  useEffect(() => {
    const items = updates.data
    if (!items) return
    if (seenRef.current === null) {
      seenRef.current = new Set(items.map((item) => item.id))
      return
    }
    const fresh = items.filter((item) => !seenRef.current.has(item.id))
    if (fresh.length === 0) return
    fresh.forEach((item) => seenRef.current.add(item.id))
    setUnseen((count) => count + fresh.length)
    const priority = fresh.find((item) => item.kind === 'alert') || fresh.find((item) => item.kind === 'briefing')
    if (priority) notify(priority.message || priority.title, priority.kind === 'alert' ? 'warning' : 'success')
  }, [updates.data, notify])

  const toggle = () => {
    setOpen((value) => !value)
    setUnseen(0)
  }

  return (
    <div className="ceo-updates">
      <button className={`ceo-live-button ${open ? 'active' : ''}`} onClick={toggle} aria-label="Open Lucy's live updates">
        <Icon name="spark" size={16} />
        <span>Lucy live</span>
        {unseen > 0 && <span className="ceo-unseen">{unseen > 9 ? '9+' : unseen}</span>}
        <span className={`live-dot ${updates.data ? '' : 'waiting'}`} />
      </button>

      {open && <div className="ceo-scrim" onClick={() => setOpen(false)} />}
      {open && (
        <div className="ceo-drawer">
          <div className="ceo-drawer-head">
            <div><div className="eyebrow">CEO updates</div><h3>Lucy's live briefing</h3></div>
            <button className="icon-button" onClick={() => setOpen(false)} aria-label="Close updates"><Icon name="close" size={16} /></button>
          </div>
          {updates.loading && !updates.data && <p className="muted">Connecting to Lucy…</p>}
          {updates.error && <div className="form-error">{updates.error}</div>}
          {(!updates.data || updates.data.length === 0) && !updates.loading && <p className="muted">Nothing new from Lucy yet.</p>}
          <div className="ceo-update-list">
            {(updates.data || []).map((item) => (
              <div className={`ceo-update-row ${item.severity}`} key={item.id}>
                <span className={`ceo-update-icon ${item.severity}`}><Icon name={KIND_ICONS[item.kind] || 'spark'} size={15} /></span>
                <div>
                  <div className="ceo-update-title"><strong>{item.title}</strong><small>{timeAgo(item.timestamp)}</small></div>
                  <p>{truncate(item.message, 170)}</p>
                  {item.kind === 'alert' && <Badge tone={item.severity === 'warning' ? 'warning' : 'danger'}>{item.severity}</Badge>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
