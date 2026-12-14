# Process model: a student's lifecycle in a course

The process covers a student's whole path through a course: enrollment, announcements, lesson
materials, assignments and grades, and the exam (registration in an exam period, result, passing).

The process is a state machine over (a) the course state and (b) the student's action history (event log).
A student does not move through a linear flow but through an **event loop**: the teacher publishes,
the student reacts. For that reason "where the student is" is not stored as a single variable;
it is **derived** from the event log plus the current state of the course.

## Where the model lives

The authoritative model is [`backend/process/course_lifecycle.yaml`](../backend/process/course_lifecycle.yaml).
The tables below are a readable summary of it. If they ever disagree, the YAML file wins.

The model is split into two layers:

- **The YAML file** says *what* the process is: activities, who performs them, whether they change state,
  which conditions must hold and in what order, and the priority of recommendations.
- **The condition library** (`CONDITIONS` in `backend/app/process_model.py`) says *how* each condition is
  checked against the database. Each condition is a single yes/no question, such as "is the student enrolled".

A new activity that reuses existing conditions only needs a YAML entry and a form. A completely new kind of
check needs one new function in the library. The backend validates the model at startup and refuses to run
if it refers to a condition, object or state that does not exist.

The model is also served as JSON at `GET /api/process`, so the agent can read the same description the
backend enforces.

## Codes instead of text

The model contains no sentences for the user. Every failed condition has an `error` code and every
recommendation rule a `reason` code, for example:

```yaml
deadline_open:
  description: The assignment deadline has not passed.
  error: DEADLINE_PASSED
```

The API returns only the code (`{"detail": {"code": "DEADLINE_PASSED"}}`, `"reason": "NEW_MATERIAL"`).
The text for each code is in `backend/i18n/<lang>.yaml` and is served at `GET /api/messages?lang=sr`.
This keeps the model independent of language, and lets the agent and the evaluation compare codes
instead of sentences. At startup the backend checks that every code has the form `UPPER_SNAKE_CASE`
and has a message in every language file.

| Condition | Error code |
|---|---|
| `course_exists` | `COURSE_NOT_FOUND` |
| `object_exists` | `OBJECT_NOT_FOUND` |
| `enrolled` | `NOT_ENROLLED` |
| `not_enrolled` | `ALREADY_ENROLLED` |
| `deadline_open` | `DEADLINE_PASSED` |
| `not_submitted` | `ALREADY_SUBMITTED` |
| `grade_exists` | `GRADE_NOT_POSTED` |
| `is_course_teacher` | `NOT_COURSE_TEACHER` |
| `assignment_in_course` | `ASSIGNMENT_NOT_IN_COURSE` |
| `student_submitted` | `NOT_SUBMITTED_BY_STUDENT` |
| `registration_open` | `REGISTRATION_CLOSED` |
| `not_registered` | `ALREADY_REGISTERED` |
| `registered` | `NOT_REGISTERED` |
| `not_passed` | `ALREADY_PASSED` |
| `prerequisites_met` | `PREREQUISITES_NOT_MET` |
| `result_exists` | `RESULT_NOT_POSTED` |
| `period_exists` | `PERIOD_NOT_FOUND` |
| `no_exam_in_period` | `EXAM_ALREADY_SCHEDULED` |
| `exam_in_course` | `EXAM_NOT_IN_COURSE` |
| `student_registered` | `STUDENT_NOT_REGISTERED` |
| `grade_in_range` | `INVALID_GRADE` |

Codes the application raises itself (not logged in, unknown form, missing field...) are listed in
`backend/app/codes.py`.

## Activities (actions)

| Activity             | Actor   | Changes state | Preconditions (in order)                                         |
|----------------------|---------|---------------|------------------------------------------------------------------|
| `enroll_course`      | student | yes           | course_exists, not_enrolled                                      |
| `read_announcement`  | student | no            | object_exists, enrolled                                          |
| `download_material`  | student | no            | object_exists, enrolled                                          |
| `submit_assignment`  | student | yes           | object_exists, enrolled, deadline_open, not_submitted            |
| `view_grade`         | student | no            | object_exists, enrolled, grade_exists                            |
| `post_announcement`  | teacher | yes           | course_exists, is_course_teacher                                 |
| `post_material`      | teacher | yes           | course_exists, is_course_teacher                                 |
| `post_grade`         | teacher | yes           | course_exists, is_course_teacher, assignment_in_course, student_submitted |
| `register_exam`      | student | yes           | object_exists, enrolled, registration_open, not_registered, not_passed, prerequisites_met |
| `cancel_exam_registration` | student | yes     | object_exists, enrolled, registered, registration_open           |
| `view_exam_result`   | student | no            | object_exists, enrolled, result_exists                           |
| `schedule_exam`      | teacher | yes           | course_exists, is_course_teacher, period_exists, no_exam_in_period |
| `post_exam_result`   | teacher | yes           | course_exists, is_course_teacher, exam_in_course, student_registered, grade_in_range |

