import copy

import owlrl
import pytest
from rdflib import Graph, Namespace
from rdflib.compare import isomorphic
from rdflib.namespace import RDF

from app.codes import MESSAGES
from app.process_model import MODEL
from semantic.build import LMS, OUTPUT, P, build, full_graph, load_mappings
from semantic.query import run
from semantic.validate import validate


@pytest.fixture(scope="module")
def graph():
    return full_graph()


def test_committed_ontology_matches_the_model():
    # lms-process.ttl must be exactly what the generator makes from the current YAML
    assert isomorphic(build(), Graph().parse(OUTPUT))


def test_every_activity_and_object_is_mapped():
    m = load_mappings()
    assert set(m["xapi_verbs"]) == set(MODEL["activities"])
    assert set(m["object_classes"]) == set(MODEL["objects"])
    assert {a["actor"] for a in MODEL["activities"].values()} <= set(m["actor_classes"])


def test_shapes_accept_the_ontology():
    conforms, text = validate()
    assert conforms, text


def test_shapes_catch_a_broken_process():
    model = copy.deepcopy(MODEL)
    model["recommendation"][1]["activity"] = "post_material"  # teachers do that, not students
    g = full_graph()
    g -= Graph().parse(OUTPUT)
    g += build(model)
    g.remove((P.submit_assignment, LMS.changesState, None))
    conforms, text = validate(g)
    assert not conforms
    assert "students cannot perform" in text
    assert "changes state" in text


def test_requirements_keep_the_yaml_order(graph):
    _, rows = run("cq2_requirements_in_order.rq", graph)
    assert [r[1] for r in rows] == MODEL["activities"]["register_exam"]["requires"]
    assert rows[2][3] == MESSAGES["sr"]["REGISTRATION_CLOSED"]


def test_recommendation_order_matches_the_model(graph):
    _, rows = run("cq4_recommendation_order.rq", graph)
    assert [r[1] for r in rows] == [r["activity"] for r in MODEL["recommendation"]]


def test_student_activities_and_confirmation(graph):
    _, rows = run("cq1_student_activities.rq", graph)
    expected = {n: a["mutating"] for n, a in MODEL["activities"].items() if a["actor"] == "student"}
    assert {r[0]: r[2] == "true" for r in rows} == expected


def test_class_hierarchy_answers_what_the_model_does_not_say(graph):
    # the model never says "learning resource"; schema.org alignment in the core ontology does
    _, rows = run("cq5_learning_resources.rq", graph)
    assert {r[0] for r in rows} == {"submit_assignment", "view_grade", "download_material"}


def test_every_code_has_its_serbian_message(graph):
    from rdflib.namespace import SKOS
    labels = {str(n): str(l) for c in graph.subjects(RDF.type, LMS.ErrorCode)
              for n in graph.objects(c, SKOS.notation) for l in graph.objects(c, SKOS.prefLabel)}
    assert labels["DEADLINE_PASSED"] == MESSAGES["sr"]["DEADLINE_PASSED"]


def test_reasoner_infers_indirect_lesson_prerequisites(graph):
    # requiresLesson is transitive: lesson 4 needs 3, 3 needs 2, so 4 needs 2
    ex = Namespace("https://example.org/course#")
    g = Graph() + graph
    for later, earlier in (("L4", "L3"), ("L3", "L2")):
        g.add((ex[later], LMS.requiresLesson, ex[earlier]))
    assert (ex.L4, LMS.requiresLesson, ex.L2) not in g
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    assert (ex.L4, LMS.requiresLesson, ex.L2) in g
    # and a learning material is a schema.org learning resource
    assert (ex.L4, RDF.type, Namespace("https://schema.org/").LearningResource) in g


def test_codes_shared_by_errors_and_reasons_get_both_types(graph):
    iri = P["code_NOT_ENROLLED"]
    assert (iri, RDF.type, LMS.ErrorCode) in graph and (iri, RDF.type, LMS.ReasonCode) in graph
