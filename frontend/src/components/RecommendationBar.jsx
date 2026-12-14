import { Link } from 'react-router-dom'
import { useAutomator } from '../automation/Automator.jsx'
import { api, formatDate } from '../api.js'
import { useT } from '../context.jsx'
import { aboutText } from '../describe.js'
import { useLoad } from '../hooks.js'

// Shows the most important next step across all courses (GET /api/next).
// "Uradi umesto mene" hands it to the automator; "Otvori" just goes to the page.
export default function RecommendationBar() {
  const t = useT()
  const { start, running, mode, setMode } = useAutomator()
  const { data } = useLoad(() => api('/next'), [])
  const top = data?.top
  if (!top) return null

  if (!top.intent) {
    return <div className="rec rec-idle">{t(top.reason)}</div>
  }
  return (
    <div className="rec" data-intent={top.intent}>
      <div>
        <strong>Predlog:</strong> {t(top.reason)}
        <div className="rec-detail">
          {top.course_title}
          {aboutText(top.about) && <> · {aboutText(top.about)}</>}
          {top.deadline && <> · rok {formatDate(top.deadline)}</>}
        </div>
      </div>
      <div className="rec-actions">
        <button onClick={() => start(top)} disabled={running}>Uradi umesto mene</button>
        <Link className="button secondary" to={top.route}>Otvori</Link>
        <select value={mode} onChange={(e) => setMode(e.target.value)} title="Kako agent nalazi objekat">
          <option value="exact">tačna stranica</option>
          <option value="describe">po opisu sa spiska</option>
        </select>
      </div>
    </div>
  )
}
