import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { useT } from '../context.jsx'
import { useLoad } from '../hooks.js'

// Course detail (GET /api/courses/:id) for the course in the URL.
export function useCourse() {
  const { courseId } = useParams()
  const id = Number(courseId)
  const res = useLoad(() => api(`/courses/${id}`), [id])
  return { id, ...res }
}

// Common wrapper: loading, error, and a link back to the course.
export function Page({ title, course, loading, error, children }) {
  const t = useT()
  if (loading) return <p className="muted">Učitavanje…</p>
  if (error) return <p className="error">{t(error.detail?.code)}</p>
  return (
    <section>
      {course && <Link className="back" to={`/courses/${course.id}`}>← {course.title}</Link>}
      <h1>{title}</h1>
      {children}
    </section>
  )
}

export function findById(list, id) {
  return (list ?? []).find((x) => x.id === Number(id))
}
