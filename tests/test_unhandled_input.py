"""
Regression tests for valid input that OWL_DSL did not handle (2026-12-11 to 2026-12-30)

Each test gives OWL_DSL an ontology or a rule that is correct, but that it could not process: rule bodies with built-ins
or with mixed conditions, terms without labels, and classes without declarations. The ``control`` tests cover similar
input that always worked. All ontologies and rules here are synthetic.

The tests cover these GitHub issues:

* Issue #6 (fixed): the two lint tests.
* Issue #7 (fixed): ``test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes``, which expects
  ``PyHornedOWLImportClosureException``. The tests of ``PyHornedOWLUndeclaredPropertyException`` cover the same limit for
  properties. Issue #22 tracks both.
* Issue #8 (fixed): the three built-in tests, the calculation test and the conjunction test.
* Issue #16 (fixed): ``test_list_ontologies_reports_counts_and_prefixes``.
"""

from __future__ import annotations

from io import StringIO

import pytest
from click.testing import CliRunner
from fuxi.Horn.HornRules import horn_from_n3
from fuxi.Rete import BuiltinPredicates
from pyhornedowl.model import (
    Class,
    DeclareClass,
    DeclareObjectProperty,
    IRI,
    ObjectProperty,
)
from rdflib import Graph, Literal, URIRef

import test_introspective_rule_rendering as base  # reuses its ontology builder and namespaces
from owl_dsl import (
    PyHornedOWLImportClosureException,
    PyHornedOWLUndeclaredPropertyException,
)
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


def test_builtin_with_variable_arguments_renders():
    """
    `RuleRenderer` raised `TypeError` for a rule body with a built-in between two variables

    **Issue:** #8 (fixed)

    ## What was wrong

    A rule with three or more conditions, one of them a comparison such as "?v is at least ?w", could not be worded. The
    renderer raised `TypeError: sequence item 1: expected str instance, NoneType found`.

    ## Why it happened

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    FuXi gives a single statement as a `Uniterm`, several statements together as an `And`, and a comparison, such as
    `?v math:notLessThan 3`, as an `N3Builtin`. Such a comparison is called a *built-in*.

    `render_rule_component` had a branch for `Uniterm` and one for `And`, and none for `N3Builtin`. For a built-in, it
    reached its end without a `return`, so Python returned `None`. The `And` branch then joined the texts of all
    conditions, and `str.join` does not accept `None`.

    ## What the test exercises

    It renders a rule with two property conditions and `?v math:notLessThan ?w`. It expects a sentence without `None`.
    """
    (sentence,) = render(
        HEAD
        + "{ ?x :n ?v . ?x :startsOn ?w . ?v math:notLessThan ?w } => { ?x :partOf ?v } ."
    )
    assert "None" not in sentence


def test_builtin_with_literal_argument_does_not_render_none():
    """
    `RuleRenderer` worded a built-in with a literal argument as `None`

    **Issue:** #8 (fixed)

    ## What was wrong

    The rule "if ?x has the number ?v, and ?v is at least 3, then ?x is part of ?v" was worded "If ?x has the number ?v
    and None, then ?x is part of ?v." The comparison was lost, and no error was raised.

    ## Why it happened

    The cause is that of `test_builtin_with_variable_arguments_renders`: a comparison had no text, and gave `None`. The
    result differed because this rule has only two conditions. `pretty_print_list` joins two texts with `str.format`,
    which turns `None` into the word "None", and three or more with `str.join`, which raises an error.

    ## What the test exercises

    It renders a rule with one property condition and `?v math:notLessThan 3`. It expects a sentence without `None`.
    """
    (sentence,) = render(
        HEAD + "{ ?x :n ?v . ?v math:notLessThan 3 } => { ?x :partOf ?v } ."
    )
    assert "None" not in sentence


