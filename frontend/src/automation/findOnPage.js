// Finds the object a general recommendation is about on a list page.
//
// The recommendation describes the object without its id (`about`, e.g.
// { object: 'exam', period_code: 'JANUARY_2027', ... }). List pages mark each item with
// data-object and data-* attributes (data-period-code="JANUARY_2027"). An item matches when
// every attribute both sides have is equal. At least one must be compared, and exactly one
// item must match, otherwise the automator stops instead of guessing.

const toDataKey = (key) => key.replace(/_([a-z])/g, (_, c) => c.toUpperCase())

export function matchItems(items, about) {
  return items.filter((el) => {
    if (el.dataset.object !== about.object) return false
    let compared = 0
    for (const [key, value] of Object.entries(about)) {
      if (key === 'object' || value == null) continue
      const have = el.dataset[toDataKey(key)]
      if (have === undefined) continue
      if (have !== String(value)) return false
      compared += 1
    }
    return compared > 0
  })
}

export function findOnPage(about, root = document) {
  const items = [...root.querySelectorAll(`[data-object="${about.object}"]`)]
  const found = matchItems(items, about)
  if (found.length === 1) return { item: found[0] }
  return { item: null, count: found.length, seen: items.length }
}
