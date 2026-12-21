// What an object is, in words a person recognises (lesson title, exam period...).
export function aboutText(about) {
  // a course is already named next to it (course_title), so it is not repeated
  if (!about || about.object === 'course') return ''
  return about.title ?? about.period_name ?? ''
}
