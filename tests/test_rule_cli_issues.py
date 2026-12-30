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

    **Severity:** High (the command cannot be used) · **Component:** `owl_dsl.rule_cli` (`main`) · **Issue:** #20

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

    Two libraries can open an ontology, and their objects are not interchangeable. FuXi, which extracts the rules,
    needs the rdflib graph that *owlready2* offers. `RuleRenderer`, which words them, needs an ontology of
    *py-horned-owl*. `main` in `src/owl_dsl/rule_cli.py` opens the file once, with owlready2, and gives that object to
    both. This is the defect.

    The renderer then calls `get_object_properties()`, a method that only py-horned-owl has. For a name that it does
    not know, owlready2 returns `None` and does not raise an error. The program therefore calls `None`, and the message
    does not say that a method is missing.

    `--sqlite-file` passes the same kind of object, and fails in the same way. No test covers it.

    ## How the failure appears

    The test runs the command through Click's `CliRunner`, with `catch_exceptions=False`, so the `TypeError` itself is
    the failure. It is raised in `renderer.py`, while the renderer is created, but its cause is in `rule_cli.py`.

    ## How to fix

    In `rule_cli.py`, open the file with py-horned-owl as well, as `owl_dsl.cli` does, and give that ontology to
    `RuleRenderer`. Keep the owlready2 one for FuXi. Two points need care:

    * With `--sqlite-file` there is no OWL file for py-horned-owl to open. Either export the stored ontology first, or
      drop the option.
    * `resolve_definition_properties`, on the next line, also receives the ontology. It reads the annotations from the
      rdflib graph of an owlready2 ontology, and otherwise reads the file again (issue #5).

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure. `pdb` cannot be
    used inside `CliRunner`, because it captures the terminal. `tests/debug_cues/check_render_rules_crash.py` checks
    the breakpoints below, and their main values, again. Rerun the test until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_render_rules_words_the_rules_of_an_owl_file' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown.

    1. **The renderer is given the wrong kind of ontology.** `src/owl_dsl/rule_cli.py:171`, `main`,
       `renderer = RuleRenderer(ontology, ontology_namespace_baseuri, verbose=verbose)`. No condition. The fix belongs
       here.
       - `len(program)` is `2`: the rules have been extracted, so FuXi's part works.
       - `type(ontology)` is owlready2's `Ontology`. **This is the defect.** After the fix, the renderer receives a
         `PyIndexedOntology`.
       - After the fix: still stops.
    2. **The call that fails.** `src/owl_dsl/renderer.py:336`, `_get_all_property_iris`,
       `result.update(self.ontology.get_object_properties())`. No condition. This line only shows the defect.
       - `self.ontology.get_object_properties` is `None` now, and a method after the fix.
       - `self.ontology.no_such_name` is also `None` now. owlready2 gives this answer for any unknown name, which
         explains the unclear message.
       - After the fix: still stops, but does not raise.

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

    **Severity:** Low (wording) · **Component:** `owl_dsl.rule_renderer` (`render_rule_component`) · **Issue:** #17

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

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    Whether the head should name its subject depends on how the body is worded:

    * one class membership: "Every heart ...". The subject has been named, and the head must not repeat it.
    * several conditions: "If ... and ..., then". The head starts a new clause, and needs its subject.
    * one property statement: "If ?x has ?y ..., then". The head needs its subject here too.

    `render_rule_component` words a head that is a class membership on line 210, and always puts the variable first.
    That is wrong in the first case, which is this rule. The parameter `body_is_conjunction` does not help: it says
    whether the body has several conditions, so it is `False` in the first case and in the third.

    ## How the failure appears

    The test fails with an `AssertionError` that shows the expected and the actual sentence. No error is raised in the
    renderer.

    ## How to fix

    The head needs to know whether the body was worded "Every ...". `render_rule` knows the body, so it can pass that
    on, and line 210 can leave the subject out. The same information corrects issue #18
    (`test_a_property_head_keeps_its_subject_after_a_property_body`), where the subject is missing.

    The tempting fix is to name the subject only if `body_is_conjunction` is true. It passes this test, but gives "If
    ?x has ?y as their location, then is a disease." for the third case.
    `test_control_the_renderer_accepts_a_py_horned_owl_ontology` guards against that.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure.
    `tests/debug_cues/check_subclass_rule_sentence.py` checks the breakpoints below, and their main values, again.
    Rerun the test until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_a_subclass_rule_reads_as_an_english_sentence' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/rule_renderer.py`. `render_rule` words the head first.

    1. **The head names the subject.** Line 210, `render_rule_component`, `f"{subject_terms} is "`. No condition.
       - `subject_terms` is `'?x'`, the stray variable. **This is the defect**: the line adds it in every case.
       - `body_is_conjunction` is `False`. This is all that the head knows about the body, and it is not enough.
       - After the fix: may still stop, but the variable is left out of the text.
    2. **The two parts are joined.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition.
       - `body` is `'Every heart'`, now and after the fix. It has named the subject.
       - `head` is `'?x is an organ'` now, which names it again, and `'is an organ'` after the fix.
       - After the fix: still stops.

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
    (`render_rule_component`) · **Issue:** #19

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

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    The head of this rule speaks of something that it does not name: "some organ". In N3 this is a blank node, `_:y`,
    and FuXi gives such a head as an `Exists`. `render_rule_component` has a branch for a single statement (`Uniterm`)
    and one for several (`And`). An `Exists` matches neither, so the method ends without a `return`, and Python returns
    `None`. This is the defect. `render_rule` then writes that `None` into the sentence, so no error is raised.

    ## How the failure appears

    The test fails with an `AssertionError` that shows "None" in the sentence.

    ## How to fix

    `render_rule_component` needs a branch for `Exists`, which is in `fuxi.Horn.PositiveConditions`:

    * Its `formula` is a `Uniterm` or an `And`, and its `declare` holds the blank nodes.
    * Word a blank node by the class that the head gives it ("some organ"), as `CNLRenderer` words an existential
      restriction. Decide what to write if the head gives it no class.
    * After "Every heart", the head must not name `?x` again (issue #17).
    * Let any other component raise an error that names its type, so that a missing branch cannot pass unnoticed.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure.
    `tests/debug_cues/check_existential_head_sentence.py` checks the breakpoints below, and their main values, again.
    Rerun the test until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_a_rule_with_an_existential_head_is_worded' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/rule_renderer.py`.

    1. **No branch matches.** Line 239, `render_rule_component`, `elif isinstance(rule_component, And):`. Condition:
       `not isinstance(rule_component, And)`. This is the last kind that the method knows.
       - `type(rule_component).__name__` is `'Exists'`.
       - `rule_component.formula` is an `And` of two statements about the same unnamed thing. This is the conclusion
         that must reach the sentence.
       - `rule_component.declare` is a set with one blank node. FuXi makes up its long name, which must not appear in
         the sentence.
       - Step over the line. The method ends, and returns `None` to the caller. **This is the defect.**
       - After the fix: no longer stops, if the new branch comes before this line.
    2. **The missing conclusion.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition. This line
       only shows the defect.
       - `body` is `'Every heart'`, now and after the fix.
       - `head` is `None` now. After the fix, it is a phrase, such as `'has some organ as their location'`.
       - After the fix: still stops.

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
    · **Issue:** #18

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

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    Whether the head should name its subject depends on how the body is worded:

    * one class membership: "Every heart ...". The subject has been named, and the head must not repeat it.
    * several conditions: "If ... and ..., then". The head starts a new clause, and needs its subject.
    * one property statement: "If ?x has ?y ..., then". The head needs its subject here too.

    `render_rule_component` words a head that is a property statement on lines 226 to 230, and names the subject only
    if `body_is_conjunction` is true. That parameter says whether the body has several conditions. It is `False` in the
    first case, where the subject should be left out, but also in the third, which is this rule. This is the defect.

    ## How the failure appears

    The test fails with an `AssertionError` that shows the expected and the actual sentence. No error is raised in the
    renderer.

    ## How to fix

    This is the counterpart of `test_a_subclass_rule_reads_as_an_english_sentence` (issue #17). The head needs to know
    whether the body was worded "Every ...", and not whether it is a conjunction. `render_rule` knows the body, so it
    can pass that on. The same information corrects both kinds of head.

    The tempting fix is to name the subject in every head. It passes this test, but turns "Every Web Slinger has flying
    as their means of locomotion." into "Every Web Slinger ?slinger has ...". `test_rule_rendering` in
    `tests/test_introspective_rule_rendering.py` guards against that.

    ## Debugging

    ### How to run it

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with
    `--runxfail` under *Additional Arguments*, so that the `xfail` marker does not hide the failure. The test runs
    twice, as `[same-direction]` and `[inverse]`; the values are those of the first.
    `tests/debug_cues/check_property_head_subject.py` checks the breakpoints below, and their main values, again. Rerun
    the test until it passes:

        until uv run pytest 'tests/test_rule_cli_issues.py::test_a_property_head_keeps_its_subject_after_a_property_body' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    ### Breakpoints

    The line numbers are those of commit 89b6fdf. They move as you edit, so search for the code shown. Both are in
    `src/owl_dsl/rule_renderer.py`.

    1. **The subject is left out.** Line 226, `render_rule_component`, `subject_prefix = (`. Condition:
       `not rendering_body`, which selects the head.
       - `subject` is the variable `x`: the subject is known at this point.
       - `body_is_conjunction` is `False`, and the statement uses it to decide. **This is the defect.**
       - Step over the statement. `subject_prefix` is `''` now, and `'?x '` after the fix.
       - After the fix: may still stop.
    2. **The two parts are joined.** Line 111, `render_rule`, `if body.startswith("Every ")`. No condition.
       - `body` is `'?x has ?y as their location'`, now and after the fix. It does not start with "Every ", so the
         sentence will be "If ..., then ...".
       - `head` is `'has ?y as their near'` now, without a subject, and `'?x has ?y as their near'` after the fix. For
         `[inverse]` it is `'has ?x as their near'` now, where a reader would take the wrong subject.
       - After the fix: still stops.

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
