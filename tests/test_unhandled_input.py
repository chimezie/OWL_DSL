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
    ``RuleRenderer`` raises ``TypeError`` for a rule body with a built-in between two variables

    **Issue:** #8

    ## What the test exercises

    It renders a rule with two property conditions and ``?v math:notLessThan ?w``. It expects a sentence without ``None``.

    ## How to fix

    ``render_rule_component`` has a branch for ``Uniterm`` and one for ``And``. Give it one for FuXi's ``N3Builtin``, whose
    two arguments are ``argument`` and ``result``, and whose operator is ``uri``. The operators need words of their own, such
    as "is not less than". Decide what an operator without words should produce; it should not be ``None``.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_rule_builtins_and_conjunctions.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_builtin_with_variable_arguments_renders' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in
    ``src/owl_dsl/rule_renderer.py``, ``render_rule_component``:

    1. **No branch matches the built-in.** Line 239, ``elif isinstance(rule_component, And):``. Condition:
       ``type(rule_component).__name__ == 'N3Builtin'``.
       - ``rule_component.uri`` ends in ``#notLessThan``, ``rule_component.argument`` → ``?v`` and
         ``rule_component.result`` → ``?w``.
       - ``hasattr(rule_component, 'arg')`` → ``False``.
       - After the fix: no longer fires, if the new branch comes before this line.
    2. **The missing phrase reaches the sentence.** Line 285,
       ``return pretty_print_list([i[0] for i in items], and_char=", and ")``. No condition.
       - ``items[2][0]`` → ``None`` now, a phrase after the fix. ``items[0][0]`` → ``'?x has the number ?v'``.
       - After the fix: still fires, unless the conjunction is also reworked.

    ## Layers

    A body with a property before a class membership fails earlier, on line 256:
    ``test_builtin_after_a_property_and_a_class_membership_renders``.

    Replicating test: ``tests/test_unhandled_input.py::test_builtin_with_variable_arguments_renders``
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
    ``RuleRenderer`` words a built-in with a literal argument as ``None``

    **Issue:** #8

    ## What the test exercises

    It renders a rule with one property condition and ``?v math:notLessThan 3``. With two conditions, the sentence is put
    together by ``str.format``, which accepts ``None``, so there is wrong output instead of an error.

    ## How to fix

    The cause and the fix are those of ``test_builtin_with_variable_arguments_renders``. A literal argument also needs
    wording: ``render_condition_argument`` puts it in quotation marks (``'3'``), which you may not want for a number.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_rule_builtins_and_conjunctions.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_builtin_with_literal_argument_does_not_render_none' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in
    ``src/owl_dsl/rule_renderer.py``:

    1. **No branch matches the built-in.** Line 239, ``render_rule_component``, ``elif isinstance(rule_component, And):``.
       Condition: ``type(rule_component).__name__ == 'N3Builtin'``.
       - ``type(rule_component.result).__name__`` → ``'Literal'``, and ``str(rule_component.result)`` → ``'3'``.
       - After the fix: no longer fires, if the new branch comes before this line.
    2. **The finished body.** Line 111, ``render_rule``, ``if body.startswith("Every ")``. No condition.
       - ``body`` → ``'?x has the number ?v and None'`` now, without ``None`` after the fix.
       - After the fix: still fires.

    Replicating test: ``tests/test_unhandled_input.py::test_builtin_with_literal_argument_does_not_render_none``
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
    ``RuleRenderer`` garbles a rule body that mixes a class membership with a property

    **Issue:** #8

    ## What the test exercises

    It renders ``{ ?v a :Visit . ?v :startsOn ?d } => { ?v :partOf ?d }``, and expects the form "If ..., then ...".
    "Every visit and ?v starts on ?d ?v is part of ?d." is produced now.

    ## How to fix

    "Every visit" is right only when the membership is the whole body. Inside a conjunction it should read "?v is a
    visit". Two places decide this: ``render_rule_component`` words the membership without knowing that it is part of a
    conjunction, and ``render_rule`` chooses the form of the sentence by looking at the first word of the body.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_rule_builtins_and_conjunctions.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_conjunctive_body_with_class_membership_atom' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in
    ``src/owl_dsl/rule_renderer.py``:

    1. **The membership is worded as a whole body.** Line 203, ``render_rule_component``,
       ``return f"Every {class_label}"``. No condition.
       - ``class_label`` → ``'visit'``, and ``rendering_body`` → ``True``.
       - The calling frame is the ``And`` branch, which is what this line cannot know.
       - After the fix: no longer fires for this rule. It must still fire for a body with a single membership.
    2. **The form of the sentence is chosen.** Line 111, ``render_rule``, ``if body.startswith("Every ")``. No condition.
       - ``body`` → ``'Every visit and ?v starts on ?d'`` now, ``'?v is a visit and ?v starts on ?d'`` after the fix.
       - ``head`` → ``'?v is part of ?d'``, before and after.
       - After the fix: still fires, unless the choice is made in another way.

    Replicating test: ``tests/test_unhandled_input.py::test_conjunctive_body_with_class_membership_atom``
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
    ``RuleRenderer`` raises ``AttributeError`` for a built-in in a body with a property and then a class membership

    **Issue:** #8

    ## What the test exercises

    It renders ``{ ?v :n ?d . ?v a :Visit . ?d math:notLessThan 3 } => { ?v :partOf ?d }``. It expects a sentence that
    mentions the class and the number, and does not contain ``None``. The order of the conditions matters: if the first
    one shares no variable with a class membership, the ``And`` branch returns before it reaches the built-in.

    ## How to fix

    The loop in the ``And`` branch reads ``condition.arg`` for each condition, to find its variables. FuXi's ``N3Builtin``
    has no ``arg``; it lists its variables in ``variables``. Either let the loop deal with both kinds, or do without it.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_rule_builtins_and_conjunctions.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_builtin_after_a_property_and_a_class_membership_renders' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoint (line as of 2026-12-28; search for the code shown if it has moved):

    1. **The built-in has no** ``arg``. ``src/owl_dsl/rule_renderer.py:256``, ``render_rule_component``,
       ``for var in [i for i in condition.arg if isinstance(i, Variable)]:``. Condition:
       ``type(condition).__name__ == 'N3Builtin'``.
       - ``hasattr(condition, 'arg')`` → ``False``, and ``len(condition.variables)`` → ``1``.
       - ``fragments`` → ``['Every visit', '?v has the number ?d']``: the other two conditions are done.
       - Stepping over the line raises ``AttributeError``.
       - After the fix: may still fire, depending on the fix, but does not raise.

    ## Layers

    With this fixed, the sentence still contains ``None``, and "Every visit" instead of "?v is a visit". The causes are
    those of ``test_builtin_with_literal_argument_does_not_render_none`` and
    ``test_conjunctive_body_with_class_membership_atom``.

    Replicating test: ``tests/test_unhandled_input.py::test_builtin_after_a_property_and_a_class_membership_renders``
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


