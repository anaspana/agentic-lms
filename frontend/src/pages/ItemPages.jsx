import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { formatDate } from '../api.js'
import FormView from '../components/FormView.jsx'
import { Page, findById, useCourse } from './common.jsx'

// One page per object. The action itself is always a form built from its description.

export function AnnouncementPage() {
  const { announcementId } = useParams()
  const { data: course, loading, error } = useCourse()
  const [opened, setOpened] = useState(null)
  const a = findById(course?.announcements, announcementId)
  return (
    <Page title={a?.title ?? 'Obaveštenje'} course={course} loading={loading} error={error}>
      {a && <p className="muted">{formatDate(a.posted_at)}</p>}
      {opened ? <p className="content">{opened.body}</p> : (
        <FormView name="read_announcement" known={{ announcement_id: Number(announcementId) }}
                  submitLabel="Otvori obaveštenje" onDone={setOpened} />
      )}
    </Page>
  )
}

function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export function MaterialPage() {
  const { materialId } = useParams()
  const { data: course, loading, error } = useCourse()
  const [file, setFile] = useState(null)
  const m = findById(course?.materials, materialId)
  const done = (result) => {
    setFile(result)
    downloadText(`${result.title}.txt`, result.content || result.title)
  }
  return (
    <Page title={m?.title ?? 'Materijal'} course={course} loading={loading} error={error}>
      <FormView name="download_material" known={{ material_id: Number(materialId) }}
                submitLabel="Preuzmi" onDone={done} />
      {file && <p className="ok">Preuzeto: {file.title}</p>}
    </Page>
  )
}

export function AssignmentPage() {
  const { assignmentId } = useParams()
  const { data: course, loading, error } = useCourse()
  const [sent, setSent] = useState(false)
  const a = findById(course?.assignments, assignmentId)
  const graded = (course?.grades ?? []).some((g) => g.assignment_id === Number(assignmentId))
  return (
    <Page title={a?.title ?? 'Zadatak'} course={course} loading={loading} error={error}>
      {a && (
        <>
          <p>{a.description}</p>
          <p className="muted">Rok: {formatDate(a.due_at)}</p>
        </>
      )}
      {sent ? <p className="ok">Zadatak je predat.</p> : (
        <FormView name="submit_assignment" known={{ assignment_id: Number(assignmentId) }}
                  submitLabel="Predaj" onDone={() => setSent(true)} />
      )}
      {graded && <Link to="grade">Pogledaj ocenu</Link>}
    </Page>
  )
}

export function GradePage() {
  const { assignmentId } = useParams()
  const { data: course, loading, error } = useCourse()
  const [grade, setGrade] = useState(null)
  const a = findById(course?.assignments, assignmentId)
  return (
    <Page title={`Ocena: ${a?.title ?? ''}`} course={course} loading={loading} error={error}>
      {grade ? <p className="big">{grade.value}</p> : (
        <FormView name="view_grade" known={{ assignment_id: Number(assignmentId) }}
                  submitLabel="Prikaži ocenu" onDone={setGrade} />
      )}
    </Page>
  )
}

export function ExamPage() {
  const { examId } = useParams()
  const { data: course, loading, error } = useCourse()
  const e = findById(course?.exams, examId)
  const known = { exam_id: Number(examId) }
  return (
    <Page title={e ? `Ispit: ${e.period_name}` : 'Ispit'} course={course} loading={loading} error={error}>
      {e && (
        <dl className="facts">
          <dt>Datum ispita</dt><dd>{formatDate(e.exam_at)}</dd>
          <dt>Prijava</dt><dd>{formatDate(e.registration_opens)} do {formatDate(e.registration_closes)}</dd>
          <dt>Status</dt><dd>{e.registered ? 'prijavljen' : 'nije prijavljen'}</dd>
        </dl>
      )}
      {e?.grade != null ? <Link to="result">Rezultat ispita</Link>
        : e?.registered ? <FormView name="cancel_exam_registration" known={known} submitLabel="Odjavi ispit" />
          : <FormView name="register_exam" known={known} submitLabel="Prijavi ispit" />}
    </Page>
  )
}

export function ExamResultPage() {
  const { examId } = useParams()
  const { data: course, loading, error } = useCourse()
  const [result, setResult] = useState(null)
  const e = findById(course?.exams, examId)
  return (
    <Page title={`Rezultat: ${e?.period_name ?? ''}`} course={course} loading={loading} error={error}>
      {result ? <p className="big">{result.grade}</p> : (
        <FormView name="view_exam_result" known={{ exam_id: Number(examId) }}
                  submitLabel="Prikaži rezultat" onDone={setResult} />
      )}
    </Page>
  )
}
