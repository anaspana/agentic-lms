// Every form on the current page registers its machine-readable description here.
//
// window.lmsPage = { path, forms: [{ name, title, description, mutating, inputSchema, known }] }
//
// This is what the page exposes about itself: which forms it has, what they are for and
// which fields still need a value. The automator will read it to decide what to fill in,
// instead of guessing from the HTML.

const forms = new Map()

function publish() {
  window.lmsPage = { path: window.location.pathname, forms: [...forms.values()] }
}

export function registerForm(id, description) {
  forms.set(id, description)
  publish()
}

export function unregisterForm(id) {
  forms.delete(id)
  publish()
}

publish()