def test_conjunctive_body_with_class_membership_atom():
    """
    `RuleRenderer` garbled a rule body that mixes a class membership with a property

    **Issue:** #8 (fixed)

    ## What was wrong

    The rule "if ?v is a visit and ?v starts on ?d, then ?v is part of ?d" was worded "Every visit and ?v starts on ?d
    ?v is part of ?d." It had the wrong beginning, and no "If ..., then ...".

    ## Why it happened

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    There are two forms of sentence. If the only condition is a *class membership*, such as `?v a :Visit`, the sentence
    is "Every visit ...". Otherwise it is "If ..., then ...".

    `render_rule_component` worded every class membership in a body as "Every visit", even when it was one of several
    conditions. `render_rule` looks at the first word of the body to choose the form of the sentence. It found "Every",
    and chose wrongly.

    ## What the test exercises

    It renders `{ ?v a :Visit . ?v :startsOn ?d } => { ?v :partOf ?d }`, and expects the form "If ..., then ...".
    `test_rule_rendering` in `tests/test_introspective_rule_rendering.py` covers the other form.
    """
    (sentence,) = render(
        HEAD + "{ ?v a :Visit . ?v :startsOn ?d } => { ?v :partOf ?d } ."
    )
    assert sentence.startswith("If ") and ", then " in sentence


def test_builtin_after_a_property_and_a_class_membership_renders():
    """
    `RuleRenderer` raised `AttributeError` for a built-in in a body with a property and then a class membership

    **Issue:** #8 (fixed)

    ## What was wrong

    A rule with a property, a class membership and a comparison, in this order, could not be worded. The renderer raised
    `AttributeError: 'N3Builtin' object has no attribute 'arg'`.

    ## Why it happened

    FuXi, the library that reads the rule, gives a comparison (a *built-in*) as an `N3Builtin`, and the other conditions
    as `Uniterm` objects. When a body has several conditions, `render_rule_component` goes through them in a loop, to
    put a class membership just before the condition that uses the same variable. To find the variables of a condition,
    the loop read `condition.arg`. That is where a `Uniterm` keeps its two sides, but an `N3Builtin` has no `arg`.

    The order mattered. If the first condition was a property without a class membership to go with it, the loop ended
    before it reached the built-in. The other tests for built-ins therefore did not show this error.

    ## What the test exercises

    It renders `{ ?v :n ?d . ?v a :Visit . ?d math:notLessThan 3 } => { ?v :partOf ?d }`. It expects the form "If ...",
    with the class and the number in it, and neither `None` nor "Every".
    """
    (sentence,) = render(
        HEAD
        + "{ ?v :n ?d . ?v a :Visit . ?d math:notLessThan 3 } => { ?v :partOf ?d } ."
    )
    assert sentence.startswith("If ") and "visit" in sentence and "3" in sentence
    assert "None" not in sentence and "Every" not in sentence


