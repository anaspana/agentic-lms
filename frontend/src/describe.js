// What an object is, in words a person recognises (lesson title, exam period...).
export function aboutText(about) {
  if (!about) return ''
  return about.title ?? about.period_name ?? ''
}
