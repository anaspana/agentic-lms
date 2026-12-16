# Semantic layer

The semantic layer gives the LMS a formal, standards-based description of its process, so that the agent
and other tools can ask questions about it instead of reading code. It is the practical part of the project
for the Semantic Web course, built on the same software as the SOTIS project.

The semantic layer is how the agent sees the LMS, not an add-on next to it. When the agent has to recommend
something to a student, the backend builds a knowledge graph of that student in that course (the ontology,
the course data, the student's history as PROV-O), lets a reasoner add what follows, and reads the agent's
context out of it with SPARQL. There is no switch to run the system without it.

Its contribution is measured the way a core component's is in research, with an ablation study: in the
evaluation only, the same agent is also given a flat context from the database, without the ontology, the
relations and the inferences, and the difference in recommendation accuracy is attributed to the semantic layer.

## Files

| File | What it is | Written by |
|---|---|---|
| `backend/semantic/ontology/lms-core.ttl` | core vocabulary: classes and properties, aligned with schema.org, PROV-O, SKOS | hand |
| `backend/semantic/ontology/lms-process.ttl` | the course lifecycle process as an ontology | generated |
| `backend/semantic/mappings.yaml` | object types and roles to classes, activities to xAPI verbs | hand |
| `backend/semantic/build.py` | generator: process model YAML to `lms-process.ttl` | |
| `backend/semantic/shapes/lms-shapes.ttl` | SHACL shapes: what a well-formed process must contain | hand |
| `backend/semantic/validate.py` | runs the shapes | |
| `backend/semantic/queries/*.rq` | competency questions in SPARQL | hand |
| `backend/semantic/query.py` | runs them and prints the answers | |
| `backend/semantic/events.py` | the event log as PROV-O and as xAPI statements | |
| `backend/semantic/graph.py` | the knowledge graph of one student in one course, with OWL RL reasoning | |
| `backend/semantic/context.py` | the agent's context, read from the knowledge graph with SPARQL | |
| `backend/semantic/queries/context/*.rq` | the SPARQL queries that build that context | hand |
| `backend/semantic/ontology/catalog-v001.xml` | lets Protégé find the core ontology offline | |

```bash
cd backend
python -m semantic.build      # regenerate lms-process.ttl from the YAML
python -m semantic.validate   # SHACL check
python -m semantic.query      # answer all competency questions (or: python -m semantic.query cq2)

# with the event log from the database (after using the app or the automator)
python -m semantic.validate --events
python -m semantic.query --events cq8
```

## Why the ontology is generated from the YAML

The process model (`backend/process/course_lifecycle.yaml`) is what the backend executes. If the ontology were
written by hand next to it, the two would drift apart. So the YAML stays the single source of truth and the
ontology is generated from it; a test fails if the committed `lms-process.ttl` is not exactly what the
generator produces. What the YAML does not know (which schema.org class an object is, which xAPI verb an
activity is reported with) lives in `mappings.yaml`, so the process model stays free of semantic detail.

This was agreed with the course assistant.

## Design

The ontology has two layers.

**Core (`lms-core.ttl`)**, written by hand, defines the vocabulary:

- process vocabulary: `lms:ProcessModel`, `lms:ActivityType`, `lms:Condition`, `lms:Requirement`,
  `lms:StateVariable`, `lms:RecommendationRule`, `lms:Code` (with `lms:ErrorCode` and `lms:ReasonCode`)
- domain vocabulary: `lms:Student`, `lms:Teacher`, `lms:AIAgent`, `lms:Course`, `lms:Announcement`,
  `lms:LearningMaterial`, `lms:Assignment`, `lms:Exam`, `lms:ExamPeriod`, `lms:Event`

**Process (`lms-process.ttl`)**, generated, describes the concrete process as individuals: 13 activity types,
21 conditions, 10 state variables, 7 recommendation rules and every code with its Serbian message.

How the YAML maps to the ontology:

| In the YAML | In the ontology |
|---|---|
| `activities.register_exam` | `p:register_exam a lms:ActivityType` |
| `actor: student` | `lms:performedByRole lms:Student` |
| `object: exam` | `lms:actsOn lms:Exam` |
| `mutating: true` | `lms:changesState true` |
| `requires: [object_exists, enrolled, ...]` | one `lms:Requirement` per item, with `lms:order` 1, 2, ... and `lms:requiresCondition` |
| `conditions.deadline_open.error: DEADLINE_PASSED` | `p:cond_deadline_open lms:errorCode p:code_DEADLINE_PASSED` |
| a code and its text in `i18n/sr.yaml` | `skos:Concept` with `skos:notation "DEADLINE_PASSED"` and `skos:prefLabel "..."@sr` |
| `recommendation` list | `lms:RecommendationRule` with `lms:priority`, `lms:recommends`, `lms:pickFrom` or `lms:unless`, `lms:reason` |
| `objects.exam.describe`, `list_page`, `param` | `lms:describedBy`, `lms:listPage`, `lms:formParameter` on the class `lms:Exam` |

Design decisions:

- **Activity types are individuals, not classes.** Each log event (part 2) will be an `lms:Event` linked to its
  type with `lms:ofActivityType`. This keeps the ontology in OWL 2 DL and lets properties like
  `lms:changesState` describe the activity type directly.
- **Requirements are nodes with an order**, not a plain list, because the order of checks matters (the first
  failing condition is reported) and a numbered node is easy to query in SPARQL.
- **`lms:performedByRole` and `lms:actsOn` point to classes.** OWL 2 allows this through punning: the same IRI
  is a class and, here, an individual.
- **Codes are a SKOS concept scheme.** The Serbian messages become language-tagged labels, so adding English is
  only adding `@en` labels.

## Alignment with standards

| Standard | Used for |
|---|---|
| schema.org | `lms:Course` ⊑ `schema:Course`, `lms:LearningMaterial` and `lms:Assignment` ⊑ `schema:LearningResource`, `lms:Exam` ⊑ `schema:EducationEvent`, `lms:Person` ⊑ `schema:Person`, `lms:taughtBy` ⊑ `schema:instructor` |
| PROV-O (W3C) | `lms:Event` ⊑ `prov:Activity`, `lms:AIAgent` ⊑ `prov:SoftwareAgent`, `lms:performedBy` ⊑ `prov:wasAssociatedWith`, `lms:onObject` ⊑ `prov:used`; part 2 uses `prov:actedOnBehalfOf` for actions the agent does for a student |
| xAPI | every activity type has `lms:xapiVerb`, from the ADL vocabulary, Activity Streams 1.0 and the xAPI Registry (e.g. `register_exam` → `adlnet.gov/expapi/verbs/registered`) |
| SKOS | codes as `skos:Concept` in the scheme `lms:Codes` |
| SHACL (W3C) | validation of the process description |

## Validation with SHACL

The ontology says what things mean; the shapes say what must be present. Examples:

- every activity type has exactly one role (student or teacher), one object class, one xAPI verb, says whether it
  changes state, and has at least one requirement
- two requirements of one activity cannot share a position (SPARQL constraint)
- every code is written like `DEADLINE_PASSED` and has a Serbian message
- a recommendation rule has exactly one trigger: a list to pick from or a flag (`sh:xone`)
- a recommendation rule may only recommend what a student can perform (SPARQL constraint)

The last one is a business rule that the YAML loader does not check. A test changes the model so a rule
recommends `post_material` (a teacher activity) and SHACL reports it.

## Competency questions

Questions the ontology must be able to answer, each a SPARQL query in `backend/semantic/queries`:

| # | Question |
|---|---|
| CQ1 | What can a student do, on what, and which of those need confirmation? |
| CQ2 | In what order are the preconditions of registering for an exam checked, and what does the student see when each fails? |
| CQ3 | The backend answered `NOT_ENROLLED`. Which activities could have been blocked by that? |
| CQ4 | In what order does the system consider what to recommend, and why? |
| CQ5 | Which activities work with learning resources in the schema.org sense? |
| CQ6 | With which xAPI verb is each kind of event reported, and which activities share a verb? |
| CQ7 | For a general recommendation `register_exam`, on which page is the exam found and by which attributes is it recognised? |
| CQ8 | What did the agent do on each student's behalf, on what, and which of those actions changed data, so the student had to confirm them? (needs `--events`) |

CQ5 shows what the ontology adds: the process model never says "learning resource". The answer comes from the
class hierarchy (`rdfs:subClassOf*`), so materials and assignments are found and announcements are not.

## Reasoning

- **Consistency:** HermiT (through Owlready2, or in Protégé) finds the ontology consistent, with no unsatisfiable
  classes.
- **`lms:requiresLesson` is transitive.** A test adds "lesson 4 requires 3" and "3 requires 2", runs an OWL RL
  reasoner (`owlrl`) and checks that "4 requires 2" is inferred, and that a lesson is inferred to be a
  `schema:LearningResource` from the property's domain. Part 2 uses this for the "student skipped a lesson"
  scenarios.

## The event log as linked data

`semantic/events.py` turns each row of the `events` table into an `lms:Event` (a `prov:Activity`):

```turtle
d:event/5 a lms:Event ;
    lms:ofActivityType p:register_exam ;          # link to the process ontology
    prov:startedAtTime "2026-12-14T12:19:16Z"^^xsd:dateTime ;
    lms:onObject d:exam/1 ;
    lms:onBehalfOf d:user/2 ;
    lms:performedBy d:agent .

d:agent a lms:AIAgent ;
    prov:actedOnBehalfOf d:user/2 ;
    prov:qualifiedDelegation [ a prov:Delegation ; prov:agent d:user/2 ; prov:hadActivity d:event/5 ] .
```

Because each event points to its activity type, questions can combine the data with the process: CQ8 lists
what the agent did for a student and, from `lms:changesState`, which of those the student had confirmed. This is
the transparency the SOTIS professor asked for, written down in W3C PROV.

Two SHACL constraints check the data against the process:

- the person an event was done for must have a role that can perform its activity type
- an event performed by the agent must have a recorded delegation from that person, for that event

The same log is also exported as xAPI statements (`GET /api/events/xapi`): the verb comes from the ontology's
mapping, the object type from the ADL activity types, the course is a grouping context activity, and an
extension records whether the user or the agent acted. The actor is identified by account id, not by name or
e-mail. `GET /api/events/prov` returns the PROV-O graph in Turtle.

## Knowledge graph and the agent's context

`semantic/graph.py` builds, for one student in one course:

| Part | From |
|---|---|
| core and process ontology | `lms-core.ttl`, `lms-process.ttl` |
| course: lessons, announcements, assignments, exams and periods, with names, texts and dates (schema.org properties) | database |
| relations: a lesson builds on a lesson (`lms:requiresLesson`), an assignment needs a lesson (`lms:needsLesson`) | database (`lesson_prerequisites`, `assignment_lessons`) |
| the student: enrollment, grades, exam registrations and results | database |
| the student's history | event log as PROV-O |

Then an OWL RL reasoner (`owlrl`) expands it. Two rules matter most:

- `lms:requiresLesson` is transitive: lesson 3 builds on 2, 2 on 1, so 3 builds on 1
- `lms:needsLesson` has the property chain `needsLesson ∘ requiresLesson ⊑ needsLesson`: an assignment that
  needs lesson 3 also needs every lesson 3 builds on

In the demo data the assignment is stored as needing only lesson 3, and the graph knows it needs 1, 2 and 3.
Building and reasoning takes about a quarter of a second.

`semantic/context.py` runs the queries in `semantic/queries/context/` over that graph (enrollment,
announcements with their text and when they were read, lessons with when they were downloaded and what they
build on, assignments with deadline, submission, grade and the lessons they need, exams with period,
registration window, registration and result) and returns plain data for the agent's prompt.
`GET /api/courses/{id}/context` shows it.

The teacher can give the relation when publishing a lesson: `post_material` has an optional
`requires_lesson_no`, checked by the new condition `required_lesson_exists`.

**Two implementations agree.** "Where is the student" is computed twice: in SQL by the backend
(`build_state`) and in SPARQL over the knowledge graph (`state_from_context`). A test runs both on all 168
evaluation scenarios and requires the same answer in each, which is strong evidence the graph is correct.

## Opening it in Protégé

Open `backend/semantic/ontology/lms-process.ttl`. Protégé reads `catalog-v001.xml` in the same folder and loads
`lms-core.ttl` for the import, so it works offline. Reasoner → HermiT → Start reasoner checks consistency.

## Tests

`backend/tests/test_semantic.py`: the committed ontology matches the YAML, every activity and object is mapped,
the shapes accept the ontology and catch a broken one, the competency questions agree with the YAML
(requirement order, recommendation order, student activities), the class hierarchy answers CQ5, and the
reasoner infers indirect lesson prerequisites.

## The agent

The LLM agent (`backend/agent/`) gets this context, plus the process description from the ontology
(`semantic/queries/context/process.rq`), in its prompt. How one recommendation flows through the graph and the
agent is described in `docs/architecture.md`, and how the graph's contribution is measured in
`docs/evaluation.md`.
