"""
Replicating tests for valid input that OWL_DSL does not handle (2026-12-11 to 2026-12-28)

Each test gives OWL_DSL an ontology or a rule that is correct, but that it cannot process: rule bodies with built-ins or
with mixed conditions, terms without labels, and classes without declarations.

Each ``xfail(strict=True)`` test states the correct behaviour and currently fails. When a defect is fixed, the test passes,
strict mode reports that as a failure, and the marker is removed. The ``control`` tests pass today, and must still pass
after the fixes. All ontologies and rules here are synthetic. The tests cover these GitHub issues:

* Issue #6: the two failing lint tests.
* Issue #7: ``test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes``.
* Issue #8: the three built-in tests and the conjunction test.

``test_list_ontologies_reports_counts_and_prefixes`` covers a defect without an issue yet: the action crashes on every
ontology.
"""

from __future__ import annotations

from io import StringIO

import pytest
from click.testing import CliRunner
from fuxi.Horn.HornRules import horn_from_n3
from pyhornedowl.model import (
    Class,
    DeclareClass,
    DeclareObjectProperty,
    IRI,
    ObjectProperty,
)
from rdflib import Graph, Literal, URIRef

import test_introspective_rule_rendering as base  # reuses its ontology builder and namespaces
from owl_dsl.annotations import configure_cnl_from_annotations
from owl_dsl.cli import main
from owl_dsl.rule_renderer import RuleRenderer

B = base.BASE_URI
HEAD = "@prefix : <http://example.org/> .\n@prefix math: <http://www.w3.org/2000/10/swap/math#> .\n"
TEMPLATES = {
    "startsOn": "starts on {}",
    "partOf": "is part of {}",
    "n": "has the number {}",
}


def render(n3: str) -> list[str]:
    onto = base._build_rule_ontology()
    for suffix, label in [("Visit", "visit")]:
        onto.add_component(DeclareClass(Class(IRI.parse(B + suffix))))
        onto.set_label(IRI.parse(B + suffix), label)
    for suffix in ("startsOn", "partOf", "n"):
        onto.add_component(DeclareObjectProperty(ObjectProperty(IRI.parse(B + suffix))))
        onto.set_label(IRI.parse(B + suffix), suffix)
    graph = Graph()
    for suffix, template in TEMPLATES.items():
        graph.add((URIRef(B + suffix), base.OWL_DSL.OWL_DSL_000001, Literal(template)))
    renderer = RuleRenderer(onto, B, verbose=False, lowercase_labels=False)
    configure_cnl_from_annotations(renderer, graph)
    return [renderer.render_rule(rule) for rule in horn_from_n3(StringIO(n3))]


def test_control_plain_conjunctive_rule_renders():
    (sentence,) = render(HEAD + "{ ?x :n ?v . ?v :startsOn ?d } => { ?x :partOf ?d } .")
    assert sentence.startswith("If ") and "then" in sentence


