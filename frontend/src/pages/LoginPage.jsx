import { useState } from 'react'
import { useSession, useT } from '../context.jsx'

export default function LoginPage() {
  const { login } = useSession()
  const t = useT()
  const [email, setEmail] = useState('ana@lms.test')
  const [password, setPassword] = useState('test')
  const [error, setError] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      await login(email, password)
    } catch (err) {
      setError(err.detail?.code ?? 'INVALID_REQUEST')
    }
  }

  return (
    <section className="login">
      <h1>Prijava</h1>
      <form className="form" onSubmit={submit}>
        <label className="field">
          <span>Email</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="field">
          <span>Lozinka</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <div className="form-actions">
          <button type="submit">Prijavi se</button>
        </div>
        {error && <p className="error">{t(error)}</p>}
      </form>
      <p className="muted">Demo nalozi: ana@lms.test (studentkinja), nastavnik@lms.test (nastavnik), lozinka: test</p>
    </section>
  )
}
