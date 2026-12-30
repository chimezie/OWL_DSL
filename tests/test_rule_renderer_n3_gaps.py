"""
Replicating tests for two ``RuleRenderer`` gaps found rendering a home health N3 rule set (2026-12-11). Both belong to issue #8.

Both are strict ``xfail``: each test states the correct behaviour and currently fails. When a gap is fixed the test XPASSes,
strict mode reports that as a failure, and the marker is removed. The controls pass today.

1. N3 built-ins (``math:notLessThan`` and the like) crash ``render_rule_component`` with
   ``AttributeError: 'N3Builtin' object has no attribute 'arg'`` (``rule_renderer.py``, the ``And`` branch, where
   ``condition.arg`` is read for every body item) when the body also has a class-membership atom, and with
   ``TypeError: sequence item 1: expected str instance, NoneType found`` when it does not. ``N3Builtin`` exposes
   ``argument`` and ``result`` instead of ``arg``.
2. A conjunctive body that mixes several class-membership atoms with property atoms is rendered as a run of
   ``Every <class>, Every <class>, ?v is part of ?a, ...`` instead of an ``If ..., then ...`` sentence. The branch that
   handles "no class-membership context" returns early (``return pretty_print_list(...)`` before its own fragment logic), and
   the class-membership fragments are rendered with the universal ``Every`` form even inside a body.
"""

from io import StringIO

import pyhornedowl
import pytest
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


@pytest.mark.xfail(
    strict=True,
    raises=(AttributeError, TypeError),
    reason="N3Builtin has no .arg; rule_renderer reads condition.arg",
)
def test_a_math_builtin_in_the_body_is_rendered():
    """
    A comparison between the values of two properties is worded

    **Issue:** #8

    ## What is wrong, and why

    The rule compares two days, `?d math:notLessThan ?s`. FuXi, the library that reads the rule, gives such a
    comparison (a *built-in*) as an `N3Builtin`. `render_rule_component` has no branch for it and returns `None`, and
    joining `None` with the texts of the other conditions raises `TypeError`.
    `test_builtin_with_variable_arguments_renders` in `tests/test_unhandled_input.py` explains this defect in full.

    ## What the test exercises

    It renders a rule from a home health rule set, with other properties than the test above. It also checks the
    wording: the sentence must begin with "If", name both variables, and contain "not less than", "at least" or the
    name of the operator.

    ## How to fix

    The new branch for `N3Builtin` corrects this too. If this test alone still fails, look at the words that you chose.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure. Rerun the test
    until it passes:

        until uv run pytest 'tests/test_rule_renderer_n3_gaps.py::test_a_math_builtin_in_the_body_is_rendered' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Use the breakpoints of `test_builtin_with_variable_arguments_renders`. The variables are `d` and `s` here.

    Replicating test: `tests/test_rule_renderer_n3_gaps.py::test_a_math_builtin_in_the_body_is_rendered`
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


@pytest.mark.xfail(
    strict=True,
    reason="several class memberships in a body render as repeated 'Every <class>' fragments",
)
def test_a_body_with_class_memberships_and_properties_is_a_conditional():
    """
    A body with two class memberships and three properties is worded as "If ..., then ..."

    **Issue:** #8

    ## What is wrong, and why

    The rule speaks of a visit and a payment period. Each *class membership* in its body, such as `?v a :Visit`, is
    worded "Every visit", which is right only if it is the whole body. Because the text then begins with "Every", the
    sentence also loses its "If ..., then ...". `test_conjunctive_body_with_class_membership_atom` in
    `tests/test_unhandled_input.py` explains this defect in full.

    ## What the test exercises

    It renders a rule from a home health rule set, with five conditions. The sentence must begin with "If", must not
    contain "Every", and must end with the conclusion. It fails with an `AssertionError` that shows the sentence.

    ## How to fix

    The fix for the smaller test corrects this too. If this test alone still fails, look for a class membership that is
    worded in another place than the first one.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure. Rerun the test
    until it passes:

        until uv run pytest 'tests/test_rule_renderer_n3_gaps.py::test_a_body_with_class_memberships_and_properties_is_a_conditional' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Use the breakpoints of `test_conjunctive_body_with_class_membership_atom`. The first one stops twice here, with
    `class_label` as `'visit'` and then `'payment period'`.

    Replicating test:
    `tests/test_rule_renderer_n3_gaps.py::test_a_body_with_class_memberships_and_properties_is_a_conditional`
    """
    sentence = render(
        "{ ?v a :Visit . ?v :partOf ?a . ?p a :Period . ?p :partOf ?c . ?c :partOf ?a } => { ?v :partOf ?p } ."
    )
    assert sentence.startswith("If ") and sentence.count("Every") == 0
    assert sentence.endswith("then ?v is part of ?p.")