@pytest.mark.xfail(
    strict=True,
    raises=TypeError,
    reason="a built-in with variable arguments raises TypeError",
)
def test_builtin_with_variable_arguments_renders():
    """
    `RuleRenderer` raises `TypeError` for a rule body with a built-in between two variables

    **Issue:** #8

    ## What is wrong

    A rule with three or more conditions, one of them a comparison such as "?v is not less than ?w", cannot be worded.
    The renderer raises `TypeError: sequence item 1: expected str instance, NoneType found`.

    ## Why it happens

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    FuXi gives a single statement as a `Uniterm`, several statements together as an `And`, and a comparison, such as
    `?v math:notLessThan 3`, as an `N3Builtin`. Such a comparison is called a *built-in*.

    `render_rule_component` has a branch for `Uniterm` and one for `And`, and none for `N3Builtin`. For a built-in, it
    reaches its end without a `return`, so Python returns `None`. The `And` branch then joins the texts of all
    conditions, and `str.join` does not accept `None`. The `TypeError` is therefore only the consequence. The missing
    branch is the defect.

    ## What the test exercises

    It renders a rule with two property conditions and `?v math:notLessThan ?w`. It expects a sentence without `None`.

    ## How the failure appears

    The test calls the renderer directly, so an error in the renderer is the test's failure. The message mentions a
    "sequence item" because `join` found the `None` in the list of texts.

    ## How to fix

    Give `N3Builtin` a branch of its own in `render_rule_component`, before the one for `And`. It must return words for
    the comparison, such as "?v is not less than ?w". The operator is in `uri`, and the two sides are in `argument` and
    `result`. Decide what an operator without words should produce: its name, or an error, but not `None`.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure.
    `tests/debug_cues/check_rule_builtins_and_conjunctions.py` checks the breakpoints below, and their main values,
    again. Rerun the test until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_builtin_with_variable_arguments_renders' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/rule_renderer.py`, `render_rule_component`.

    1. **No branch matches the built-in.** Line 239, `elif isinstance(rule_component, And):`. Condition:
       `type(rule_component).__name__ == 'N3Builtin'`. The method is called for the built-in, and this is the last kind
       that it knows.
       - `rule_component` is `math:notLessThan(?v, ?w)`, the comparison to be worded.
       - `str(rule_component.uri)` ends in `#notLessThan`. This is the operator that needs words.
       - `rule_component.argument` and `rule_component.result` are the variables `v` and `w`.
       - Step over the line. The method ends, and you are back in the caller with `None`. **This is the defect.**
       - After the fix: no longer stops, if the new branch comes before this line.
    2. **The missing text causes the error.** Line 285,
       `return pretty_print_list([i[0] for i in items], and_char=", and ")`. No condition.
       - `[text for text, _ in items]` is `['?x has the number ?v', '?x starts on ?w', None]` now. After the fix, the
         third text is a phrase, such as `'?v is not less than ?w'`.
       - Stepping over the line raises the `TypeError`.
       - After the fix: still stops, unless you also rework the `And` branch.

    ## Layers

    If a property comes before a class membership in the body, another error comes first:
    `test_builtin_after_a_property_and_a_class_membership_renders`.

    Replicating test: `tests/test_unhandled_input.py::test_builtin_with_variable_arguments_renders`
    """
    (sentence,) = render(
        HEAD
        + "{ ?x :n ?v . ?x :startsOn ?w . ?v math:notLessThan ?w } => { ?x :partOf ?v } ."
    )
    assert "None" not in sentence


@pytest.mark.xfail(
    strict=True, reason="a built-in with a literal argument renders as 'None'"
)
def test_builtin_with_literal_argument_does_not_render_none():
    """
    `RuleRenderer` words a built-in with a literal argument as `None`

    **Issue:** #8

    ## What is wrong

    The rule "if ?x has the number ?v, and ?v is not less than 3, then ?x is part of ?v" is worded "If ?x has the
    number ?v and None, then ?x is part of ?v." The comparison is lost, and no error is raised.

    ## Why it happens

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    FuXi gives a single statement as a `Uniterm`, several statements together as an `And`, and a comparison, such as
    `?v math:notLessThan 3`, as an `N3Builtin`. Such a comparison is called a *built-in*.

    `render_rule_component` has no branch for `N3Builtin`, so it returns `None`, as in
    `test_builtin_with_variable_arguments_renders`. The result differs because this rule has only two conditions.
    `pretty_print_list` joins two texts with `str.format`, which turns `None` into the word "None", and three or more
    with `str.join`, which raises an error.

    ## What the test exercises

    It renders a rule with one property condition and `?v math:notLessThan 3`. It expects a sentence without `None`.

    ## How the failure appears

    The test fails with an `AssertionError` that shows the sentence with "None" in it.

    ## How to fix

    The new branch for `N3Builtin` corrects this too. One side of the comparison is a value here, and not a variable.
    The existing method `render_condition_argument` puts values in quotation marks (`'3'`). Decide whether you want
    that for numbers.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure.
    `tests/debug_cues/check_rule_builtins_and_conjunctions.py` checks the breakpoints below, and their main values,
    again. Rerun the test until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_builtin_with_literal_argument_does_not_render_none' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/rule_renderer.py`.

    1. **No branch matches the built-in.** Line 239, `render_rule_component`, `elif isinstance(rule_component, And):`.
       Condition: `type(rule_component).__name__ == 'N3Builtin'`.
       - `rule_component.result` is the literal `3`, which must appear in the sentence.
       - `self.render_condition_argument(rule_component.result)` is `"'3'"`, the wording with quotation marks.
       - Step over the line. The method ends, and returns `None` to the caller. **This is the defect.**
       - After the fix: no longer stops, if the new branch comes before this line.
    2. **The finished body.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition. This line only
       shows the defect.
       - `body` is `'?x has the number ?v and None'` now. After the fix, it ends in a phrase, such as
         `"?v is not less than '3'"`.
       - After the fix: still stops.

    Replicating test: `tests/test_unhandled_input.py::test_builtin_with_literal_argument_does_not_render_none`
    """
    (sentence,) = render(
        HEAD + "{ ?x :n ?v . ?v math:notLessThan 3 } => { ?x :partOf ?v } ."
    )
    assert "None" not in sentence


