import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, setToken, getToken } from './api.js'

// ---- messages: code -> Serbian text, from GET /api/messages ----

const MessagesContext = createContext((code) => code)

export function MessagesProvider({ children }) {
  const [messages, setMessages] = useState({})
  useEffect(() => {
    api('/messages?lang=sr').then(setMessages).catch(() => setMessages({}))
  }, [])

  const t = useCallback(
    (code, extra = {}) => {
      if (!code) return ''
      const text = messages[code]
      if (!text) return code === 'INVALID_REQUEST' ? 'Neispravan zahtev.' : code
      return text.replace(/\{(\w+)\}/g, (_, key) => extra[key] ?? `{${key}}`)
    },
    [messages],
  )
  return <MessagesContext.Provider value={t}>{children}</MessagesContext.Provider>
}

export function useT() {
  return useContext(MessagesContext)
}

// ---- logged-in user and the form descriptions for their role ----

const SessionContext = createContext(null)

export function SessionProvider({ children }) {
  const [session, setSession] = useState({ user: null, forms: {}, ready: false })

  const load = useCallback(async () => {
    if (!getToken()) {
      setSession({ user: null, forms: {}, ready: true })
      return
    }
    try {
      const [user, forms] = await Promise.all([api('/me'), api('/forms')])
      setSession({ user, forms: Object.fromEntries(forms.map((f) => [f.name, f])), ready: true })
    } catch {
      setToken(null)
      setSession({ user: null, forms: {}, ready: true })
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const login = async (email, password) => {
    const res = await api('/login', { method: 'POST', body: { email, password } })
    setToken(res.token)
    await load()
  }

  const logout = () => {
    setToken(null)
    setSession({ user: null, forms: {}, ready: true })
  }

  return <SessionContext.Provider value={{ ...session, login, logout }}>{children}</SessionContext.Provider>
}

export function useSession() {
  return useContext(SessionContext)
}
