# Architecture

One system, built for two courses: the agentic LMS (Savremene obrazovne tehnologije i standardi) and its
semantic layer (Semantic Web). The semantic layer is not a separate part: it is how the agent sees the LMS.

## Layers

| Layer | What it does | Code |
|---|---|---|
| Process model | activities, preconditions, recommendation order, as data | `backend/process/course_lifecycle.yaml`, `backend/app/process_model.py` |
| Forms | every action, for users and the agent, through one entry point that enforces the process and writes the event log | `backend/app/forms.py` |
| Ontology | the process model as OWL, generated from the YAML, aligned with schema.org, PROV-O, SKOS, xAPI; checked with SHACL | `backend/semantic/ontology`, `backend/semantic/build.py`, `backend/semantic/shapes` |
| Knowledge graph | ontology + course data + the student's history (PROV-O), expanded by an OWL RL reasoner | `backend/semantic/graph.py` |
| Agent | an LLM that picks the next step from the actions the process allows, given the context read from the graph with SPARQL | `backend/agent/`, `backend/semantic/context.py` |
| Recommendation | turns the choice into a general recommendation (intent, object description, pages, deadline, explanation) | `backend/app/recommendation.py` |
| Front end and automator | pages built from form descriptions; the automator carries a recommendation out visibly, asking before anything that changes data | `frontend/src` |
| Event log out | every action as PROV-O (with delegation when the agent acted) and as xAPI | `backend/semantic/events.py` |

## One recommendation, end to end

1. The student opens the app. The front asks `GET /api/next`.
2. For each enrolled course the backend builds the **knowledge graph** of the student in that course and runs
   the reasoner. An assignment that needs lesson 5 now also needs every lesson 5 builds on.
3. **SPARQL queries** read the agent's context from the graph: announcements with text and when they were read,
   lessons with when they were downloaded and what they build on, assignments with deadlines and the lessons
   they need, exams with registration windows; and, from the process ontology, the recommendation order.
4. The **process engine** lists the candidates: every action the process model allows right now.
5. The **agent** (a language model) picks one candidate, or none, and explains why in one or two Serbian
   sentences. If the model fails or answers with something that is not a candidate, the rule from the process
   model answers instead. The agent can never recommend something the process forbids.
6. The backend turns the choice into a **general recommendation**: what to do, the object described in words a
   person recognises (the January period, lesson 4), the exact page, the list page, the deadline.
7. The front shows it. On "Uradi umesto mene" the **automator** opens the page (or finds the object on the list
   page by its description), fills the form visibly, asks for confirmation if the action changes data, and
   submits it as the agent.
8. The action goes through the same form entry point as a user's, so the process rules apply, and it is
   written to the **event log** with `actor: agent`. In PROV-O this is an `lms:Event` performed by the agent
   with a `prov:Delegation` from the student; SHACL checks that the agent never acts without one.

Without a configured model the backend skips steps 2 to 5 and the rule from the process model recommends,
so the app works without any language model.

## Why the semantic layer is in the middle

- **Relations the database does not spell out.** The data says the assignment needs lesson 3 and lesson 3 builds
  on lesson 2. Only the reasoner turns that into "the assignment needs lesson 2", which is what the agent needs
  to recommend the right lesson to a student who skipped one.
- **One description of the process** serves the backend (which enforces it), the agent (which reads it from the
  ontology), SHACL (which checks it) and anyone querying it with SPARQL.
- **Transparency in a standard.** What the agent did on a student's behalf is recorded with W3C PROV and can be
  sent to any Learning Record Store as xAPI.
- **Checked twice.** Where the student is in the process is computed both in SQL (backend) and in SPARQL (graph);
  a test requires the same answer in every evaluation scenario.

## How its contribution is measured

A core component cannot be switched off in the running system, so its contribution is measured with an
ablation study: in the evaluation only, the same agent, with the same guidelines and the same candidates, is
also given a flat context read straight from the database, without the ontology, the relations and the
inferences. The difference in accuracy is what the semantic layer adds. See `docs/evaluation.md`.

## Further reading

- `docs/process_model.md`: the process model, codes, exams, general recommendations
- `docs/semantic.md`: the ontology, alignment with standards, SHACL, competency questions, reasoning, the graph
- `docs/evaluation.md`: scenarios, variants, metrics, results
- `docs/frontend.md`: pages, forms from descriptions, the automator
