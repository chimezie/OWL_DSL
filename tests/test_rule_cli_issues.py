"""
Replicating tests for defects in the path from an ontology to rule sentences (`owl_dsl.render_rules`)

`owl_dsl.render_rules` compiles an ontology to Horn rules with FuXi and words each rule in English. These defects were
found on 2026-12-22, while checking whether those sentences can explain proofs over the same rules. No test ran the
command.

Each `xfail(strict=True)` test states the correct behaviour and currently fails; its docstring is the body of an issue.
When a defect is fixed, the test passes, strict mode reports that as a failure, and the marker is removed. The control
tests pass today.

1. `test_render_rules_words_the_rules_of_an_owl_file`: the command crashes on every ontology.
2. `test_a_subclass_rule_reads_as_an_english_sentence`: a stray variable appears in the sentence for a subclass rule.
3. `test_a_rule_with_an_existential_head_is_worded`: the conclusion of the rule is worded `None`.
4. `test_a_property_head_keeps_its_subject_after_a_property_body`: the conclusion does not say what it is about.

Built-ins, and rule bodies that mix classes and properties, are covered in `test_rule_renderer_n3_gaps.py`.
"""

from io import StringIO

import pyhornedowl
import pytest
from click.testing import CliRunner
from fuxi.Horn.HornRules import horn_from_n3
from rdflib import Graph

from owl_dsl.rule_cli import main
from owl_dsl.rule_renderer import RuleRenderer

BASE = "http://example.org/"
ONTOLOGY = """
@prefix : <http://example.org/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<http://example.org/> a owl:Ontology .
:Heart a owl:Class ; rdfs:label "heart" ; rdfs:subClassOf :Organ .
:Organ a owl:Class ; rdfs:label "organ" .
:Disease a owl:Class ; rdfs:label "disease" .
:locatedIn a owl:ObjectProperty ; rdfs:label "location" ; rdfs:domain :Disease .
"""


@pytest.fixture
def owl_file(tmp_path):
    """The ontology as RDF/XML, which owlready2, py-horned-owl and rdflib can all read."""
    path = tmp_path / "onto.owl"
    Graph().parse(data=ONTOLOGY, format="turtle").serialize(path, format="xml")
    return path


# --- 1. the command crashes -------------------------------------------------------------------------------------------


def test_control_the_renderer_accepts_a_py_horned_owl_ontology(owl_file):
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (rule,) = horn_from_n3(
        StringIO(
            f"@prefix : <{BASE}> . {{ ?x :locatedIn ?y }} => {{ ?x a :Disease }} ."
        )
    )
    assert (
        renderer.render_rule(rule)
        == "If ?x has ?y as their location, then ?x is a disease."
    )


