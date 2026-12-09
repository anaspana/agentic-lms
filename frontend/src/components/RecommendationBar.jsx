import { Link } from 'react-router-dom'
import { api, formatDate } from '../api.js'
import { useT } from '../context.jsx'
import { useLoad } from '../hooks.js'

// What the object is, in words a person recognises (lesson title, exam period...).
export function aboutText(about) {
  if (!about) return ''
  return about.title ?? about.period_name ?? ''
}

// Shows the most important next step across all courses (GET /api/next).
// For now it only links to the right page; the automator will carry the action out.
export default function RecommendationBar() {
  const t = useT()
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
      <Link className="button" to={top.route}>Otvori</Link>
    </div>
  )
}
