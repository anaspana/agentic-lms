import { Link } from 'react-router-dom'
import { formatDate } from '../api.js'
import { aboutText } from '../describe.js'
import { useAutomator } from '../automation/Automator.jsx'
import { useSession, useT } from '../context.jsx'
import { useNext } from '../hooks.js'
import { Page } from './common.jsx'

// Start page: the next step in each enrolled course.
export default function HomePage() {
  const { user } = useSession()
  const t = useT()
  const { start, running } = useAutomator()
  const { data, loading, error } = useNext()

  if (user.role !== 'student') {
    return (
      <Page title={`Zdravo, ${user.name}`}>
        <p>Izaberite kurs u meniju <Link to="/courses">Kursevi</Link>.</p>
      </Page>
    )
  }
  return (
    <Page title={`Zdravo, ${user.name}`} loading={loading} error={error}>
      {data?.per_course.length === 0 && (
        <p>Niste upisani ni na jedan kurs. <Link to="/courses">Pogledajte kurseve</Link>.</p>
      )}
      <ul className="list">
        {data?.per_course.map((r) => (
          <li key={r.course_id}>
            <Link to={`/courses/${r.course_id}`}><strong>{r.course_title}</strong></Link>
            <span>{t(r.reason)}</span>
            {r.explanation && <span className="rec-why">{r.explanation}</span>}
            {r.agent_pending && <span className="muted">agent još razmatra…</span>}
            {aboutText(r.about) && <span className="muted">{aboutText(r.about)}</span>}
            {r.deadline && <span className="muted">rok {formatDate(r.deadline)}</span>}
            {r.route && (
              <span className="row-actions">
                <button className="small" onClick={() => start(r)} disabled={running}>Uradi</button>
                <Link className="button small secondary" to={r.route}>Otvori</Link>
              </span>
            )}
          </li>
        ))}
      </ul>
    </Page>
  )
}
