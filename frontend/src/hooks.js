import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

// Loads data and reloads it whenever something changes in the app (see notifyChanged).
export function useLoad(load, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true })

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps)

  const reload = useCallback(() => {
    let alive = true
    run()
      .then((data) => alive && setState({ data, error: null, loading: false }))
      .catch((error) => alive && setState({ data: null, error, loading: false }))
    return () => {
      alive = false
    }
  }, [run])

  useEffect(() => {
    const cancel = reload()
    window.addEventListener('lms:changed', reload)
    return () => {
      cancel()
      window.removeEventListener('lms:changed', reload)
    }
  }, [reload])

  return { ...state, reload }
}

// GET /api/next. The backend answers at once: with the agent's choice if the model has
// already decided for this situation, otherwise with the rule's choice marked agent_pending
// while the model thinks in the background. Until it is done, ask again every few seconds.
export function useNext() {
  const result = useLoad(() => api('/next'), [])
  const { data, reload } = result
  useEffect(() => {
    if (!data?.agent_pending) return undefined
    const id = setTimeout(reload, 4000)
    return () => clearTimeout(id)
  }, [data, reload])
  return result
}
