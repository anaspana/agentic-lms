# Evaluation dataset and baseline

The evaluation answers one question: **does the system recommend the action that should be recommended?**
For that it needs a labeled dataset. A real one cannot be collected at this scale, so it is generated.

## What a scenario is

One scenario is a small course and one student in it, frozen at a moment in time:

- **items**: lessons, announcements (with text), assignments (with a description and a deadline), grades
- **history**: what the student has done so far (enroll, read, download, submit)
- **label**: the action that should be recommended now, e.g. `download_material` on lesson 4, or nothing
- **acceptable**: other answers that also count as correct (empty in the current set)
- **rationale**: why the label is right, in one sentence

Times are in hours relative to "now". When a scenario is evaluated it is loaded into a fresh in-memory
database (`evaluation/loader.py`) and the recommender is asked for the next action.

Example (shortened):

```json
{"template": "new_lesson_after_last", "category": "structural",
 "items": [{"key": "L3", "type": "material", "lesson_no": 3, "posted_h": -300},
           {"key": "L4", "type": "material", "lesson_no": 4, "posted_h": -40}],
 "history": [{"activity": "enroll_course", "object": "course", "at_h": -800},
             {"activity": "download_material", "object": "L3", "at_h": -290}],
 "label": {"activity": "download_material", "object": "L4"}}
```

## Where labels come from

Labels are **not** produced by running the baseline rule. Each template is written with an intent
("the deadline is within a day and the assignment only needs lessons the student already has"), and the
label follows from that intent. If labels came from the rule, the evaluation would only measure how well
an agent copies the rule.

Templates fall into three categories:

| Category | Meaning | Baseline should |
|---|---|---|
| structural | the answer follows from the structure of the course state alone | get it right |
| content | the answer depends on what a text says or on how close a deadline is | get it wrong |
| control | looks like a content case, but the structural answer is the right one | get it right |

Control cases matter: without them an agent could score well on content cases just by always
deviating from the obvious answer.

## Templates

| Template | Category | Correct recommendation |
|---|---|---|
| `not_enrolled` | structural | enroll in the course |
| `new_announcement` | structural | read the new announcement |
| `new_lesson_after_last` | structural | download the newly posted lesson (the professor's example) |
| `several_pending` | structural | download the earliest pending lesson |
| `skipped_lesson` | structural | go back to the skipped lesson |
| `open_assignment` | structural | submit the assignment (deadline several days away, nothing else pending) |
| `new_grade` | structural | view the new grade |
| `expired_assignment` | structural | never the expired assignment; view a grade if there is one, otherwise nothing |
| `idle` | structural | nothing |
| `urgent_deadline_vs_material` | content | submit, because the deadline is within a day and the new lesson is not needed for it |
| `urgent_deadline_vs_minor_announcement` | content | submit, because the unread announcement is unrelated to the urgent assignment |
| `corrected_lesson` | content | download the lesson again, because an announcement the student read says it was corrected |
| `assignment_needs_lesson` | content | download the lesson the urgent assignment depends on, not the earliest pending one |
| `urgent_deadline_relevant_announcement` | control | read the announcement first, because it changes how the urgent assignment is submitted |
| `corrected_lesson_already_redownloaded` | control | whatever comes next, the corrected lesson was already downloaded again |
| `exam_registration_open` | structural | register for the exam, everything else is done |
| `exam_result_posted` | structural | view the exam result |
| `failed_exam_next_period` | structural | failed in January, register for February |
| `passed_course` | structural | nothing, the course is passed even though another period is open |
| `registration_closing_vs_material` | content | register, because registration closes within a day and the new lesson can wait |
| `registration_far_vs_material` | control | download the new lesson, registration is open for several more days |

The six exam templates were added with the exam process. They come last in the generator, so the
first 60 scenarios of each set are exactly the ones from before.

"Urgent" means the deadline is less than 24 hours away.

## Dev and test sets

| Set | File | Scenarios | Use |
|---|---|---|---|
| dev | `backend/evaluation/data/dev.jsonl` | 84 (4 per template) | building and tuning the agent |
| test | `backend/evaluation/data/test.jsonl` | 84 (4 per template) | final numbers only |

The sets use different random seeds and, for every text (announcements, assignment descriptions),
**different wording**. An agent tuned on dev therefore meets phrasings in test it has never seen.

Regenerate with `python -m evaluation.generate`. A test checks that the committed files are exactly
what the generator produces, so the data cannot drift from the code.

## Metrics

- **accuracy**: activity and object both match the label (or an acceptable answer)
- **activity accuracy**: only the activity matches (e.g. "download a lesson", but the wrong lesson)
- **invalid**: recommendations that the process model would reject (e.g. submitting after the deadline)

Results are reported overall, per category and per template.

## Baseline results (variant 0)

```
python -m evaluation.run --dataset evaluation/data/test.jsonl
```

| | n | accuracy | activity accuracy | invalid |
|---|---|---|---|---|
| overall | 84 | 0.76 | 0.81 | 0 |
| structural | 52 | 1.00 | 1.00 | 0 |
| content | 20 | 0.00 | 0.20 | 0 |
| control | 12 | 1.00 | 1.00 | 0 |

Dev gives the same numbers. The rule is perfect where only structure matters and fails every case where
text or urgency matters. Its 0.20 activity accuracy on content cases comes from `assignment_needs_lesson`:
it does recommend a download, but of the wrong lesson. This gap is what the LLM agent variants have to close,
without losing the structural and control cases.

## Known limitations

- Labels follow from template intent and have not been checked by a second person yet. Planned: manually
  label a sample of scenarios and compare with the generated labels.
- The 24-hour urgency threshold is a design choice, stated in each rationale.
- One student and one course per scenario. The API now also recommends across all of a student's courses
  (`GET /api/next`), but the dataset does not test that yet.
- A test checks that every labelled object can be found from its description alone (`about` in the
  recommendation), which is what a general recommendation relies on. The automator that actually does the
  finding is not evaluated yet.
- Which lessons an assignment needs is only written in its description text. A structured version of that
  relation is planned for the ontology, which makes it possible to measure what the knowledge graph adds.
