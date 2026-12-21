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
without knowing its id. `backend/tests/test_frontend_contract.py` checks that every list page carries at least
one of the attributes the model lists under `describe`; the course list once had none, and enrolling by
description stopped with "Agent nije pronašao objekat na stranici".

## Recommendation bar

Students see the most important next step on every page (`GET /api/next`), with the course, what it is about
and the deadline. "Uradi umesto mene" hands it to the automator; "Otvori" only goes to the page. The start
page has the same two buttons for each course.

The recommendation is there at once. While the local model is still deciding, the bar shows the rule's
recommendation with "agent još razmatra…", and `useNext` (`src/hooks.js`) asks again every 4 seconds until
the agent's answer and explanation arrive.

## Automator

`src/automation/Automator.jsx` carries out a recommendation in front of the user. It is not an LLM: the
general recommendation and the page's description of its forms are enough.

1. **Open the page.** With the exact target it opens `route`. Otherwise, or when the user picks "po opisu sa
   spiska", it opens `list_route` and finds the object from `about` (`src/automation/findOnPage.js`): an item
   matches when every attribute it shares with `about` is equal (`data-period-code="JANUARY_2027"`). If no item
   or more than one item matches, it stops instead of guessing.
2. **Find the form** for the recommended activity among the forms the page registered (`pageForms.js`).
3. **Fill it visibly.** The known values (the ids from the page) are typed into highlighted read-only fields,
   so the user sees what will be sent.
4. **Ask for confirmation** if the activity changes data (`mutating`). Fields the user should fill, such as
   the solution text of an assignment, stay open; the agent never writes them. Cancelling sends nothing.
5. **Submit as the agent** (`actor: "agent"`), so the event log records who acted.

A panel in the corner lists these steps as they happen and shows the result or the error, in Serbian.
Reading actions (open an announcement, download a material) run without confirmation but just as visibly,
and the download really saves the file, as the professor described.

Each `FormView` registers a handle next to its description: `typeKnown()`, `hide()`, `submit(actor)` and
`openFields()`. The automator uses only these and the page description, so a new form works with it
without changes.

`frontend/e2e/automator_e2e.py` tests this in a real browser (Playwright): exact pages, finding by
description, one cancelled and several confirmed actions, and the event log at the end.

## Proposals from an agent outside the app

`src/components/PendingProposals.jsx` lists the actions an MCP client proposed that change data
(`GET /api/agent/pending`, checked every 10 seconds). "Izvrši" gives the proposal to the automator, which treats
it like a recommendation and submits it with the proposal's id, so the backend marks it as confirmed.
"Odbij" cancels it. `frontend/e2e/mcp_e2e.py` tests this in a browser.

## Notes

- The token is kept in `localStorage`, so a refresh does not log the user out.
- After any form succeeds, the app fires an `lms:changed` event and every page reloads its data,
  including the recommendation bar.
- Reading actions (open an announcement, download a material) are buttons, not automatic on page load,
  so that opening a page never writes to the event log by itself and the automator decides when to act.
