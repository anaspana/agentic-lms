# Semantic layer

The semantic layer gives the LMS a formal, standards-based description of its process, so that the agent
and other tools can ask questions about it instead of reading code. It is the practical part of the project
for the Semantic Web course, built on the same software as the SOTIS project.

Part 1 (this document): the ontology of the process, generated from the process model.
Part 2 (next): a knowledge graph of the actual data, with the event log in PROV-O and xAPI, and a SPARQL
tool for the agent.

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
| `backend/semantic/ontology/catalog-v001.xml` | lets Protégé find the core ontology offline | |

```bash
cd backend
python -m semantic.build      # regenerate lms-process.ttl from the YAML
python -m semantic.validate   # SHACL check
python -m semantic.query      # answer all competency questions (or: python -m semantic.query cq2)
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

CQ5 shows what the ontology adds: the process model never says "learning resource". The answer comes from the
class hierarchy (`rdfs:subClassOf*`), so materials and assignments are found and announcements are not.

## Reasoning

- **Consistency:** HermiT (through Owlready2, or in Protégé) finds the ontology consistent, with no unsatisfiable
  classes.
- **`lms:requiresLesson` is transitive.** A test adds "lesson 4 requires 3" and "3 requires 2", runs an OWL RL
  reasoner (`owlrl`) and checks that "4 requires 2" is inferred, and that a lesson is inferred to be a
  `schema:LearningResource` from the property's domain. Part 2 uses this for the "student skipped a lesson"
  scenarios.

## Opening it in Protégé

Open `backend/semantic/ontology/lms-process.ttl`. Protégé reads `catalog-v001.xml` in the same folder and loads
`lms-core.ttl` for the import, so it works offline. Reasoner → HermiT → Start reasoner checks consistency.

## Tests

`backend/tests/test_semantic.py`: the committed ontology matches the YAML, every activity and object is mapped,
the shapes accept the ontology and catch a broken one, the competency questions agree with the YAML
(requirement order, recommendation order, student activities), the class hierarchy answers CQ5, and the
reasoner infers indirect lesson prerequisites.

## Next (part 2)

- knowledge graph from the database: courses, items, people, enrollments
- event log as `lms:Event` / `prov:Activity`, with `prov:actedOnBehalfOf` when the agent acted, and export as
  xAPI statements
- lesson prerequisites (`lms:requiresLesson`) in the data
- a SPARQL tool for the agent, and the comparison of recommendation accuracy with and without the graph
