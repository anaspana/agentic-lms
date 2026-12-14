import { Link } from 'react-router-dom'
import FormView from '../components/FormView.jsx'
import { useSession } from '../context.jsx'
import { Page, useCourse } from './common.jsx'

const SECTIONS = [
  ['announcements', 'Obaveštenja'],
  ['materials', 'Materijali'],
  ['assignments', 'Zadaci'],
  ['exams', 'Ispiti'],
]

const TEACHER_ACTIONS = [
  ['announcements', 'Objavi obaveštenje'],
  ['materials', 'Objavi materijal'],
  ['grades', 'Oceni zadatak'],
  ['exams', 'Zakaži ispit'],
  ['exam-results', 'Unesi ocenu sa ispita'],
]

export default function CoursePage() {
  const { user } = useSession()
  const { id, data: course, loading, error } = useCourse()
  const isStudent = user.role === 'student'

  if (course && isStudent && !course.enrolled) {
    return (
      <Page title={course.title}>
        <p>Niste upisani na ovaj kurs.</p>
        <FormView name="enroll_course" known={{ course_id: id }} submitLabel="Upiši se" />
      </Page>
    )
  }

  return (
    <Page title={course?.title} loading={loading} error={error}>
      {isStudent && course?.passed && <p className="tag">Položeno, ocena {course.final_grade}</p>}
      <ul className="cards">
        {SECTIONS.map(([key, label]) => (
          <li key={key}>
            <Link to={`/courses/${id}/${key}`}>
              <strong>{label}</strong>
              <span className="muted">{course?.[key]?.length ?? 0}</span>
            </Link>
          </li>
        ))}
      </ul>
      {!isStudent && (
        <>
          <h2>Nastavnik</h2>
          <ul className="list">
            {TEACHER_ACTIONS.map(([key, label]) => (
              <li key={key}><Link to={`/teach/${id}/${key}/new`}>{label}</Link></li>
            ))}
          </ul>
        </>
      )}
    </Page>
  )
}
