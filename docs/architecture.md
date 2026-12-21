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
| MCP server | the user's forms as MCP tools for any MCP client, built from the form descriptions; changes wait for the user's confirmation in the app | `backend/agent/mcp_server.py`, `backend/app/agent_routes.py` |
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
   Times in the prompt are relative and rounded ("in 7 days", "5 hours ago"), so the prompt stays the same
   until something really changes and the cached answer is reused.
   In the app the agent never makes a page wait for the model: if the model has not yet answered for this
   situation, the rule's recommendation is shown at once, marked `agent_pending`, while a background thread
   asks the model; the page asks again every few seconds and then shows the agent's choice
   (`LiveAgent` in `backend/agent/agent.py`). The evaluation uses the agent that waits.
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

## An agent outside the app (MCP)

`backend/agent/mcp_server.py` is an MCP server logged in as one user. Its tools are the user's forms: name,
purpose and input schema come from `GET /api/forms`, so a new form is a new tool without touching the server.
Three read tools give the agent the recommended next step and the knowledge graph's view of a course.

Every tool call goes to `POST /api/agent/actions`, where the process rules are checked first:

- an action that only reads runs at once, as the agent, and is logged with `actor: agent`
- an action that changes data becomes a **pending proposal** (`pending_actions`). The user sees it in the app
  with the agent's explanation. "Izvrši" hands it to the automator, which opens the page, fills the form
  visibly and asks for confirmation; only the confirmed submission runs it, once, and only if it is exactly
  the proposed action. "Odbij" drops it.

So an agent anywhere can act in the LMS, and the user still sees and approves every change, in the same way
as for the app's own recommendations. A user can be logged in from the app and from an MCP client at the same
time (`sessions`).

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
