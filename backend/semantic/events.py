"""The event log in standard form.

Every row of the `events` table becomes:
- an lms:Event (a prov:Activity) in RDF, linked to its activity type in the process
  ontology, its object, the person it was done for and who did it. When the agent acted,
  the agent is recorded with prov:actedOnBehalfOf and a qualified prov:Delegation, so the
  graph says which actions were done on a student's behalf.
- an xAPI statement, with the verb from the process ontology's mapping, so the log can be
  sent to any Learning Record Store.
"""
import uuid

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import PROV, RDF, RDFS, XSD
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Course, Event, User

from .build import BASE, LMS, P, load_mappings

D = Namespace(BASE + "data/")
AGENT = D["agent"]
PLATFORM = "Agentic LMS"
XAPI_ACTOR_HOME = BASE
PERFORMED_BY_EXT = BASE + "xapi/performed-by"


def person_iri(user_id: int) -> URIRef:
    return D[f"user/{user_id}"]


def object_iri(object_type: str, object_id: int) -> URIRef:
    return D[f"{object_type}/{object_id}"]


def event_iri(event_id: int) -> URIRef:
    return D[f"event/{event_id}"]


def _utc(ts) -> str:
    return ts.isoformat(timespec="seconds") + "Z"


def _rows(db: Session, user_id: int | None, course_id: int | None = None):
    q = select(Event).order_by(Event.ts, Event.id)
    if user_id is not None:
        q = q.where(Event.user_id == user_id)
    if course_id is not None:
        q = q.where(Event.course_id == course_id)
    return list(db.execute(q).scalars())


def events_graph(db: Session, user_id: int | None = None, mappings: dict | None = None,
                 course_id: int | None = None) -> Graph:
    """The event log (of one user, or everyone; of one course, or all) as PROV-O,
    linked to the process ontology."""
    mappings = mappings or load_mappings()
    classes = {k: LMS[v.split(":", 1)[1]] for k, v in mappings["object_classes"].items()}
    roles = {k: LMS[v.split(":", 1)[1]] for k, v in mappings["actor_classes"].items()}
    g = Graph()
    for prefix, ns in (("lms", LMS), ("p", P), ("d", D), ("prov", PROV)):
        g.bind(prefix, ns)

    g.add((AGENT, RDF.type, LMS.AIAgent))
    g.add((AGENT, RDFS.label, Literal(PLATFORM + " agent")))
    people = set()

    for e in _rows(db, user_id, course_id):
        ev, person = event_iri(e.id), person_iri(e.user_id)
        people.add(e.user_id)
        g.add((ev, RDF.type, LMS.Event))
        g.add((ev, LMS.ofActivityType, P[e.activity]))
        g.add((ev, PROV.startedAtTime, Literal(_utc(e.ts), datatype=XSD.dateTime)))
        g.add((ev, LMS.onBehalfOf, person))
        if e.object_type and e.object_id is not None:
            obj = object_iri(e.object_type, e.object_id)
            g.add((ev, LMS.onObject, obj))
            g.add((obj, RDF.type, classes[e.object_type]))
            if e.object_type != "course" and e.course_id is not None:
                g.add((obj, LMS.inCourse, object_iri("course", e.course_id)))
        if e.course_id is not None:
            g.add((object_iri("course", e.course_id), RDF.type, LMS.Course))

        if e.actor == "agent":
            g.add((ev, LMS.performedBy, AGENT))
            g.add((AGENT, PROV.actedOnBehalfOf, person))
            delegation = BNode(f"delegation_{e.id}")
            g.add((AGENT, PROV.qualifiedDelegation, delegation))
            g.add((delegation, RDF.type, PROV.Delegation))
            g.add((delegation, PROV.agent, person))
            g.add((delegation, PROV.hadActivity, ev))
        else:
            g.add((ev, LMS.performedBy, person))

    for uid in people:
        u = db.get(User, uid)
        g.add((person_iri(uid), RDF.type, roles[u.role]))
        g.add((person_iri(uid), RDFS.label, Literal(u.name)))
    return g


def xapi_statements(db: Session, user_id: int | None = None, mappings: dict | None = None) -> list[dict]:
    """The event log as xAPI statements (xAPI 1.0.3)."""
    mappings = mappings or load_mappings()
    out = []
    for e in _rows(db, user_id):
        verb = mappings["xapi_verbs"][e.activity]
        obj_type = e.object_type or "course"
        obj_id = e.object_id if e.object_id is not None else e.course_id
        definition = {"name": {"en-US": e.activity.replace("_", " ")}}
        if obj_type in mappings["xapi_activity_types"]:
            definition["type"] = mappings["xapi_activity_types"][obj_type]
        context = {
            "platform": PLATFORM,
            "extensions": {PERFORMED_BY_EXT: e.actor},
        }
        if e.course_id is not None and obj_type != "course":
            course = db.get(Course, e.course_id)
            context["contextActivities"] = {"grouping": [{
                "objectType": "Activity",
                "id": str(object_iri("course", e.course_id)),
                "definition": {"name": {"sr": course.title},
                               "type": mappings["xapi_activity_types"]["course"]},
            }]}
        out.append({
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, str(event_iri(e.id)))),
            "actor": {"objectType": "Agent",
                      "account": {"homePage": XAPI_ACTOR_HOME, "name": str(e.user_id)}},
            "verb": {"id": verb, "display": {"en-US": verb.rstrip("/").rsplit("/", 1)[-1]}},
            "object": {"objectType": "Activity", "id": str(object_iri(obj_type, obj_id)),
                       "definition": definition},
            "timestamp": _utc(e.ts),
            "context": context,
        })
    return out
