// Thin wrapper around the backend API. Every error comes back as a code (see backend/app/codes.py).

const TOKEN_KEY = 'lms.token'

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    // private mode or blocked storage: the user just has to log in again
  }
}

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail.code)
    this.status = status
    this.detail = detail
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(`/api${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    // FastAPI's own validation errors come as a list, everything else as {code, ...}
    const detail = data?.detail && !Array.isArray(data.detail) ? data.detail : { code: 'INVALID_REQUEST' }
    throw new ApiError(res.status, detail)
  }
  return data
}

// pendingId: this submission confirms an agent's proposal (see backend/app/agent_routes.py)
export function submitForm(name, params, actor = 'user', pendingId = null) {
  const body = { params, actor }
  if (pendingId != null) body.pending_id = pendingId
  return api(`/forms/${name}`, { method: 'POST', body })
}

// Tells pages and the recommendation bar that data changed and they should reload.
export function notifyChanged() {
  window.dispatchEvent(new Event('lms:changed'))
}

// Backend times are UTC without a zone marker.
export function formatDate(iso) {
  if (!iso) return ''
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`)
  return d.toLocaleString('sr-Latn-RS', { dateStyle: 'medium', timeStyle: 'short' })
}