@pytest.mark.xfail(
    strict=True,
    raises=TypeError,
    reason="rule_cli gives RuleRenderer an owlready2 ontology",
)
def test_render_rules_words_the_rules_of_an_owl_file(owl_file):
    """
    `owl_dsl.render_rules` crashes on every ontology: `TypeError: 'NoneType' object is not callable`

    **Severity:** High (the command cannot be used) · **Component:** `owl_dsl.rule_cli` (`main`)

    ## Summary

    The command loads the ontology, extracts the Horn rules, and then crashes before it words the first one. The
    renderer was moved to py-horned-owl, but the command still gives it an owlready2 ontology.

    ## Steps to reproduce

    Save this as `onto.ttl`, and convert it to RDF/XML (`onto.owl`), for example with rdflib:

    ```turtle
    @prefix : <http://example.org/> .
    @prefix owl: <http://www.w3.org/2002/07/owl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    <http://example.org/> a owl:Ontology .
    :Disease a owl:Class ; rdfs:label "disease" .
    :locatedIn a owl:ObjectProperty ; rdfs:label "location" ; rdfs:domain :Disease .
    ```
    ```bash
    owl_dsl.render_rules onto.owl
    ```

    ## Expected

    The rule and its sentence, of the form "If ?X has ?Y as their location, then ?X is a disease."

    ## Actual

    ```
    File "src/owl_dsl/renderer.py", in _get_all_property_iris
    TypeError: 'NoneType' object is not callable
    ```

    ## What the test exercises

    It runs the command on a small ontology with one domain axiom and one subclass axiom, and looks for the sentence for
    the domain axiom. (The command leaves subclass rules out by default.) The control gives `RuleRenderer` the same
    file, opened with py-horned-owl, and gets the right sentence.

    ## Root cause

    `main` opens the file with owlready2, because FuXi needs the rdflib graph that owlready2 offers, and passes the same
    object to `RuleRenderer`. `CNLRenderer.__init__` calls `get_object_properties()` on it, which is a py-horned-owl
    method. An owlready2 ontology returns `None` for an attribute that it does not know, hence the unclear message. The
    `--sqlite-file` option passes the same kind of object, so it should fail in the same way (not tested).

    ## How to fix

    Open the file with py-horned-owl for the renderer, as `owl_dsl.cli` does, and keep a separate rdflib graph for FuXi.
    Two points need care:

    * With `--sqlite-file` there is no OWL file for py-horned-owl to open. Either export the stored ontology first, or
      drop the option.
    * `resolve_definition_properties` reads the annotations from the ontology's rdflib graph when it is an owlready2
      ontology, and otherwise parses the file again (issue #5).

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. The test calls the command through Click's `CliRunner`, which captures standard input and
    output, so a console debugger such as `pdb` cannot be used inside it. `tests/debug_cues/check_render_rules_crash.py`
    runs the command directly instead, and re-checks every value below. Rerun until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_render_rules_words_the_rules_of_an_owl_file' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-22; search for the code shown if they have moved):

    1. **The wrong kind of ontology.** `src/owl_dsl/rule_cli.py:171`, `main`,
       `renderer = RuleRenderer(ontology, ontology_namespace_baseuri, verbose=verbose)`. No condition.
       - `type(ontology).__name__` → `'Ontology'` (owlready2) now, `'PyIndexedOntology'` after the fix.
       - `len(program)` → `2`: the rules have been extracted, so FuXi's part works.
       - After the fix: still fires.
    2. **The call that fails.** `src/owl_dsl/renderer.py:334`, `_get_all_property_iris`,
       `result.update(self.ontology.get_object_properties())`. No condition.
       - `self.ontology.get_object_properties` → `None` now, a method after the fix.
       - After the fix: still fires.

    ## Layers

    With this fixed, the command finishes, but some of its sentences are wrong. These are separate defects:

    1. Subclass rules, with `--no-skip-subclass-rules`: `test_a_subclass_rule_reads_as_an_english_sentence`.
    2. Bodies that mix classes and properties:
       `test_rule_renderer_n3_gaps.py::test_a_body_with_class_memberships_and_properties_is_a_conditional`.

    Replicating test: `tests/test_rule_cli_issues.py::test_render_rules_words_the_rules_of_an_owl_file`
    """
    result = CliRunner().invoke(main, [str(owl_file)], catch_exceptions=False)
    assert result.exit_code == 0
    assert any(
        line.startswith("If ?X has ?")
        and line.endswith(" as their location, then ?X is a disease.")
        for line in result.output.splitlines()
    )


