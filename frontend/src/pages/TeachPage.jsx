import { useState } from 'react'
import { useParams } from 'react-router-dom'
import FormView from '../components/FormView.jsx'
import { useSession } from '../context.jsx'
import { Page, useCourse } from './common.jsx'

// Teacher forms: the course comes from the URL, every other field is rendered from the description.
const FORM_BY_PAGE = {
  announcements: 'post_announcement',
  materials: 'post_material',
  grades: 'post_grade',
  exams: 'schedule_exam',
  'exam-results': 'post_exam_result',
}

export default function TeachPage() {
  const { what } = useParams()
  const { id, data: course, loading, error } = useCourse()
  const { forms } = useSession()
  const [done, setDone] = useState(0)
  const name = FORM_BY_PAGE[what]
  return (
    <Page title={forms[name]?.title ?? 'Nastavnik'} course={course} loading={loading} error={error}>
      {name ? (
        <FormView key={done} name={name} known={{ course_id: id }} onDone={() => setDone(done + 1)} />
      ) : <p className="error">Nepoznata stranica.</p>}
      {done > 0 && <p className="ok">Sačuvano.</p>}
    </Page>
  )
}
