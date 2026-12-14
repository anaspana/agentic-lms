import { Link } from 'react-router-dom'
import { formatDate } from '../api.js'
import { Page, useCourse } from './common.jsx'

// The list pages named in the process model (objects.<name>.list_page).
// Each item carries data-object, data-id and the attributes from the model's `describe`,
// so an automator with a general recommendation ("the January period") can find it here.

function ListPage({ title, items, empty, render }) {
  const { data: course, loading, error } = useCourse()
  const list = course ? items(course) : []
  return (
    <Page title={title} course={course} loading={loading} error={error}>
      {list.length === 0 ? <p className="muted">{empty}</p> : <ul className="list">{list.map((x) => render(x, course))}</ul>}
    </Page>
  )
}

export function AnnouncementsPage() {
  return (
    <ListPage title="Obaveštenja" empty="Nema obaveštenja." items={(c) => c.announcements ?? []}
      render={(a, c) => (
        <li key={a.id} data-object="announcement" data-id={a.id} data-title={a.title}>
          <Link to={`/courses/${c.id}/announcements/${a.id}`}>{a.title}</Link>
          <span className="muted">{formatDate(a.posted_at)}</span>
        </li>
      )} />
  )
}

export function MaterialsPage() {
  return (
    <ListPage title="Materijali" empty="Nema materijala." items={(c) => c.materials ?? []}
      render={(m, c) => (
        <li key={m.id} data-object="material" data-id={m.id} data-lesson-no={m.lesson_no} data-title={m.title}>
          <Link to={`/courses/${c.id}/materials/${m.id}`}>{m.title}</Link>
        </li>
      )} />
  )
}

export function AssignmentsPage() {
  return (
    <ListPage title="Zadaci" empty="Nema zadataka." items={(c) => c.assignments ?? []}
      render={(a, c) => (
        <li key={a.id} data-object="assignment" data-id={a.id} data-title={a.title}>
          <Link to={`/courses/${c.id}/assignments/${a.id}`}>{a.title}</Link>
          <span className="muted">rok {formatDate(a.due_at)}</span>
        </li>
      )} />
  )
}

export function ExamsPage() {
  return (
    <ListPage title="Ispiti" empty="Nema zakazanih ispita." items={(c) => c.exams ?? []}
      render={(e, c) => (
        <li key={e.id} data-object="exam" data-id={e.id} data-period-code={e.period} data-period-name={e.period_name}>
          <Link to={`/courses/${c.id}/exams/${e.id}`}>{e.period_name}</Link>
          <span className="muted">ispit {formatDate(e.exam_at)}</span>
          {e.registered && <span className="tag">prijavljen</span>}
          {e.grade != null && <span className="tag">ocena {e.grade}</span>}
        </li>
      )} />
  )
}