# --- 2. subclass rules ------------------------------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason='the head of an "Every ..." rule keeps its variable',
)
def test_a_subclass_rule_reads_as_an_english_sentence(owl_file):
    """
    `RuleRenderer`: the sentence for a subclass rule contains a stray variable ("Every heart ?x is an organ.")

    **Severity:** Low (wording) · **Component:** `owl_dsl.rule_renderer` (`render_rule_component`)

    ## Summary

    A rule that says that one class is below another is worded "Every heart ?x is an organ." The variable does not
    belong there. This is the simplest kind of rule, and the most frequent one in an ontology's rules.
    `owl_dsl.render_rules` hides these rules by default, but `render_rule` and `--no-skip-subclass-rules` show them.

    ## Steps to reproduce

    With the ontology in this file, saved as `onto.owl`:

    ```python
    from io import StringIO
    import pyhornedowl
    from fuxi.Horn.HornRules import horn_from_n3
    from owl_dsl.rule_renderer import RuleRenderer

    renderer = RuleRenderer(pyhornedowl.open_ontology('onto.owl'), 'http://example.org/')
    rule, = horn_from_n3(StringIO('@prefix : <http://example.org/> . { ?x a :Heart } => { ?x a :Organ } .'))
    print(renderer.render_rule(rule))
    ```

    ## Expected

    `Every heart is an organ.`

    ## Actual

    `Every heart ?x is an organ.`

    ## What the test exercises

    It renders the rule above and compares the whole sentence.

    ## Root cause

    When the body is worded "Every ...", the subject has already been named, and the head must not repeat it. The branch
    of `render_rule_component` for properties does this, through `subject_prefix`. The branch for class membership
    always puts the variable first.

    ## How to fix

    Apply the same condition in the class-membership branch: name the subject only when the body is a conjunction, or a
    property atom. For a single property atom in the body ("If ?x has ?y as their location, then ?x is a disease.") the
    subject must stay, and `body_is_conjunction` is false there too. So the head needs to know whether the body was
    worded "Every ...", and not only whether it is a conjunction. The control test in this file guards that case.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. `tests/debug_cues/check_subclass_rule_sentence.py` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_a_subclass_rule_reads_as_an_english_sentence' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-22; search for the code shown if they have moved), both in
    `src/owl_dsl/rule_renderer.py`:

    1. **The head names the subject.** Line 210, `render_rule_component`, `f"{subject_terms} is "`. No condition.
       - `subject_terms` → `'?x'`, and `body_is_conjunction` → `False`.
       - After the fix: may still fire, but the variable is left out.
    2. **The two parts are joined.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition.
       - `body` → `'Every heart'`.
       - `head` → `'?x is an organ'` now, `'is an organ'` after the fix.
       - After the fix: still fires.

    Replicating test: `tests/test_rule_cli_issues.py::test_a_subclass_rule_reads_as_an_english_sentence`
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (rule,) = horn_from_n3(
        StringIO(f"@prefix : <{BASE}> . {{ ?x a :Heart }} => {{ ?x a :Organ }} .")
    )
    assert renderer.render_rule(rule) == "Every heart is an organ."


# --- 3. existential heads ---------------------------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="render_rule_component has no case for Exists",
)
def test_a_rule_with_an_existential_head_is_worded(owl_file):
    """
    `RuleRenderer`: a rule with an existential head is worded "Every heart None."

    **Severity:** Medium (the sentence loses the rule's conclusion) · **Component:** `owl_dsl.rule_renderer`
    (`render_rule_component`)

    ## Summary

    A rule can conclude that something exists: "every heart is located in some organ". In N3, the head then contains a
    blank node, and FuXi represents it as an `Exists`. The renderer does not know this kind of head, and writes `None`
    in its place, without an error. FuXi's translation from OWL drops such rules today, so only rules written in N3 show
    the defect. It will also affect ontologies once FuXi keeps their existentials.

    ## Steps to reproduce

    With the ontology in this file, saved as `onto.owl`:

    ```python
    from io import StringIO
    import pyhornedowl
    from fuxi.Horn.HornRules import horn_from_n3
    from owl_dsl.rule_renderer import RuleRenderer

    renderer = RuleRenderer(pyhornedowl.open_ontology('onto.owl'), 'http://example.org/')
    rule, = horn_from_n3(StringIO(
        '@prefix : <http://example.org/> . { ?x a :Heart } => { ?x :locatedIn _:y . _:y a :Organ } .'))
    print(renderer.render_rule(rule))
    ```

    ## Expected

    A sentence that states the conclusion, such as "Every heart has some organ as their location."

    ## Actual

    `Every heart None.`

    ## What the test exercises

    It renders the rule above. It checks that the sentence mentions the property and the class in the head, and does not
    contain `None`. The exact wording is left open.

    ## Root cause

    `render_rule_component` has a branch for `Uniterm` and one for `And`. An `Exists` matches neither, so the method
    ends without a `return`, and `render_rule` puts the resulting `None` into the sentence.

    ## How to fix

    Add a case for `Exists`. Its `formula` is a `Uniterm` or an `And`, and `declare` holds the blank nodes. Word a blank
    node by the class that the head gives it ("some organ"), as `CNLRenderer` words an existential restriction. Let any
    other component raise an error that names its type, so that a missing case cannot pass unnoticed.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. `tests/debug_cues/check_existential_head_sentence.py` re-checks every value below. Rerun
    until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_a_rule_with_an_existential_head_is_worded' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-22; search for the code shown if they have moved), both in
    `src/owl_dsl/rule_renderer.py`:

    1. **No branch matches.** Line 239, `render_rule_component`, `elif isinstance(rule_component, And):`. Condition:
       `not isinstance(rule_component, And)`.
       - `type(rule_component).__name__` → `'Exists'`.
       - After the fix: may no longer fire, if the new case comes first.
    2. **The missing conclusion.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition.
       - `head` → `None` now, a phrase after the fix.
       - After the fix: still fires.

    Replicating test: `tests/test_rule_cli_issues.py::test_a_rule_with_an_existential_head_is_worded`
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    n3 = f"@prefix : <{BASE}> . {{ ?x a :Heart }} => {{ ?x :locatedIn _:y . _:y a :Organ }} ."
    (rule,) = horn_from_n3(StringIO(n3))
    sentence = renderer.render_rule(rule)
    assert "None" not in sentence and "location" in sentence and "organ" in sentence


# --- 4. property heads after a property body --------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="the head of a rule with a single property atom in its body loses its subject",
)
@pytest.mark.parametrize(
    "head, conclusion",
    [
        ("?x :near ?y", "?x has ?y as their near"),
        ("?y :near ?x", "?y has ?x as their near"),
    ],
    ids=["same-direction", "inverse"],
)
def test_a_property_head_keeps_its_subject_after_a_property_body(
    owl_file, head, conclusion
):
    """
    `RuleRenderer`: a rule from one property to another loses its subject ("If ?x has ?y as their location, then has ...")

    **Severity:** Medium (the sentence is ambiguous) · **Component:** `owl_dsl.rule_renderer` (`render_rule_component`)

    ## Summary

    When a rule has one property atom in its body and one in its head, the conclusion does not name its subject. Subproperty
    axioms and inverse properties give rules of this form. For an inverse, the reader takes the wrong subject from the
    condition, so the sentence says something else than the rule.

    ## Steps to reproduce

    With the ontology in this file, saved as `onto.owl`:

    ```python
    from io import StringIO
    import pyhornedowl
    from fuxi.Horn.HornRules import horn_from_n3
    from owl_dsl.rule_renderer import RuleRenderer

    renderer = RuleRenderer(pyhornedowl.open_ontology('onto.owl'), 'http://example.org/')
    for head in ('?x :near ?y', '?y :near ?x'):
        rule, = horn_from_n3(StringIO(
            f'@prefix : <http://example.org/> . {{ ?x :locatedIn ?y }} => {{ {head} }} .'))
        print(renderer.render_rule(rule))
    ```

    ## Expected

    ```
    If ?x has ?y as their location, then ?x has ?y as their near.
    If ?x has ?y as their location, then ?y has ?x as their near.
    ```

    ## Actual

    ```
    If ?x has ?y as their location, then has ?y as their near.
    If ?x has ?y as their location, then has ?x as their near.
    ```

    ## What the test exercises

    It renders both rules, and compares each whole sentence. (`:near` has no label, so its name is used.)

    ## Root cause

    The property branch of `render_rule_component` names the subject of a head only when `body_is_conjunction` is true. The
    subject may be left out only after "Every ...", and a single property atom is not worded that way.

    ## How to fix

    This is the counterpart of `test_a_subclass_rule_reads_as_an_english_sentence`. The head needs to know whether the body
    was worded "Every ...", and not whether it is a conjunction. The same condition corrects both branches.

    The tempting fix is to name the subject in every head. It passes this test, but turns "Every Web Slinger has flying as
    their means of locomotion." into "Every Web Slinger ?x has ...". `tests/test_introspective_rule_rendering.py` guards
    against that.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. `tests/debug_cues/check_property_head_subject.py` re-checks every value below, for the first
    rule. Rerun until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_a_property_head_keeps_its_subject_after_a_property_body' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of commit 3dd653a; search for the code shown if they have moved), both in
    `src/owl_dsl/rule_renderer.py`:

    1. **The subject is left out.** Line 226, `render_rule_component`, `subject_prefix = (`. Condition:
       `not rendering_body`, which selects the head.
       - `subject.n3()` → `'?x'`, and `body_is_conjunction` → `False`.
       - After the fix: may still fire, but `subject_prefix` becomes `'?x '`.
    2. **The two parts are joined.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition.
       - `body` → `'?x has ?y as their location'`.
       - `head` → `'has ?y as their near'` now, `'?x has ?y as their near'` after the fix.
       - After the fix: still fires.

    Replicating test: `tests/test_rule_cli_issues.py::test_a_property_head_keeps_its_subject_after_a_property_body`
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (rule,) = horn_from_n3(
        StringIO(f"@prefix : <{BASE}> . {{ ?x :locatedIn ?y }} => {{ {head} }} .")
    )
    assert (
        renderer.render_rule(rule)
        == f"If ?x has ?y as their location, then {conclusion}."
    )
