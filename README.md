# Agentic LMS (Project 10)

A prototype Learning Management System in which an AI agent recommends and, with the user's confirmation, executes the student's next action. The process covers a student's path through a course, from enrollment to the exam.

## Structure

- `docs/process_model.md` – process model explained (states, activities, preconditions, recommendation rule)
- `backend/process/course_lifecycle.yaml` – **the process model itself**, in a declarative form
- `backend/app/process_model.py` – process engine: loads the model, derives state from the event log, checks conditions, baseline recommendation
- `backend/app/forms.py` – **form registry**: one form description = validation + MCP tool + instructions for front-end automation
- `backend/app/codes.py` – codes the API returns instead of text (errors and recommendation reasons)
- `backend/i18n/sr.yaml` – Serbian message for every code
- `backend/app/recommendation.py` – turns the recommender's choice into a general recommendation, per course and across courses
- `backend/app/main.py` – FastAPI app (login, courses, forms, event log, recommendation)
- `backend/app/seed.py` – demo data
- `backend/evaluation/` – scenario generator, labeled dev/test sets (`data/`) and the evaluation runner
- `backend/tests/` – end-to-end flow, process model and evaluation tests
- `docs/evaluation.md` – how the dataset is built, metrics and baseline results
- `frontend/` – React front end (Vite); every form is rendered from its description, see `docs/frontend.md`
- `docs/frontend.md` – how the front end is built and what each page exposes
- `backend/semantic/` – semantic layer: ontology generated from the process model, SHACL shapes, SPARQL competency questions
- `docs/semantic.md` – the ontology, its alignment with standards, validation and reasoning
- `docs/dnevnik.md` – weekly project journal (in Serbian)

## Running

```bash
cd backend
pip install -r requirements.txt
python -m app.seed            # demo data (ana@lms.test / nastavnik@lms.test, password: test)
uvicorn app.main:app --reload # http://localhost:8000/docs
pytest

python -m evaluation.generate   # regenerate dev/test scenario sets
python -m evaluation.run        # evaluate the baseline on dev (add --dataset evaluation/data/test.jsonl for test)

python -m semantic.build        # regenerate the process ontology from the YAML
python -m semantic.validate     # check it with SHACL
python -m semantic.query        # answer the competency questions in SPARQL
```

The front end runs next to the backend, in a second terminal (needs Node.js 18 or newer):

```bash
cd frontend
npm install          # first time only
npm run dev          # http://localhost:5173
```

The front sends `/api` requests to the backend on port 8000, so start the backend first.

For PostgreSQL: `DATABASE_URL=postgresql+psycopg://user:pass@localhost/lms` (and `pip install psycopg[binary]`).

## Key endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/process` | the process model as JSON |
| `GET /api/forms` | machine-readable description of all forms (source for MCP tools) |
| `POST /api/forms/{name}` | execute a form; `actor` is `user` or `agent`; process preconditions are enforced |
| `GET /api/courses/{id}/state` | derived state of the student in a course |
| `GET /api/courses/{id}/next` | general recommendation for one course: intent, reason code, object description, exact target and pages |
| `GET /api/courses/{id}/context` | what the agent knows about the student in this course, read from the knowledge graph |
| `GET /api/next` | recommendation across all enrolled courses (`top`) and per course |
| `GET /api/events` | the user's event log |
| `GET /api/events/xapi` | the user's event log as xAPI statements |
| `GET /api/events/prov` | the user's event log as RDF (PROV-O, linked to the process ontology), Turtle |
| `GET /api/exam-periods` | exam periods and whether registration is open |
| `GET /api/messages?lang=sr` | message for every code, used by the front to show codes as text |

Errors come back as `{"detail": {"code": "DEADLINE_PASSED"}}`, with extra data where a message needs it
(e.g. `{"code": "MISSING_FIELD", "field": "course_id"}`). Recommendations carry a `reason` code.

## Next steps

1. ~~Synthetic scenario generator with labels and an evaluation harness (baseline rule as variant 0)~~ done, see `docs/evaluation.md`
2. ~~Error and reason codes instead of text~~ done
3. ~~Exam process: periods, registration, results, student data in the state~~ done
4. ~~General recommendation: intent, object description, reason code; across courses~~ done
5. ~~React front end whose pages expose their form description~~ done, see `docs/frontend.md`
6. ~~Front-end automator that visibly carries out a recommendation~~ done, see `docs/frontend.md`; event log exported as PROV-O and xAPI
7. Semantic layer: ~~process ontology from the YAML, SHACL, competency questions~~ done; knowledge graph of the data and a SPARQL tool for the agent next
8. LLM agent and MCP server
9. External sources (exam dates) and reminders
10. Evaluation runs and results
