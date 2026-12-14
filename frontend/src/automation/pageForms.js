// Every form on the current page registers itself here.
//
// window.lmsPage = { path, forms: [{ name, title, description, mutating, inputSchema, known }] }
//
// That is what the page exposes about itself: which forms it has, what they are for and
// which fields still need a value. Inside the app each form also registers a handle the
// automator uses to show, fill and submit it.

const forms = new Map() // id -> { description, handle }
const listeners = new Set()

function publish() {
  window.lmsPage = {
    path: window.location.pathname,
    forms: [...forms.values()].map((f) => f.description),
  }
  listeners.forEach((fn) => fn())
}

export function registerForm(id, description, handle) {
  forms.set(id, { description, handle })
  publish()
}

export function unregisterForm(id) {
  forms.delete(id)
  publish()
}

export function findForm(name) {
  return [...forms.values()].find((f) => f.description.name === name) ?? null
}

// Resolves with check()'s first truthy value; rejects after `timeout` ms.
// Checks on every form change and every 100 ms, since pages also load data on their own.
export function waitFor(check, timeout = 8000) {
  return new Promise((resolve, reject) => {
    const done = (fn) => {
      clearInterval(timer)
      clearTimeout(limit)
      listeners.delete(probe)
      fn()
    }
    const probe = () => {
      const value = check()
      if (value) done(() => resolve(value))
    }
    const timer = setInterval(probe, 100)
    const limit = setTimeout(() => done(() => reject(new Error('timeout'))), timeout)
    listeners.add(probe)
    probe()
  })
}

publish()
