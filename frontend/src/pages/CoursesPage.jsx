import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { useSession } from '../context.jsx'
import { useLoad } from '../hooks.js'
import { Page } from './common.jsx'

// All courses. This is also the list page the automator opens to find a course to enroll in.
export default function CoursesPage() {
  const { user } = useSession()
  const { data, loading, error } = useLoad(() => api('/courses'), [])
  return (
    <Page title="Kursevi" loading={loading} error={error}>
      <ul className="list">
        {data?.map((c) => (
          <li key={c.id} data-object="course" data-id={c.id} data-title={c.title}>
            <Link to={`/courses/${c.id}`}>{c.title}</Link>
            {user.role === 'student' && (
              <span className={c.enrolled ? 'tag' : 'tag tag-muted'}>{c.enrolled ? 'upisana' : 'nisi upisana'}</span>
            )}
          </li>
        ))}
      </ul>
    </Page>
  )
}
