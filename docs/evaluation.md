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
| relational | the answer follows from relations between items (a lesson builds on another, an assignment needs a lesson) | get it wrong |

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

| `needed_lesson_through_prerequisite` | relational | download the lesson the urgent assignment needs only through another lesson (the text names a lesson the student has; that lesson builds on one they skipped) |
| `prerequisites_in_place` | relational | submit, because everything the assignment needs, directly and through other lessons, is downloaded; a skipped lesson is unrelated |

The six exam templates were added with the exam process and the two relational ones with the agent. New
templates come last in the generator, so earlier scenarios keep their content and labels. Scenarios can also
carry relations: `requires` on a lesson (it builds on another) and `needs` on an assignment (the structured
version of what its description says).

"Urgent" means the deadline is less than 24 hours away.

## Dev and test sets

| Set | File | Scenarios | Use |
|---|---|---|---|
| dev | `backend/evaluation/data/dev.jsonl` | 92 (4 per template) | building and tuning the agent |
| test | `backend/evaluation/data/test.jsonl` | 92 (4 per template) | final numbers only |

The sets use different random seeds and, for every text (announcements, assignment descriptions),
**different wording**. An agent tuned on dev therefore meets phrasings in test it has never seen.

Regenerate with `python -m evaluation.generate`. A test checks that the committed files are exactly
what the generator produces, so the data cannot drift from the code.

## Metrics

- **accuracy**: activity and object both match the label (or an acceptable answer)
- **activity accuracy**: only the activity matches (e.g. "download a lesson", but the wrong lesson)
- **invalid**: recommendations that the process model would reject (e.g. submitting after the deadline)

Results are reported overall, per category and per template.

## Variants

| Variant | Name | What decides |
|---|---|---|
| 0 | `baseline` | the rule order from the process model |
| 0b | `baseline-deadline` | the same, but anything due within 24 hours first |
| ablation | `agent-flat` | the LLM agent with a flat context from the database: items, texts and history, no relations, no inferences, no process description |
| full system | `agent-graph` | the same agent with the context read from the knowledge graph: relations, what the reasoner infers, and the process description from the ontology |

Both agent variants get the same guidelines and the same candidates (the actions the process model allows),
so the only difference is the context. This is an ablation study: the semantic layer is part of the system and
cannot be turned off in the app, but in the experiment the same agent is run without it to measure what it adds.

```bash
cd backend
python -m evaluation.run --recommender baseline --dataset evaluation/data/test.jsonl
python -m evaluation.run --recommender baseline-deadline --dataset evaluation/data/test.jsonl
python -m evaluation.run --recommender agent-graph --limit 1                       # a quick check: 1 per template
python -m evaluation.run --recommender agent-graph --dataset evaluation/data/test.jsonl --out results/graph.json
python -m evaluation.run --recommender agent-flat  --dataset evaluation/data/test.jsonl --out results/flat.json
```

The agents use the model set in `backend/.env` (see `backend/.env.example`). Every answer is cached in
`backend/llm_cache.sqlite`, so an interrupted run continues where it stopped and a finished one can be repeated
for free. This works because times in the prompt are relative to now ("in 7 days"), like the times in the
scenarios; with absolute times every run was a new prompt. `--repeats k` asks every scenario k times with different seeds and adds **pass^k** (the share of
scenarios answered correctly every time) to the report; use it with `LLM_TEMPERATURE` above 0.

Besides accuracy the report counts **fallbacks**: answers the agent could not give (model error, or a choice
that is not a candidate) where the rule answered instead.

## Results of the rules (test set)

| | n | baseline | baseline-deadline |
|---|---|---|---|
| overall | 92 | 0.70 | 0.83 |
| structural | 52 | 1.00 | 1.00 |
| content | 20 | 0.00 | 0.60 |
| control | 12 | 1.00 | 0.67 |
| relational | 8 | 0.00 | 0.50 |

Dev gives the same numbers. A deadline check alone gets the urgent cases right, so content accuracy rises from
0 to 0.60, but it loses a control case: when an unread announcement changes how the urgent assignment is
submitted, reading it comes first, and only reading the text shows that. Neither rule finds a lesson that is
needed only through another lesson (`needed_lesson_through_prerequisite`).

## Results of the agent

Full runs on the test set are still to come. The tables go here, per model: accuracy per category for
`agent-graph` and `agent-flat`, fallbacks, and pass^k.

**First check** (dev set, one scenario per template, `agent-graph`, Gemma 4 E4B through Ollama on a laptop
CPU, thinking on, before the prompt was compacted):

| | n | accuracy | fallbacks | invalid |
|---|---|---|---|---|
| overall | 23 | 0.87 | 0 | 0 |
| structural | 13 | 0.92 | 0 | 0 |
| content | 5 | 0.80 | 0 | 0 |
| control | 3 | 0.67 | 0 | 0 |
| relational | 2 | 1.00 | 0 | 0 |

The model always answered in the required form and never picked an action the process forbids. It solved both
relational scenarios, which neither rule solves, and missed `idle`, `corrected_lesson` and
`registration_far_vs_material`. One scenario per template is too few to draw conclusions; it shows the setup
works end to end. One answer took about 160 seconds, mostly because the model reasons at length before
answering.

**Thinking on and off** (same set, same model, compact prompt with relative times, only `LLM_THINK` changed):

| | thinking off | thinking on |
|---|---|---|
| overall | 0.70 | 0.96 |
| structural (13) | 0.77 | 1.00 |
| content (5) | 0.40 | 0.80 |
| control (3) | 1.00 | 1.00 |
| relational (2) | 0.50 | 1.00 |
| time per answer | about 30 s | about 100 to 350 s |

Without thinking the model misses exactly the scenarios where two facts have to be put together (a near deadline
and a lesson the assignment needs, a closing registration and a new lesson), and some explanations contradict
themselves ("all lessons are downloaded, so download lesson 4"). With thinking only `corrected_lesson` is
missed: the model does not act on the announcement that lesson 1 was corrected. One scenario was counted invalid
although the answer was right: the laptop slept during the run (one answer "took" 20 hours), and by the time
the answer was checked the registration window in the scenario had closed. So the choice is between accuracy
and time. In the app the time matters less, because the agent decides in the background and the rule's
recommendation is shown meanwhile, so thinking can stay on there.

What to look for:
- `agent-graph` against `agent-flat` on **relational** scenarios: what the knowledge graph adds
- both agents against `baseline-deadline` on **content** scenarios: what reading the text adds
- **structural** and **control**: the agent must not lose what the rules already get right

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