@pytest.mark.xfail(
    strict=True, reason="a conjunctive body with a class-membership atom is garbled"
)
def test_conjunctive_body_with_class_membership_atom():
    """
    `RuleRenderer` garbles a rule body that mixes a class membership with a property

    **Issue:** #8

    ## What is wrong

    The rule "if ?v is a visit and ?v starts on ?d, then ?v is part of ?d" is worded "Every visit and ?v starts on ?d
    ?v is part of ?d." It has the wrong beginning, and no "If ..., then ...".

    ## Why it happens

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    There are two forms of sentence. If the only condition is a *class membership*, such as `?v a :Visit`, the sentence
    is "Every visit ...". Otherwise it is "If ..., then ...". Two places in `src/owl_dsl/rule_renderer.py` go wrong
    together:

    * `render_rule_component` words every class membership in a body as "Every visit" (line 203). That is right only if
      it is the whole body. The line cannot tell, because the branch for several conditions (`And`) calls the method
      for each condition without saying that it is one of several. This is the defect.
    * `render_rule` looks at the first word of the body to choose the form (line 111). It finds "Every", and chooses
      wrongly. This is the consequence.

    ## What the test exercises

    It renders `{ ?v a :Visit . ?v :startsOn ?d } => { ?v :partOf ?d }`, and expects the form "If ..., then ...".

    ## How the failure appears

    The test fails with an `AssertionError` that shows the garbled sentence.

    ## How to fix

    A class membership must be worded "?v is a visit" when it is one of several conditions, and "Every visit" when it
    is the whole body. The `And` branch knows which case it is, so it can tell the method that it calls. The form of
    the sentence is then right without a change to `render_rule`.

    The tempting fix is to remove "Every" from line 203 altogether. That breaks rules with a single class membership;
    `test_rule_rendering` in `tests/test_introspective_rule_rendering.py` guards against it.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure.
    `tests/debug_cues/check_rule_builtins_and_conjunctions.py` checks the breakpoints below, and their main values,
    again. Rerun the test until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_conjunctive_body_with_class_membership_atom' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/rule_renderer.py`.

    1. **The membership is worded as if it were the whole body.** Line 203, `render_rule_component`,
       `return f"Every {class_label}"`. No condition.
       - `class_label` is `'visit'`: the condition `?v a :Visit` is being worded.
       - `rendering_body` is `True`. That is all that the line knows about where it is.
       - Select the calling frame in the *Frames* list. It is the same method, in its `And` branch. **This is the
         defect**: the line would need to know that.
       - After the fix: no longer stops for this rule. It must still stop for a body with a single class membership.
    2. **The form of the sentence is chosen.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition.
       - `body` is `'Every visit and ?v starts on ?d'` now, and `'?v is a visit and ?v starts on ?d'` after the fix.
       - `body.startswith("Every ")` is `True` now, so the form without "If" is chosen. It is `False` after the fix.
       - After the fix: still stops.

    Replicating test: `tests/test_unhandled_input.py::test_conjunctive_body_with_class_membership_atom`
    """
    (sentence,) = render(
        HEAD + "{ ?v a :Visit . ?v :startsOn ?d } => { ?v :partOf ?d } ."
    )
    assert sentence.startswith("If ") and ", then " in sentence


