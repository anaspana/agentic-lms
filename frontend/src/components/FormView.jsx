import { useEffect, useId, useState } from 'react'
import { notifyChanged, submitForm } from '../api.js'
import { registerForm, unregisterForm } from '../automation/pageForms.js'
import { useSession, useT } from '../context.jsx'

const LONG_TEXT = new Set(['text', 'body', 'content'])

// Renders a form from the description the backend gives (GET /api/forms).
// Fields whose value comes from the page (e.g. material_id from the URL) are passed in `known`
// and are not shown; only the rest become inputs. No form is written by hand.
export default function FormView({ name, known = {}, submitLabel, onDone }) {
  const { forms } = useSession()
  const t = useT()
  const id = useId()
  const spec = forms[name]
  const [values, setValues] = useState({})
  const [status, setStatus] = useState({ busy: false, error: null, done: false })

  useEffect(() => {
    if (!spec) return undefined
    registerForm(id, {
      name: spec.name,
      title: spec.title,
      description: spec.description,
      mutating: spec.mutating,
      inputSchema: spec.inputSchema,
      known,
    })
    return () => unregisterForm(id)
    // known is rebuilt on every render, so compare it by value
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, spec, JSON.stringify(known)])

  if (!spec) return null

  const props = spec.inputSchema.properties
  const required = new Set(spec.inputSchema.required)
  const fields = Object.keys(props).filter((f) => !(f in known))

  const submit = async (e) => {
    e.preventDefault()
    const params = { ...known }
    for (const f of fields) {
      const raw = values[f]
      if (raw === undefined || raw === '') continue
      params[f] = props[f].type === 'integer' ? Number(raw) : raw
    }
    setStatus({ busy: true, error: null, done: false })
    try {
      const res = await submitForm(name, params)
      setStatus({ busy: false, error: null, done: true })
      setValues({})
      onDone?.(res.result)
      notifyChanged()
    } catch (err) {
      setStatus({ busy: false, error: err.detail ?? { code: 'INVALID_REQUEST' }, done: false })
    }
  }

  return (
    <form className="form" data-form={name} onSubmit={submit}>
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
