import { NavLink, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import PendingProposals from './components/PendingProposals.jsx'
import RecommendationBar from './components/RecommendationBar.jsx'
import { useSession } from './context.jsx'
import CoursePage from './pages/CoursePage.jsx'
import CoursesPage from './pages/CoursesPage.jsx'
import HomePage from './pages/HomePage.jsx'
import {
  AnnouncementPage, AssignmentPage, ExamPage, ExamResultPage, GradePage, MaterialPage,
} from './pages/ItemPages.jsx'
import { AnnouncementsPage, AssignmentsPage, ExamsPage, MaterialsPage } from './pages/ListPages.jsx'
import LoginPage from './pages/LoginPage.jsx'
import TeachPage from './pages/TeachPage.jsx'

// Routes match the pages named in the backend: form routes (backend/app/forms.py)
// and list pages (objects.<name>.list_page in the process model).
export default function App() {
  const { user, ready, logout } = useSession()
  const navigate = useNavigate()
  if (!ready) return null

  return (
    <>
      <header className="top">
        <NavLink to="/" className="brand">Agentski LMS</NavLink>
        {user && (
          <nav>
            <NavLink to="/">Početna</NavLink>
            <NavLink to="/courses">Kursevi</NavLink>
            <span className="muted">{user.name}</span>
            <button className="link" onClick={() => { logout(); navigate('/') }}>Odjava</button>
          </nav>
        )}
      </header>
      {user?.role === 'student' && (
        <>
          <PendingProposals />
          <RecommendationBar />
        </>
      )}
      <main>
        {!user ? <LoginPage /> : (
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/courses" element={<CoursesPage />} />
            <Route path="/courses/:courseId" element={<CoursePage />} />
            <Route path="/courses/:courseId/announcements" element={<AnnouncementsPage />} />
            <Route path="/courses/:courseId/announcements/:announcementId" element={<AnnouncementPage />} />
            <Route path="/courses/:courseId/materials" element={<MaterialsPage />} />
            <Route path="/courses/:courseId/materials/:materialId" element={<MaterialPage />} />
            <Route path="/courses/:courseId/assignments" element={<AssignmentsPage />} />
            <Route path="/courses/:courseId/assignments/:assignmentId" element={<AssignmentPage />} />
            <Route path="/courses/:courseId/assignments/:assignmentId/grade" element={<GradePage />} />
            <Route path="/courses/:courseId/exams" element={<ExamsPage />} />
            <Route path="/courses/:courseId/exams/:examId" element={<ExamPage />} />
            <Route path="/courses/:courseId/exams/:examId/result" element={<ExamResultPage />} />
            <Route path="/teach/:courseId/:what/new" element={<TeachPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        )}
      </main>
    </>
  )
}