@pytest.mark.xfail(
    strict=True,
    raises=AttributeError,
    reason="a built-in after a property and a class membership raises AttributeError",
)
def test_builtin_after_a_property_and_a_class_membership_renders():
    """
    `RuleRenderer` raises `AttributeError` for a built-in in a body with a property and then a class membership

    **Issue:** #8

    ## What is wrong

    A rule with a property, a class membership and a comparison, in this order, cannot be worded. The renderer raises
    `AttributeError: 'N3Builtin' object has no attribute 'arg'`.

    ## Why it happens

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    FuXi gives a single statement as a `Uniterm`, several statements together as an `And`, and a comparison, such as
    `?v math:notLessThan 3`, as an `N3Builtin`. Such a comparison is called a *built-in*.

    In the `And` branch of `render_rule_component`, a loop goes through the conditions. Its purpose is to put a class
    membership just before the property that uses the same variable. To find the variables of a condition, it reads
    `condition.arg`. That is where a `Uniterm` keeps its two sides, but an `N3Builtin` keeps them in `argument` and
    `result`, and its variables in `variables`. The loop was written for `Uniterm` only, and that is the defect.

    The order matters. If the first condition is a property that shares no variable with a class membership, the loop
    returns at line 285, before it reaches the built-in. That is why the other tests for built-ins do not show this
    error.

    ## What the test exercises

    It renders `{ ?v :n ?d . ?v a :Visit . ?d math:notLessThan 3 } => { ?v :partOf ?d }`. It expects the form "If ...",
    with the class and the number in it, and neither `None` nor "Every".

    ## How the failure appears

    The test calls the renderer directly, so an error in the renderer is the test's failure.

    ## How to fix

    The `And` branch must be able to word every kind of condition. Either let the loop deal with both kinds, or do
    without it: a sentence that lists the conditions in their own order is also right.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure.
    `tests/debug_cues/check_rule_builtins_and_conjunctions.py` checks the breakpoints below, and their main values,
    again. Rerun the test until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_builtin_after_a_property_and_a_class_membership_renders' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoint

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown.

    1. **The built-in has no** `arg`. `src/owl_dsl/rule_renderer.py:256`, `render_rule_component`,
       `for var in [i for i in condition.arg if isinstance(i, Variable)]:`. Condition:
       `type(condition).__name__ == 'N3Builtin'`.
       - `hasattr(condition, 'arg')` is `False`, and this line reads `condition.arg`. **This is the defect.**
       - `condition.variables` holds the variable `d`, which the loop is looking for.
       - `[text for text, _ in items]` is `['?v has the number ?d', 'Every visit', None]`. These are the texts of the
         three conditions. The second and third are wrong for other reasons, given under "Layers".
       - Stepping over the line raises the `AttributeError`.
       - After the fix: may still stop, depending on the fix, but does not raise.

    ## Layers

    This test passes last. With this error fixed, two others remain in the sentence:

    1. `None`, the cause of `test_builtin_with_literal_argument_does_not_render_none`.
    2. "Every visit", the cause of `test_conjunctive_body_with_class_membership_atom`.

    Replicating test: `tests/test_unhandled_input.py::test_builtin_after_a_property_and_a_class_membership_renders`
    """
    (sentence,) = render(
        HEAD
        + "{ ?v :n ?d . ?v a :Visit . ?d math:notLessThan 3 } => { ?v :partOf ?d } ."
    )
    assert sentence.startswith("If ") and "visit" in sentence and "3" in sentence
    assert "None" not in sentence and "Every" not in sentence


