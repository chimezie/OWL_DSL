"""
Regression tests for two ``RuleRenderer`` gaps found rendering a home health N3 rule set (2026-12-11). Both belonged to
issue #8, which is fixed.

1. A rule body with an N3 built-in (``math:notLessThan`` and the like) could not be worded, and raised ``TypeError`` or
   ``AttributeError``.
2. A body that mixes several class memberships with properties was worded as a run of ``Every <class>, Every <class>, ?v
   is part of ?a, ...`` instead of an ``If ..., then ...`` sentence.
"""

from io import StringIO

import pyhornedowl
from pyhornedowl.model import (
    IRI,
    Class,
    DeclareClass,
    DeclareObjectProperty,
    ObjectProperty,
)
from rdflib import Graph, Literal, Namespace, URIRef

from fuxi.Horn.HornRules import horn_from_n3
from owl_dsl.annotations import configure_cnl_from_annotations
from owl_dsl.rule_renderer import RuleRenderer

BASE = "http://example.org/"
OWL_DSL = Namespace("http://purl.org/ontology-dsl#")
PREFIXES = (
    f"@prefix : <{BASE}> .\n@prefix math: <http://www.w3.org/2000/10/swap/math#> .\n"
)

CLASSES = {"Visit": "visit", "Period": "payment period"}
PROPERTIES = {
    "partOf": ("part of", "is part of {}"),
    "day": ("day", "starts on day {}"),
    "start": ("start", "starts on day {}"),
    "end": ("end", "ends on day {}"),
}


def renderer() -> RuleRenderer:
    onto = pyhornedowl.PyIndexedOntology()
    onto.prefix_mapping.add_default_prefix_names()
    onto.prefix_mapping.add_prefix("", BASE)
    for name, label in CLASSES.items():
        onto.add_component(DeclareClass(Class(IRI.parse(BASE + name))))
        onto.set_label(IRI.parse(BASE + name), label)
    graph = Graph()
    for name, (label, template) in PROPERTIES.items():
        onto.add_component(
            DeclareObjectProperty(ObjectProperty(IRI.parse(BASE + name)))
        )
        onto.set_label(IRI.parse(BASE + name), label)
        graph.add((URIRef(BASE + name), OWL_DSL.OWL_DSL_000001, Literal(template)))
    rule_renderer = RuleRenderer(onto, BASE, verbose=False, lowercase_labels=False)
    configure_cnl_from_annotations(rule_renderer, graph)
    return rule_renderer


def render(rule_text: str) -> str:
    (rule,) = list(horn_from_n3(StringIO(PREFIXES + rule_text)))
    return renderer().render_rule(rule)


def test_control_a_property_only_conjunction_renders_as_a_conditional():
    sentence = render("{ ?v :partOf ?a . ?a :partOf ?c } => { ?v :partOf ?c } .")
    assert (
        sentence == "If ?v is part of ?a and ?a is part of ?c, then ?v is part of ?c."
    )


def test_a_math_builtin_in_the_body_is_rendered():
    """
    A comparison between the values of two properties is worded

    **Issue:** #8 (fixed)

    ## What was wrong, and why

    The rule compares two days, `?d math:notLessThan ?s`. `render_rule_component` had no wording for such a comparison
    (a *built-in*) and returned `None`. Joining `None` with the texts of the other conditions raised `TypeError`.
    `test_builtin_with_variable_arguments_renders` in `tests/test_unhandled_input.py` explains this defect in full.

    ## What the test exercises

    It renders a rule from a home health rule set. It also checks the wording: the sentence must begin with "If", name
    both variables, and contain "not less than", "at least" or the name of the operator.
    """
    sentence = render(
        "{ ?v :day ?d . ?p :start ?s . ?d math:notLessThan ?s } => { ?v :partOf ?p } ."
    )
    assert sentence.startswith("If ") and "?d" in sentence and "?s" in sentence
    assert (
        "not less than" in sentence
        or "at least" in sentence
        or "notLessThan" in sentence
    )


def test_a_body_with_class_memberships_and_properties_is_a_conditional():
    """
    A body with two class memberships and three properties is worded as "If ..., then ..."

    **Issue:** #8 (fixed)

    ## What was wrong, and why

    The rule speaks of a visit and a payment period. Each *class membership* in its body, such as `?v a :Visit`, was
    worded "Every visit", which is right only if it is the whole body. Because the text then began with "Every", the
    sentence also lost its "If ..., then ...". `test_conjunctive_body_with_class_membership_atom` in
    `tests/test_unhandled_input.py` explains this defect in full.

    ## What the test exercises

    It renders a rule from a home health rule set, with five conditions. The sentence must begin with "If", must not
    contain "Every", and must end with the conclusion.
    """
    sentence = render(
        "{ ?v a :Visit . ?v :partOf ?a . ?p a :Period . ?p :partOf ?c . ?c :partOf ?a } => { ?v :partOf ?p } ."
    )
    assert sentence.startswith("If ") and sentence.count("Every") == 0
    assert sentence.endswith("then ?v is part of ?p.")
