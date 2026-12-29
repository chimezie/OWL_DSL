"""Phrasing of nested class expressions, anonymous fillers and logical lists."""

import pyhornedowl
from pyhornedowl.model import (
    IRI,
    Class,
    DeclareClass,
    DeclareObjectProperty,
    ObjectAllValuesFrom,
    ObjectIntersectionOf,
    ObjectProperty,
    ObjectSomeValuesFrom,
    ObjectUnionOf,
    SubClassOf,
)
from rdflib import URIRef

from owl_dsl.renderer import CNLRenderer

NS = "http://test.org/phrasing#"

LABELS = {
    "Thing1": "gadget",
    "Person": "person",
    "Patient": "patient",
    "Role": "nurse",
    "Process": "process",
    "Sequela": "sequela",
}
PROPERTIES = {"plays": "has role", "agent": "has causal agent", "made_by": "made by"}


def _cls(name):
    return Class(IRI.parse(NS + name))


def _some(prop, filler):
    return ObjectSomeValuesFrom(ObjectProperty(IRI.parse(NS + prop)), filler)


def _render(*supers, templated=("plays", "agent", "made_by")):
    onto = pyhornedowl.PyIndexedOntology()
    onto.prefix_mapping.add_default_prefix_names()
    onto.prefix_mapping.add_prefix("", NS)
    for name, label in LABELS.items():
        onto.add_component(DeclareClass(_cls(name)))
        onto.set_label(IRI.parse(NS + name), label)
    for name, label in PROPERTIES.items():
        onto.add_component(DeclareObjectProperty(ObjectProperty(IRI.parse(NS + name))))
        onto.set_label(IRI.parse(NS + name), label)
    for sup in supers:
        onto.add_component(SubClassOf(_cls("Thing1"), sup))
    renderer = CNLRenderer(onto, NS)
    phrasing = {
        "plays": ("plays {}", "plays {}"),
        "agent": ("has {} as an agent", "has {} as agents"),
        "made_by": ("is made by {}", "is made by {}"),
    }
    for name in templated:
        renderer.relevant_role_restriction_cnl_phrasing[URIRef(NS + name)] = (
            *phrasing[name],
            None,
        )
    return renderer.handle_owl_class(NS + "Thing1")


def test_templated_intersection_filler_uses_that():
    filler = ObjectIntersectionOf([_cls("Person"), _some("plays", _cls("Role"))])
    text = _render(_some("agent", filler))
    assert "has a person that plays a nurse as an agent" in text


def test_filler_without_genus_is_something_that():
    text = _render(_some("agent", _some("plays", _cls("Role"))))
    assert "has something that plays a nurse as an agent" in text


def test_filler_without_genus_for_untemplated_property():
    text = _render(_some("agent", _some("made_by", _cls("Person"))), templated=())
    assert "has causal agent something that made by a person" in text
    assert "an made by" not in text


def test_union_of_restrictions_has_no_article_before_a_verb():
    text = _render(ObjectUnionOf([_cls("Process"), _some("made_by", _cls("Person"))]))
    assert "defined as a process or something that is made by a person" in text


def test_two_way_union_says_or():
    text = _render(ObjectUnionOf([_cls("Process"), _cls("Sequela")]))
    assert "defined as a process or a sequela" in text


def test_later_conjunction_of_named_classes_keeps_its_verb():
    text = _render(
        _cls("Patient"), ObjectIntersectionOf([_cls("Process"), _cls("Sequela")])
    )
    assert "It is a process and a sequela" in text


def test_three_way_union_filler_says_or():
    union = ObjectUnionOf([_cls("Person"), _cls("Patient"), _cls("Sequela")])
    text = _render(_some("agent", union), templated=())
    assert "person, patient, or sequela" in text
    assert " that " not in text


def test_later_union_of_conditions_reads_as_predicates():
    union = ObjectUnionOf(
        [_some("made_by", _cls("Person")), _some("plays", _cls("Role"))]
    )
    text = _render(_cls("Patient"), union)
    assert "It is made by a person or plays a nurse" in text


def _only(prop, filler):
    return ObjectAllValuesFrom(ObjectProperty(IRI.parse(NS + prop)), filler)


def test_universal_restriction_keeps_only_for_templated_property():
    text = _render(_cls("Patient"), _only("agent", _cls("Person")))
    assert "It has only a person as an agent" in text


def test_universal_restriction_keeps_only_for_untemplated_property():
    text = _render(_cls("Patient"), _only("agent", _cls("Person")), templated=())
    assert "It has causal agent only a person" in text


def test_nested_universal_restriction_keeps_only():
    filler = ObjectUnionOf([_cls("Patient"), _only("made_by", _cls("Person"))])
    text = _render(_only("agent", filler))
    assert "only a patient or something that is made by only a person" in text


def test_existential_and_universal_on_one_property_stay_separate():
    text = _render(_some("agent", _cls("Person")), _only("agent", _cls("Patient")))
    assert "has a person as an agent" in text
    assert "has only a patient as an agent" in text
    assert "as agents" not in text
