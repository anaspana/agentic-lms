import { createContext, useCallback, useContext, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { aboutText } from '../describe.js'
import { useT } from '../context.jsx'
import { findOnPage } from './findOnPage.js'
import { findForm, waitFor } from './pageForms.js'

// Carries out a recommendation in front of the user:
//   1. opens the page: the exact one, or the list page where it finds the object by description
//   2. finds the form for the recommended activity among the forms the page exposes
//   3. shows the values it will send, typing them in
//   4. asks for confirmation if the activity changes data
//   5. submits as the agent, so the event log records who acted
// Nothing here is an LLM: the recommendation and the page description are enough.

const PAUSE = 450
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const STEPS = {
  open: 'Otvaram stranicu',
  find: 'Tražim na spisku',
  form: 'Pronalazim formu',
  fill: 'Popunjavam formu',
  confirm: 'Čekam vašu potvrdu',
  submit: 'Izvršavam',
}

const AutomatorContext = createContext(null)

export function useAutomator() {
  return useContext(AutomatorContext)
}

function readMode() {
  try {
    return localStorage.getItem('lms.automator.mode') === 'describe' ? 'describe' : 'exact'
  } catch {
    return 'exact'
  }
}

async function highlight(el, ms = 900) {
  if (!el) return
  el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  el.classList.add('auto-focus')
  await sleep(ms)
  el.classList.remove('auto-focus')
}

export function AutomatorProvider({ children }) {
  const navigate = useNavigate()
  const t = useT()
  const [run, setRun] = useState(null) // { rec, steps, state, message }
  const confirmRef = useRef(null)
  const [mode, setModeState] = useState(readMode)

  const setMode = (m) => {
    setModeState(m)
    try {
      localStorage.setItem('lms.automator.mode', m)
    } catch {
      // the choice just won't be remembered
    }
  }

  const step = (key, status) =>
    setRun((r) => r && { ...r, steps: r.steps.map((s) => (s.key === key ? { ...s, status } : s)) })

  const finish = (state, message) => setRun((r) => r && { ...r, state, message })

  const start = useCallback(async (rec) => {
    const byDescription = mode === 'describe' || !rec.target || Object.keys(rec.target).length === 0
    const keys = ['open', ...(byDescription ? ['find'] : []), 'form', 'fill',
      ...(rec.mutating ? ['confirm'] : []), 'submit']
    setRun({ rec, state: 'running', message: null,
      steps: keys.map((key) => ({ key, label: STEPS[key], status: 'pending' })) })

    let current = 'open'
    try {
      step('open', 'active')
      navigate(byDescription ? rec.list_route : rec.route)
      await sleep(PAUSE)
      step('open', 'done')

      if (byDescription) {
        current = 'find'
        step('find', 'active')
        let miss = null
        const { item } = await waitFor(() => {
          const r = findOnPage(rec.about)
          miss = r
          return r.item ? r : null
        }).catch(() => {
          throw new Error(miss?.count > 1 ? 'AMBIGUOUS' : 'NOT_FOUND_ON_PAGE')
        })
        await highlight(item)
        navigate(new URL(item.querySelector('a').href).pathname)
        step('find', 'done')
      }

      current = 'form'
      step('form', 'active')
      const form = await waitFor(() => findForm(rec.intent)).catch(() => {
        throw new Error('FORM_NOT_ON_PAGE')
      })
      await highlight(form.handle.element(), 600)
      step('form', 'done')

      current = 'fill'
      step('fill', 'active')
      await form.handle.typeKnown()
      await sleep(PAUSE)
      step('fill', 'done')

      if (rec.mutating) {
        current = 'confirm'
        step('confirm', 'active')
        const ok = await new Promise((resolve) => {
          confirmRef.current = resolve
          setRun((r) => r && { ...r, asking: { open: form.handle.openFields() } })
        })
        confirmRef.current = null
        setRun((r) => r && { ...r, asking: null })
        if (!ok) {
          form.handle.hide()
          step('confirm', 'cancelled')
          finish('cancelled', 'Otkazano. Ništa nije promenjeno.')
          return
        }
        step('confirm', 'done')
      }

      current = 'submit'
      step('submit', 'active')
      await form.handle.submit('agent', rec.pending_id ?? null)
      step('submit', 'done')
      finish('done', 'Gotovo.')
    } catch (err) {
      step(current, 'error')
      const code = err.detail?.code ?? err.message
      finish('error', t(code))
    }
  }, [mode, navigate, t])

  const answer = (ok) => confirmRef.current?.(ok)
  const close = () => {
    confirmRef.current?.(false)
    setRun(null)
  }

  return (
    <AutomatorContext.Provider value={{ start, running: run?.state === 'running', mode, setMode }}>
      {children}
      {run && <Panel run={run} t={t} answer={answer} close={close} />}
    </AutomatorContext.Provider>
  )
}

function Panel({ run, t, answer, close }) {
  const { rec } = run
  return (
    <aside className="auto-panel" role="status" aria-live="polite">
      <header>
        <strong>Agent radi za vas</strong>
        {run.state !== 'running' && <button className="link" onClick={close}>Zatvori</button>}
      </header>
      <p className="auto-what">
        {t(rec.reason)}
        {rec.explanation && <span className="rec-why">{rec.explanation}</span>}
        <span className="muted">{rec.course_title}{aboutText(rec.about) && ` · ${aboutText(rec.about)}`}</span>
      </p>
      <ol className="auto-steps">
        {run.steps.map((s) => (
          <li key={s.key} className={`s-${s.status}`}>{s.label}</li>
        ))}
      </ol>
      {run.asking && (
        <div className="auto-confirm">
          <p>Ova akcija menja podatke. Da li da je izvršim?</p>
          {run.asking.open.length > 0 && (
            <p className="muted">Pre potvrde možete popuniti ostala polja u formi.</p>
          )}
          <div className="form-actions">
            <button onClick={() => answer(true)}>Potvrdi</button>
            <button className="secondary" onClick={() => answer(false)}>Otkaži</button>
          </div>
        </div>
      )}
      {run.message && <p className={run.state === 'error' ? 'error' : 'ok'}>{run.message}</p>}
    </aside>
  )
}