"Changes state = yes" means the agent asks for the user's confirmation before executing.
Read-only actions (navigation, reading, downloading) are executed by the agent without confirmation, but visibly.

## Student state in a course (derived)

- `enrolled`: the student has enrolled in the course
- `unread_announcements`: announcements that are posted but have no `read_announcement` event
- `pending_materials`: published materials with no `download_material` event (ordered by lesson number)
- `open_assignments`: assignments with a future deadline and no submission
- `unviewed_grades`: grades that are posted but have no `view_grade` event
- `passed`, `final_grade`: whether the student has a passing exam result (6 or more) and the best one
- `open_exam_registrations`: exams whose registration is open now and the student may register for
  (not registered, no result, course not passed, pre-exam obligations done), closing first
- `registered_exams`: exams the student is registered for and has no result yet
- `unviewed_exam_results`: exam results that are posted but have no `view_exam_result` event

## General recommendation

The recommender picks an activity and an object. What the front receives is more general, so an automator
can carry it out even without exact ids:

```json
{
  "course_id": 1, "course_title": "Savremene obrazovne tehnologije i standardi",
  "intent": "register_exam",
  "reason": "EXAM_REGISTRATION_OPEN",
  "mutating": true,
  "about": {"object": "exam", "period_code": "JANUARY_2027", "period_name": "Januarski rok 2027",
            "exam_at": "2027-01-19T10:00:00", "period_registration_closes": "2026-12-12T22:00:00"},
  "target": {"exam_id": 1},
  "route": "/courses/1/exams/1",
  "list_route": "/courses/1/exams",
  "deadline": "2026-12-12T22:00:00"
}
```

- `about` describes the object by what a person would recognise (the January period, lesson 4). Which
  attributes go in is set per object in the model (`objects.<name>.describe`).
- `target` and `route` are the exact form parameters and page, when they are known.
- `list_route` is the page that lists objects of that kind. An automator that has only `about` opens it
  and finds the matching object there.
- `deadline` comes from the object's `deadline` attribute in the model, if it has one.

`GET /api/courses/{id}/next` returns this for one course. `GET /api/next` returns one for each enrolled course
and picks the most important (`top`): the earliest rule in the model's order, then the nearest deadline.

## Exams

Exam periods (`exam_periods`) are faculty-wide, e.g. the January period, each with a registration window.
A course schedules one exam per period (`exams`). A student registers while the window is open and may
cancel until it closes; cancelling deletes the registration, and the event log keeps both actions.
The teacher posts a final grade from 5 to 10 for each registered student; 5 means not passed, and a student
who has not passed can register again in the next period.

The pre-exam obligation is, for now, that every assignment of the course is submitted
(`prerequisites_met`). It is one condition in the model, so a different rule (for example minimum points)
replaces one function in the condition library and nothing else.

## Recommendation rule (reference / "baseline" implementation)

Priority order from the `recommendation` section of the model, the first rule that applies wins:

1. not enrolled → `enroll_course`
2. unread announcement → `read_announcement` (oldest first)
3. material not downloaded → `download_material` (lowest lesson number)
4. open assignment → `submit_assignment` (nearest deadline)
5. open exam registration → `register_exam` (registration closing first)
6. unviewed grade → `view_grade`
7. unviewed exam result → `view_exam_result`
8. nothing to do → no recommendation (`idle`)

Changing the order in the YAML file changes the recommendation without touching the code.

This rule is the **reference for testing and for variant 0** in the evaluation. The labels in the synthetic
dataset are not derived from it alone (for example, an announcement that asks students to download a
corrected lesson again, or a deadline that was moved), so that the evaluation does not simply measure a
copy of the rule.

## Example from the professor's feedback

The student has downloaded the material for lesson 3, then the teacher publishes lesson 4 → state:
`pending_materials = [lesson 4]` → recommendation `download_material(lesson 4)`; the front end opens
the page of material 4 and automatically starts the download.
