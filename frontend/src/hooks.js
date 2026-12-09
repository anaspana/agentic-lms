import { useCallback, useEffect, useState } from 'react'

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