UNLABELLED = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix : <http://example.org/onto#> .
<http://example.org/onto> a owl:Ontology .
:Labelled a owl:Class ; rdfs:label "labelled" .
:Unlabelled a owl:Class .
"""


def lint(path) -> "click.testing.Result":
    return CliRunner().invoke(
        main,
        [
            "-a",
            "lint_ontology",
            "--ontology-uri",
            "http://example.org/onto",
            "--ontology-namespace-baseuri",
            "http://example.org/onto#",
            str(path),
        ],
        input="",
    )


def test_control_lint_of_a_fully_labelled_ontology_does_not_prompt(tmp_path):
    p = tmp_path / "ok.ttl"
    p.write_text(
        UNLABELLED.replace(
            ":Unlabelled a owl:Class .",
            ':Unlabelled a owl:Class ; rdfs:label "unlabelled" .',
        )
    )
    assert lint(p).exit_code == 0


def test_lint_reports_unlabelled_terms_without_a_terminal(tmp_path):
    """
    ``lint_ontology`` asks for input for each unlabelled term, and aborts when there is no terminal

    **Issue:** #6

    ## What the test exercises

    It runs the action on an ontology with one unlabelled class and with empty standard input. It expects exit status 0,
    and the class in the output.

    ## How to fix

    Separate the report from the questions in ``render_term``: when standard input is not a terminal, return the finding
    and do not call ``input``. The test gives no option on the command line, so this must be the default in that case.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_lint_prompts.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_lint_reports_unlabelled_terms_without_a_terminal' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ``CliRunner`` replaces standard input, so evaluate expressions in PyCharm's debugger; ``pdb`` cannot be used inside it.

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in ``src/owl_dsl/cli.py``,
    ``render_term`` (inside ``main``):

    1. **A term without a label.** Line 459, ``if label is None and (``. Condition: ``label is None``.
       - ``iri`` → ``'http://example.org/onto#Unlabelled'``, ``is_class`` → ``True`` and ``is_property`` → ``False``.
       - ``sys.stdin.isatty()`` → ``False`` (``cli.py`` does not import ``sys``; use ``__import__('sys')``).
       - After the fix: may still fire.
    2. **The question.** Line 477, ``label = input(``. No condition.
       - ``local_name`` → ``'Unlabelled'``. Stepping over the line raises ``Abort``, because there is no input.
       - After the fix: no longer fires. Two more calls to ``input``, on lines 466 and 494, need the same care. They serve
         properties, and terms outside the ontology's namespace.

    Replicating test: ``tests/test_unhandled_input.py::test_lint_reports_unlabelled_terms_without_a_terminal``
    """
    p = tmp_path / "unlabelled.ttl"
    p.write_text(UNLABELLED)
    result = lint(p)
    assert result.exit_code == 0, result.output[-200:]
    assert "Unlabelled" in result.output  # reported as a gap


ANNOTATED = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl_dsl: <http://purl.org/ontology-dsl#> .
@prefix : <http://example.org/onto#> .
<http://example.org/onto> a owl:Ontology .
owl_dsl:OWL_DSL_000001 a owl:AnnotationProperty ; rdfs:label "singular phrase" .
:partOf a owl:ObjectProperty ; owl_dsl:OWL_DSL_000001 "is part of {}" .
"""


def test_lint_recognizes_existing_phrase_templates(tmp_path):
    """
    ``lint_ontology`` does not see the phrase templates that a property already has

    **Issue:** #6

    ## What the test exercises

    It runs the action on a property that has a phrase template but no label. It expects exit status 0, and neither a
    question about the template nor the finding "(no CNL annotations)".

    ## How to fix

    ``render_term`` receives IRIs as plain strings and passes them to ``graph.predicates``. rdflib finds a subject only if
    it is given as a ``URIRef``, so the result is always empty. Convert the IRI for this lookup.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_lint_prompts.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_lint_recognizes_existing_phrase_templates' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoint (line as of 2026-12-28; search for the code shown if it has moved):

    1. **The templates were not found.** ``src/owl_dsl/cli.py:459``, ``render_term`` (inside ``main``),
       ``if label is None and (``. Condition: ``is_property and label is None``.
       - ``iri`` → ``'http://example.org/onto#partOf'``, and ``type(iri).__name__`` → ``'str'``.
       - ``len(list(graph.predicates(iri)))`` → ``0``, but ``len(list(graph.predicates(URIRef(iri))))`` → ``2``.
       - ``cnl_annotations`` → ``set()`` now, one template after the fix.
       - After the fix: still fires.

    ## Layers

    This fix and that of ``test_lint_reports_unlabelled_terms_without_a_terminal`` do not depend on each other. If only that
    one is made, the action no longer asks, but it wrongly reports "(no CNL annotations)", and this test still fails.

    Replicating test: ``tests/test_unhandled_input.py::test_lint_recognizes_existing_phrase_templates``
    """
    p = tmp_path / "annotated.ttl"
    p.write_text(ANNOTATED)
    result = lint(p)
    assert result.exit_code == 0, result.output[-200:]
    assert "(no CNL annotations)" not in result.output


UNDECLARED = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix : <http://example.org/onto#> .
<http://example.org/onto> a owl:Ontology .
:A a owl:Class ; rdfs:label "a" .
:X owl:equivalentClass :Y .
"""


def test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes(
    tmp_path,
):
    """
    No action can open an RDF ontology that states an equivalence for an undeclared class

    **Issue:** #7

    ## What is wrong

    `owl_dsl.review` stops with an error for a valid ontology that contains `:X owl:equivalentClass :Y`, "X and Y are
    the same class", but never says that `X` is a class. This is common in files that link two ontologies: the
    declarations are in the ontologies that the file imports. Every action is affected.

    ## Why it happens

    Each action in `main` (`src/owl_dsl/cli.py`) first opens the file with `pyhornedowl.open_ontology`. `pyhornedowl`
    is py-horned-owl, the library that reads OWL files. In RDF, `owl:equivalentClass` is used for classes and also for
    datatypes, so the library looks up what the left side is. It finds no declaration, and raises `ValueError`. OWL_DSL
    does nothing about the error, so the error ends the command.

    Only the left side matters: the file opens if `:X` is declared, and not if only `:Y` is. OWL functional syntax is
    not affected, because it names the kind of statement explicitly.

    ## What the test exercises

    It runs `lint_ontology` on a Turtle file with that statement and no declaration of `:X` or `:Y`. It expects exit
    status 0.

    ## How the failure appears

    You will not see the `ValueError` as the failure. The test runs the command through Click's `CliRunner`, a helper
    that catches any error from the command and keeps it in `result.exception`. The test then fails at its last line,
    with an `AssertionError` whose message contains the text of the `ValueError`:
    `Unknown entity in equivalent class statement`. That text names the statement that could not be read, which is how
    you know that `:X` is the problem.

    ## How to fix

    The defect is in how py-horned-owl reads the file. The fix belongs in OWL_DSL, where files are opened. When a file
    is refused for this reason, open the same content with the missing declarations added:

    * Catch only this error, and raise any other again. Otherwise, a file that is really broken will be reported
      wrongly.
    * rdflib can read the file. Declare both sides of each `owl:equivalentClass` statement as `owl:Class`, if they are
      addresses (`URIRef`) and not blank nodes.
    * `open_ontology` accepts the text of an ontology as well as a path, so no temporary file is needed.
    * `open_ontology` is called in seven places, six in `cli.py` and one in `reasoner.py`, and all need this. One
      shared function is best. Issue #4 needs a change in the same places.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure. `pdb` cannot be
    used inside `CliRunner`, because it captures the terminal. `tests/debug_cues/check_undeclared_equivalence.py`
    checks the breakpoints below, and their main values, again. Rerun the test until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown.

    1. **The file is opened.** `src/owl_dsl/cli.py:418`, `main`, `onto = pyhornedowl.open_ontology(owl_url_or_path)`.
       No condition. This line raises the error.
       - `print(open(owl_url_or_path).read())` shows the file. `:X` and `:Y` occur only in the equivalence.
       - `pyhornedowl.open_ontology(owl_url_or_path)` raises the `ValueError`. **This is the defect.** Evaluate the
         call to see the error, because stepping over the line leaves `main` and goes into Click's code without showing
         it. The value is the same after the fix, because the library has not changed.
       - After the fix: this line calls the shared function instead, and does not raise.
    2. **The failure is reported.** The last line of this test,
       `assert result.exit_code == 0, str(result.exception)[:200]`. This line only shows the defect.
       - `result.exception` is the `ValueError` from the first breakpoint now, and `None` after the fix.
       - `result.exit_code` is `1` now, and `0` after the fix.
    3. **The classes are listed.** `src/owl_dsl/cli.py:432`, `main`, `all_class_iris = set(onto.get_classes())`. Not
       reached now.
       - After the fix, `sorted(onto.get_classes())` holds the addresses of `A`, `X` and `Y`. If `Y` is missing, only
         the left side was declared.

    Replicating test:
    `tests/test_unhandled_input.py::test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes`
    """
    p = tmp_path / "undeclared.ttl"
    p.write_text(UNDECLARED)
    result = lint(p)
    assert result.exit_code == 0, str(result.exception)[:200]


PREFIXED_OFN = """Prefix(:=<http://example.org/onto#>)
Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)
Ontology(<http://example.org/onto>
Declaration(Class(:A))
Declaration(Class(:B))
Declaration(ObjectProperty(:partOf))
)
"""


@pytest.mark.xfail(
    strict=True,
    raises=AttributeError,
    reason="list_ontologies calls get_prefixes(), which py-horned-owl does not have",
)
def test_list_ontologies_reports_counts_and_prefixes(tmp_path):
    """
    `list_ontologies` crashes on every ontology: `'PrefixMapping' object has no attribute 'get_prefixes'`

    **Severity:** Medium (the action cannot be used) · **Component:** `owl_dsl.cli` (`main`) · **Issue:** #16

    ## Summary

    The action opens the ontology and counts its classes and properties, and then crashes before it prints anything. It
    calls a method that py-horned-owl does not have.

    ## Steps to reproduce

    Save this as `onto.ofn`:

    ```
    Prefix(:=<http://example.org/onto#>)
    Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)
    Ontology(<http://example.org/onto>
    Declaration(Class(:A))
    Declaration(Class(:B))
    Declaration(ObjectProperty(:partOf))
    )
    ```
    ```bash
    owl_dsl.review -a list_ontologies --ontology-uri http://example.org/onto \\
        --ontology-namespace-baseuri 'http://example.org/onto#' onto.ofn
    ```

    ## Expected

    Two classes, one object property, no data properties, and the two prefixes of the file.

    ## Actual

    ```
    AttributeError: 'builtins.PrefixMapping' object has no attribute 'get_prefixes'
    ```

    ## What the test exercises

    It runs the action on the file above. It expects exit status 0, the three counts, and a line for each prefix. The
    crash does not depend on the file: Turtle and RDF/XML files fail in the same way.

    ## Root cause

    A *prefix* is a short name for the start of an address, such as `rdfs:`. Line 408 of `src/owl_dsl/cli.py` asks the
    ontology for its prefixes with `onto.prefix_mapping.get_prefixes().items()`. `prefix_mapping` is an object of
    py-horned-owl's class `PrefixMapping`, and in version 2.0.0 that class has no method `get_prefixes`. The prefixes
    are there; the code asks for them in the wrong way.

    ## How the failure appears

    The test runs the command through Click's `CliRunner`, a helper that normally catches the errors of a command. This
    test sets `catch_exceptions=False`, so the `AttributeError` itself is the failure.

    ## How to fix

    The loop on line 408 must go over the mapping itself. It yields pairs of a prefix and its namespace, so `dict()`
    accepts it.

    * The tempting fix is to call `.items()` on the mapping. It has no such method either.
    * The mapping is empty for Turtle and RDF/XML files, because py-horned-owl does not keep their prefixes. The action
      must still print the counts for them.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure. `pdb` cannot be
    used inside `CliRunner`, because it captures the terminal. `tests/debug_cues/check_list_ontologies_prefixes.py`
    checks the breakpoints below, and their main values, again. Rerun the test until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_list_ontologies_reports_counts_and_prefixes' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/cli.py`, `main`.

    1. **The prefixes are read.** Line 408, `for p, ns in onto.prefix_mapping.get_prefixes().items():`. No condition.
       - `(num_classes, num_obj_props, num_data_props)` is `(2, 1, 0)`: opening and counting work, and only the
         prefixes fail.
       - `hasattr(onto.prefix_mapping, 'get_prefixes')` is `False`. **This is the defect**: the line calls that method.
       - `list(onto.prefix_mapping)` holds two pairs, for the empty prefix and for `rdfs`. The mapping can be looped
         over, and gives what the loop needs.
       - Stepping over the line raises the `AttributeError`.
       - After the fix: still stops, with the same values, but does not raise.
    2. **The result is printed.** Line 410, `print(f"Ontology: {owl_url_or_path}")`. Not reached now.
       - After the fix, `prefixes` holds both prefixes with their namespaces.

    Replicating test: `tests/test_unhandled_input.py::test_list_ontologies_reports_counts_and_prefixes`
    """
    p = tmp_path / "onto.ofn"
    p.write_text(PREFIXED_OFN)
    result = CliRunner().invoke(
        main,
        [
            "-a",
            "list_ontologies",
            "--ontology-uri",
            "http://example.org/onto",
            "--ontology-namespace-baseuri",
            "http://example.org/onto#",
            str(p),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    for line in (
        "Classes: 2",
        "Object properties: 1",
        "Data properties: 0",
        "Prefix '': http://example.org/onto#",
        "Prefix 'rdfs': http://www.w3.org/2000/01/rdf-schema#",
    ):
        assert line in result.output
