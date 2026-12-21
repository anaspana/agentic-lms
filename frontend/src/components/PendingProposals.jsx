import { useEffect } from 'react'
import { api, formatDate, notifyChanged } from '../api.js'
import { useAutomator } from '../automation/Automator.jsx'
import { useSession } from '../context.jsx'
import { aboutText } from '../describe.js'
import { useLoad } from '../hooks.js'

// Actions an agent proposed from outside the app (an MCP client) that change data.
// Nothing happens until the user picks "Izvrši": then the automator carries the action out
// in front of them and asks for confirmation as usual. "Odbij" drops the proposal.
export default function PendingProposals() {
  const { forms } = useSession()
  const { start, running } = useAutomator()
  const { data, reload } = useLoad(() => api('/agent/pending'), [])

  // an MCP client acts outside the app, so look for new proposals now and then
  useEffect(() => {
    const timer = setInterval(reload, 10000)
    return () => clearInterval(timer)
  }, [reload])

  if (!data?.length) return null

  const reject = async (id) => {
    await api(`/agent/pending/${id}/cancel`, { method: 'POST' })
    notifyChanged()
  }

  return (
    <section className="proposals" aria-label="Predlozi agenta">
      <strong>Agent predlaže ({data.length})</strong>
      <ul className="list">
        {data.map((p) => (
          <li key={p.pending_id} data-pending={p.pending_id}>
            <span>
              {forms[p.intent]?.title ?? p.intent}
              {aboutText(p.about) && <span className="muted"> · {aboutText(p.about)}</span>}
              <span className="muted"> · {p.course_title}</span>
            </span>
            {p.explanation && <span className="rec-why">{p.explanation}</span>}
            <span className="muted">{formatDate(p.created_at)}</span>
            <span className="row-actions">
              <button className="small" onClick={() => start(p)} disabled={running}>Izvrši</button>
              <button className="small secondary" onClick={() => reject(p.pending_id)} disabled={running}>Odbij</button>
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
