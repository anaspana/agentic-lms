# Front end

React (Vite) app in `frontend/`. It has no business logic of its own: what a form contains, whether an
action is allowed and what to recommend all come from the backend.

## Pages

The routes are the ones the backend names, so a recommendation's `route` and `list_route` open real pages.

| Route | Page | Form on it |
|---|---|---|
| `/` | next step in each enrolled course (`GET /api/next`) | |
| `/courses` | all courses (list page for courses) | |
| `/courses/:courseId` | course overview, or enrollment if not enrolled | `enroll_course` |
| `/courses/:courseId/announcements` | list page | |
| `/courses/:courseId/announcements/:announcementId` | one announcement | `read_announcement` |
| `/courses/:courseId/materials` | list page | |
| `/courses/:courseId/materials/:materialId` | one material, downloads a file | `download_material` |
| `/courses/:courseId/assignments` | list page | |
| `/courses/:courseId/assignments/:assignmentId` | one assignment | `submit_assignment` |
| `/courses/:courseId/assignments/:assignmentId/grade` | assignment grade | `view_grade` |
| `/courses/:courseId/exams` | list page | |
| `/courses/:courseId/exams/:examId` | one exam | `register_exam` or `cancel_exam_registration` |
| `/courses/:courseId/exams/:examId/result` | exam result | `view_exam_result` |
| `/teach/:courseId/:what/new` | teacher forms | `post_announcement`, `post_material`, `post_grade`, `schedule_exam`, `post_exam_result` |

Form routes are defined in `backend/app/forms.py`, list pages in the process model (`objects.<name>.list_page`).
`frontend/src/App.jsx` has to follow both.

## Forms are rendered from their description

`src/components/FormView.jsx` takes a form name and the values the page already knows (usually ids from
the URL). It reads the form's description from `GET /api/forms` and renders an input for every other field:
a number for `integer`, a date picker for `date-time`, a text area for long text, a text box otherwise.
On submit it calls `POST /api/forms/{name}`; the backend checks the process rules, and an error comes
back as a code that is shown in Serbian through `GET /api/messages`.

So a new form in the backend needs no new form code in the front, only a page (route) that shows it.
The teacher pages show this best: `post_material` has three inputs and `schedule_exam` a date picker, and
none of them is written by hand.

## What a page exposes for automation

Each `FormView` registers its description in `window.lmsPage` while it is on screen:

```js
window.lmsPage = {
  path: "/courses/1/materials/2",
  forms: [{ name: "download_material", title: "Preuzimanje materijala", mutating: false,
            inputSchema: { ... }, known: { material_id: 2 } }]
}
```

This is the page's machine-readable description of its purpose and fields, as the project task asks for.
The automator will read it to see which form on the page matches a recommendation and which fields it still
has to fill.

List pages mark every item with `data-object`, `data-id` and the attributes the model uses to describe it
(e.g. `data-period-code="JANUARY_2027"` on an exam), so a general recommendation can be matched to an item
without knowing its id.

## Recommendation bar

Students see the most important next step on every page (`GET /api/next`), with the course, what it is about
and the deadline. "Otvori" goes to the recommended page. For now the student carries the action out; the
automator will do it visibly on their behalf.

## Notes

- The token is kept in `localStorage`, so a refresh does not log the user out.
- After any form succeeds, the app fires an `lms:changed` event and every page reloads its data,
  including the recommendation bar.
- Reading actions (open an announcement, download a material) are buttons, not automatic on page load,
  so that opening a page never writes to the event log by itself and the automator decides when to act.
