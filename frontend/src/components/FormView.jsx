import { useEffect, useId, useRef, useState } from 'react'
import { notifyChanged, submitForm } from '../api.js'
import { registerForm, unregisterForm } from '../automation/pageForms.js'
import { useSession, useT } from '../context.jsx'

const LONG_TEXT = new Set(['text', 'body', 'content'])
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

// Renders a form from the description the backend gives (GET /api/forms).
// Fields whose value comes from the page (e.g. material_id from the URL) are passed in `known`
// and are not shown; only the rest become inputs. No form is written by hand.
//
// The form also registers a handle for the automator: it can reveal the known fields, type
// values into them so the user sees what is sent, and submit on the user's behalf.
export default function FormView({ name, known = {}, submitLabel, onDone }) {
  const { forms } = useSession()
  const t = useT()
  const id = useId()
  const spec = forms[name]
  const formRef = useRef(null)
  const [values, setValues] = useState({})
  const valuesRef = useRef(values)
  valuesRef.current = values
  const [shown, setShown] = useState({}) // known fields the automator is showing, with typed text
  const [status, setStatus] = useState({ busy: false, error: null })
  const onDoneRef = useRef(onDone)
  onDoneRef.current = onDone

  const props = spec?.inputSchema.properties ?? {}
  const fields = Object.keys(props).filter((f) => !(f in known))

  const send = async (actor, pendingId = null) => {
    const params = { ...known }
    for (const f of fields) {
      const raw = valuesRef.current[f]
      if (raw === undefined || raw === '') continue
      params[f] = props[f].type === 'integer' ? Number(raw) : raw
    }
    setStatus({ busy: true, error: null })
    try {
      const res = await submitForm(name, params, actor, pendingId)
      setStatus({ busy: false, error: null })
      setValues({})
      setShown({})
      onDoneRef.current?.(res.result)
      notifyChanged()
      return res.result
    } catch (err) {
      const error = err.detail ?? { code: 'INVALID_REQUEST' }
      setStatus({ busy: false, error })
      throw Object.assign(new Error(error.code), { detail: error })
    }
  }
  const sendRef = useRef(send)
  sendRef.current = send

  useEffect(() => {
    if (!spec) return undefined
    const handle = {
      element: () => formRef.current,
      // fields the user still has to fill, required first
      openFields: () => fields,
      async typeKnown(delay = 35) {
        for (const [field, value] of Object.entries(known)) {
          const text = String(value)
          for (let i = 1; i <= text.length; i++) {
            setShown((s) => ({ ...s, [field]: text.slice(0, i) }))
            await sleep(delay)
          }
        }
      },
      hide: () => setShown({}),
      submit: (actor, pendingId) => sendRef.current(actor, pendingId),
    }
    registerForm(id, {
      name: spec.name,
      title: spec.title,
      description: spec.description,
      mutating: spec.mutating,
      inputSchema: spec.inputSchema,
      known,
    }, handle)
    return () => unregisterForm(id)
    // known is rebuilt on every render, so compare it by value
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, spec, JSON.stringify(known)])

  if (!spec) return null
  const required = new Set(spec.inputSchema.required)

  const submit = (e) => {
    e.preventDefault()
    send('user').catch(() => {})
  }

  return (
    <form ref={formRef} className="form" data-form={name} onSubmit={submit}>
      {Object.entries(shown).map(([f, text]) => (
        <label key={f} className="field field-auto">
          <span>{props[f]?.description ?? f}</span>
          <input name={f} value={text} readOnly />
        </label>
      ))}
      {fields.map((f) => (
        <label key={f} className="field">
          <span>
            {props[f].description}
            {required.has(f) ? ' *' : ''}
          </span>
          <Input name={f} schema={props[f]} value={values[f] ?? ''}
                 onChange={(v) => setValues({ ...values, [f]: v })} />
        </label>
      ))}
      <div className="form-actions">
        <button type="submit" disabled={status.busy}>{submitLabel ?? spec.title}</button>
        {spec.mutating && <span className="hint">Ova akcija menja podatke.</span>}
      </div>
      {status.error && <p className="error">{t(status.error.code, status.error)}</p>}
    </form>
  )
}

function Input({ name, schema, value, onChange }) {
  const common = { name, value, onChange: (e) => onChange(e.target.value) }
  if (schema.format === 'date-time') return <input type="datetime-local" {...common} />
  if (schema.type === 'integer') return <input type="number" {...common} />
  if (LONG_TEXT.has(name)) return <textarea rows={4} {...common} />
  return <input type="text" {...common} />
}