@pytest.mark.skipif(
    not hasattr(BuiltinPredicates, "Expression"),
    reason="needs a FuXi later than 2.1.0, which supports calculations in rules",
)
def test_a_calculation_in_a_builtin_is_worded():
    """
    `RuleRenderer` worded a calculation in a rule as code, such as `sum(w, 5)`

    **Issue:** #8 (fixed)

    ## What was wrong

    A rule can compare a value with the result of a calculation: "if ?v is at least the sum of ?w and 5, then ...". The
    calculation was worded as `sum(w, 5)`, which a domain expert cannot be expected to read.

    ## Why it happened

    In N3, a calculation is written as a condition of its own, `(?w 5) math:sum ?t`, which names its result `?t`. FuXi,
    the library that reads the rule, does not keep it as a condition. It puts the calculation in the place of `?t`,
    inside the comparison, as an `Expression`.

    `render_condition_argument` words each side of a comparison. It knew variables and values, and took everything else
    for the address (IRI) of something in the ontology. An `Expression` is also a string, `...swap/math#sum(w, 5)`, so
    the method found no label for it, and returned the part after the `#`.

    ## What the test exercises

    It renders a rule in which `?v` is at least the sum of `?w` and 5, and compares the whole sentence. It is skipped
    with FuXi 2.1.0 and older, which do not support calculations: they keep `math:sum` and its list as ordinary
    statements, so the sentence is full of generated names.
    """
    (sentence,) = render(
        HEAD
        + "{ ?x :n ?v . ?x :startsOn ?w . (?w 5) math:sum ?t . ?v math:notLessThan ?t } => { ?x :partOf ?v } ."
    )
    assert sentence == (
        "If ?x has the number ?v, ?x starts on ?w, and ?v is at least the sum of ?w and '5', then ?x is part of ?v."
    )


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
    *Additional Arguments*. Rerun until it passes:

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

    ## Debugging

    Fixed in ``render_term`` (``src/owl_dsl/cli.py``), which looks the templates up with ``onto.get_annotations``.

    Replicating test: ``tests/test_unhandled_input.py::test_lint_recognizes_existing_phrase_templates``
    """
    p = tmp_path / "annotated.ttl"
    p.write_text(ANNOTATED)
    result = lint(p)
    assert result.exit_code == 0, result.output[-200:]
    assert "(no CNL annotations)" not in result.output


class Terminal(StringIO):
    """Standard input that has typed answers, and says that it is a terminal, so that lint asks its questions."""

    def isatty(self):
        return True


def test_the_lint_diff_shows_only_what_was_entered(tmp_path, monkeypatch, capsys):
    """
    ``lint_ontology`` ends with a diff of the statements that the answers add, and of nothing else

    ``CliRunner`` replaces standard input with one that is not a terminal, so the test calls the command directly.
    """
    p = tmp_path / "unlabelled.ttl"
    p.write_text(UNLABELLED)
    monkeypatch.setattr("sys.stdin", Terminal("my label\n"))
    args = ["-a", "lint_ontology", "--ontology-uri", "http://example.org/onto"]
    args += ["--ontology-namespace-baseuri", "http://example.org/onto#", str(p)]
    main.main(args, standalone_mode=False)
    _, diff = capsys.readouterr().out.split("##### Annotation graph diff: #####")
    changes = [
        line.strip() for line in diff.splitlines() if line.startswith(("+", "-"))
    ]
    assert any("<rdfs:label>my label</rdfs:label>" in line for line in changes)
    assert not [line for line in changes if line.startswith("- ")]
    about = [line for line in changes if "rdf:about" in line]
    assert len(about) == 1 and "http://example.org/onto#Unlabelled" in about[0]


UNDECLARED = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix : <http://example.org/onto#> .
<http://example.org/onto> a owl:Ontology ; owl:imports <http://example.org/imported> .
:A a owl:Class ; rdfs:label "a" .
:X owl:equivalentClass :Y .
"""


def test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes(
    tmp_path,
):
    """
    An RDF ontology that states an equivalence for an undeclared class is refused with an explanation

    **Issue:** #7

    ## What was wrong

    `owl_dsl.review` stopped with an unclear `ValueError` for an ontology that contains `:X owl:equivalentClass :Y`, "X and
    Y are the same class", but does not itself declare that `X` is a class. This is common in files that link two
    ontologies: the declarations are in the ontologies that the file imports.

    ## Why it happens

    `pyhornedowl` is py-horned-owl, the library that reads OWL files. In RDF, `owl:equivalentClass` is used for classes and
    also for datatypes, so version 2 of the library looks up what the left side is. It does not read imported ontologies,
    so it finds no declaration, and raises the `ValueError`. Only the left side matters: the file opens if `:X` is
    declared, and not if only `:Y` is.

    ## How it was resolved

    The defect is in py-horned-owl, so OWL_DSL does not change the ontology to work around it. `owl_dsl.load_ontology`,
    which every action uses, raises `PyHornedOWLImportClosureException` instead. Its message says how to avoid the error,
    and includes the text of the original one. Other errors are raised unchanged. Version 3 of py-horned-owl opens these
    files, so issue #22 (the upgrade) will remove the exception, and this test must then expect the file to open.

    ## What the test exercises

    It runs `lint_ontology` on a Turtle file that imports another ontology and declares neither `:X` nor `:Y`. Click's
    `CliRunner` catches the error of the command and keeps it in `result.exception`. The test expects the new exception
    there, with the file and the undeclared class in its message, and the original error as its cause.

    ## Debugging

    Fixed by `owl_dsl.load_ontology`, which raises `PyHornedOWLImportClosureException`.

    Replicating test:
    `tests/test_unhandled_input.py::test_actions_open_an_ontology_with_an_equivalence_between_undeclared_classes`
    """
    p = tmp_path / "undeclared.ttl"
    p.write_text(UNDECLARED)
    result = lint(p)
    error = result.exception
    assert isinstance(error, PyHornedOWLImportClosureException), repr(error)
    assert str(p) in str(error)
    assert "http://example.org/onto#X" in str(error)
    assert isinstance(error.__cause__, ValueError)