@pytest.mark.xfail(
    strict=True,
    reason="pyhornedowl rejects equivalence between undeclared classes, so the OWL_DSL actions cannot open an ontology whose imports declare them",
)
def test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes(
    tmp_path,
):
    """
    No action can open an RDF ontology that states an equivalence between two undeclared classes

    **Issue:** #7

    ## What the test exercises

    It runs ``lint_ontology`` on a Turtle file that says ``:X owl:equivalentClass :Y`` and declares neither class. It expects
    exit status 0.

    ## How to fix

    py-horned-owl's RDF reader raises the error. In OWL_DSL, catch it where ontologies are opened, add the missing
    ``owl:Class`` declarations to an rdflib graph, and open that. ``open_ontology`` accepts the text of an ontology as well
    as a path. All seven calls to ``open_ontology`` need this, so one shared function is best. Let other errors through.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with ``--runxfail`` under
    *Additional Arguments*. ``tests/debug_cues/check_undeclared_equivalence.py`` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in ``src/owl_dsl/cli.py``,
    ``main``:

    1. **The file is opened.** Line 418, ``onto = pyhornedowl.open_ontology(owl_url_or_path)``. No condition.
       - ``action`` → ``'lint_ontology'``.
       - ``open(owl_url_or_path).read().count('a owl:Class')`` → ``1``: only ``:A`` is declared.
       - Stepping over the line raises ``ValueError`` (``Unknown entity in equivalent class statement``).
       - After the fix: this line calls the shared function instead, and does not raise.
    2. **The classes are listed.** Line 432, ``all_class_iris = set(onto.get_classes())``. Not reached now.
       - After the fix: fires, and ``len(onto.get_classes())`` → ``3``.

    ## Layers

    ``:X`` and ``:Y`` have no labels. Once the file opens, ``lint_ontology`` asks for their labels and aborts, so this test
    also needs the fix for ``test_lint_reports_unlabelled_terms_without_a_terminal``. Make that fix first. To check this
    fix alone, run the action ``list_ontologies`` on the file.

    Replicating test: ``tests/test_unhandled_input.py::test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes``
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

    **Severity:** Medium (the action cannot be used) · **Component:** `owl_dsl.cli` (`main`)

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

    `ontology.prefix_mapping` is a `PrefixMapping`. In py-horned-owl 2.0.0 it has no `get_prefixes` method.

    ## How to fix

    Iterate over the mapping itself. It yields pairs of a prefix and its namespace, so `dict()` accepts it.

    * The tempting fix is to call `.items()` on the mapping. It has no such method either.
    * The mapping is empty for Turtle and RDF/XML files, because py-horned-owl does not keep their prefixes. The action
      must still print the counts for them.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. The test calls the command through Click's `CliRunner`, which captures the terminal, so `pdb`
    cannot be used inside it. `tests/debug_cues/check_list_ontologies_prefixes.py` runs the command directly instead, and
    re-checks every value below. Rerun until it passes:

        until uv run pytest 'tests/test_unhandled_input.py::test_list_ontologies_reports_counts_and_prefixes' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoint (line as of commit 3dd653a; search for the code shown if it has moved):

    1. **The prefixes are read.** `src/owl_dsl/cli.py:408`, `main`,
       `for p, ns in onto.prefix_mapping.get_prefixes().items():`. No condition.
       - `num_classes` → `2`: the ontology is open, and the counts are ready.
       - `hasattr(onto.prefix_mapping, 'get_prefixes')` → `False`.
       - `len(list(onto.prefix_mapping))` → `2`: the prefixes are there.
       - Stepping over the line raises `AttributeError`.
       - After the fix: may still fire, but does not raise.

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