IMPORTED_PROPERTY = """Prefix(:=<http://example.org/onto#>)
Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)
Ontology(<http://example.org/onto>
Import(<http://example.org/imported>)
Declaration(Class(:A))
Declaration(Class(:B))
AnnotationAssertion(rdfs:label :A "a")
AnnotationAssertion(rdfs:label :B "b")
{declaration}
SubClassOf(:A {expression})
)
"""


def render_with_imported_property(tmp_path, expression, declaration=""):
    """
    Run the `render_class` action on the class A, whose definition uses the property `partOf`.

    expression: the class expression that A is a subclass of.
    declaration: the declaration and label of `partOf`. Without it, only the imported ontology could declare the property.
    """
    p = tmp_path / "imported_property.ofn"
    p.write_text(
        IMPORTED_PROPERTY.format(expression=expression, declaration=declaration)
    )
    args = ["-a", "render_class", "--by-id", "--class-reference", "A"]
    args += ["--ontology-uri", "http://example.org/onto"]
    args += ["--ontology-namespace-baseuri", "http://example.org/onto#", str(p)]
    return CliRunner().invoke(main, args)


@pytest.mark.parametrize(
    "expression",
    [
        "ObjectSomeValuesFrom(:partOf :B)",
        "ObjectIntersectionOf(:B ObjectSomeValuesFrom(:partOf :B))",
        "ObjectSomeValuesFrom(:partOf ObjectSomeValuesFrom(:partOf :B))",
    ],
    ids=["restriction", "intersection", "nested"],
)
def test_a_property_that_only_an_import_declares_raises_an_explanation(
    tmp_path, expression
):
    """
    A class that uses a property from an imported ontology is refused with an explanation

    py-horned-owl does not read imports, so it does not know the property. The message must name the property and the
    imported ontology, and say what to do. The error used to be only ``ValueError: Property IRI not found``.
    """
    error = render_with_imported_property(tmp_path, expression).exception
    assert isinstance(error, PyHornedOWLUndeclaredPropertyException), repr(error)
    assert error.property_iri == "http://example.org/onto#partOf"
    for part in (error.property_iri, "http://example.org/imported", "robot merge"):
        assert part in str(error)


def test_control_a_property_declared_in_the_file_is_worded(tmp_path):
    """The import alone causes no error. The property needs a declaration and a label (or phrases) in the file itself."""
    result = render_with_imported_property(
        tmp_path,
        "ObjectSomeValuesFrom(:partOf :B)",
        'Declaration(ObjectProperty(:partOf))\nAnnotationAssertion(rdfs:label :partOf "part of")',
    )
    assert result.exit_code == 0, repr(result.exception)
    assert "Part of a b" in result.output


PREFIXED_OFN = """Prefix(:=<http://example.org/onto#>)
Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)
Ontology(<http://example.org/onto>
Declaration(Class(:A))
Declaration(Class(:B))
Declaration(ObjectProperty(:partOf))
)
"""


def test_list_ontologies_reports_counts_and_prefixes(tmp_path):
    """
    `list_ontologies` prints the number of classes and properties of an ontology, and its prefixes

    **Issue:** #16

    ## What was wrong

    The action opened the ontology and counted its classes and properties, and then crashed for every file, before it
    printed anything: `AttributeError: 'builtins.PrefixMapping' object has no attribute 'get_prefixes'`.

    ## Why it happened

    A *prefix* is a short name for the start of an address, such as `rdfs:`. py-horned-owl, the library that reads OWL
    files, keeps the prefixes of a file in a `PrefixMapping` object. The action called its `get_prefixes` method, which
    does not exist in version 2.0.0. The object has no `.items()` method either.

    ## How it was resolved

    The action loops over the mapping itself, which yields pairs of a prefix and its namespace. The mapping is empty for
    Turtle and RDF/XML files, because py-horned-owl does not keep their prefixes. Only the counts are printed for them.

    ## What the test exercises

    It runs the action on a file in OWL functional syntax with two classes, one object property and two prefixes. It
    expects exit status 0, the three counts, and a line for each prefix.

    ## Debugging

    Fixed in `main` (`src/owl_dsl/cli.py`), which loops over `onto.prefix_mapping`.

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
