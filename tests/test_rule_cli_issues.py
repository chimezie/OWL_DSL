"""
Replicating tests for defects in the path from an ontology to rule sentences (`owl_dsl.render_rules`)

`owl_dsl.render_rules` compiles an ontology to Horn rules with FuXi and words each rule in English. These defects were
found on 2026-12-22, while checking whether those sentences can explain proofs over the same rules. No test ran the
command.

Each `xfail(strict=True)` test states the correct behaviour and currently fails; its docstring is the body of an issue.
When a defect is fixed, the test passes, strict mode reports that as a failure, and the marker is removed. The other
tests pass, and guard the defects that are fixed.

1. `test_render_rules_words_the_rules_of_an_owl_file` (issue #20, open): the command crashes on every ontology.
2. `test_a_subclass_rule_reads_as_an_english_sentence` (issue #17, fixed): a stray variable appeared in the sentence for
   a subclass rule.
3. `test_a_rule_with_an_existential_head_is_worded` (issue #19, fixed): the conclusion of the rule was worded `None`.
   `test_an_unknown_rule_component_raises_an_error` guards against the same mistake for other kinds of conclusion.
4. `test_a_property_head_keeps_its_subject_after_a_property_body` (issue #18, fixed): the conclusion did not say what it
   is about.
5. `test_a_conclusion_about_something_else_is_a_conditional` (fixed): "Every heart ..." went on with a conclusion about
   something other than the heart.
6. `test_every_is_not_used_if_it_hides_what_the_rule_is_about` (fixed): "Every ..." left a variable unexplained, or made
   a rule about one thing sound like a rule about all of its kind.

Built-ins, and rule bodies that mix classes and properties, are covered in `test_rule_renderer_n3_gaps.py`.
"""

from io import StringIO

import pyhornedowl
import pytest
from click.testing import CliRunner
from fuxi.Horn.HornRules import horn_from_n3
from fuxi.Horn.PositiveConditions import Or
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

    The failure happens in the test process. In PyCharm, debug the pytest configuration for this test, with `--runxfail`
    under *Additional Arguments*, so that the `xfail` marker does not hide the failure. `pdb` cannot be used inside
    `CliRunner`, because it captures the terminal. Rerun the test until it passes:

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


def test_a_subclass_rule_reads_as_an_english_sentence(owl_file):
    """
    `RuleRenderer`: the sentence for a subclass rule contained a stray variable ("Every heart ?x is an organ.")

    **Issue:** #17 (fixed)

    ## What was wrong

    A rule that says that one class is below another was worded "Every heart ?x is an organ." The variable does not
    belong there. This is the simplest kind of rule, and the most frequent one in an ontology's rules.

    ## Why it happened

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    Whether the head should name its subject depends on how the body is worded. "Every heart ..." has named the subject
    already, and the head must not repeat it. After "If ..., then", a new clause starts, and it needs its subject.

    `render_rule_component` always put the variable first in a head that is a class membership. It could not do better,
    because it was told only whether the body has several conditions, and not whether the body names the subject.

    ## What the test exercises

    It renders `{ ?x a :Heart } => { ?x a :Organ }`, and compares the whole sentence.
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (rule,) = horn_from_n3(
        StringIO(f"@prefix : <{BASE}> . {{ ?x a :Heart }} => {{ ?x a :Organ }} .")
    )
    assert renderer.render_rule(rule) == "Every heart is an organ."


# --- 3. existential heads ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rule, sentence",
    [
        (
            "{ ?x a :Heart } => { ?x :locatedIn _:y . _:y a :Organ }",
            "Every heart has some organ as their location.",
        ),
        (
            "{ ?x :locatedIn ?z } => { ?x :near _:y . _:y a :Organ }",
            "If ?x has ?z as their location, then ?x has some organ as their near.",
        ),
        (
            "{ ?x a :Heart } => { ?x :locatedIn _:y }",
            "Every heart has something as their location.",
        ),
        (
            "{ ?x a :Heart } => { ?x :locatedIn _:y . _:y a :Organ . _:y :near _:z . _:z a :Disease }",
            "Every heart has some organ as their location and some organ has some disease as their near.",
        ),
        (
            "{ ?x a :Heart } => { _:y a :Organ }",
            "If ?x is a heart, then there is some organ.",
        ),
        (
            "{ ?x a :Heart } => { ?x a :Organ . _:y a :Disease }",
            "Every heart is an organ and there is some disease.",
        ),
    ],
    ids=[
        "class",
        "conditional",
        "no-class",
        "two-unnamed",
        "only-a-class",
        "not-mentioned",
    ],
)
def test_a_rule_with_an_existential_head_is_worded(owl_file, rule, sentence):
    """
    `RuleRenderer`: a rule with an existential head was worded "Every heart None."

    **Issue:** #19 (fixed)

    ## What was wrong

    A rule can conclude that something exists: "every heart is located in some organ". The renderer wrote `None` in the
    place of such a conclusion, without an error. FuXi's translation from OWL drops these rules today, so only rules
    written in N3 showed the defect.

    ## Why it happened

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    The head of this rule speaks of something that it does not name: "some organ". In N3 this is a blank node, `_:y`,
    and FuXi gives such a head as an `Exists`. `render_rule_component` had no branch for it. The method ended without a
    `return`, so Python returned `None`, and `render_rule` wrote that into the sentence.

    ## What the test exercises

    It renders rules whose heads speak of something unnamed, and compares each whole sentence: with a class for the
    unnamed thing, after an "If ..." body, without a class, with two unnamed things, with nothing but the class, and
    with an unnamed thing that no other statement mentions.
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (clause,) = horn_from_n3(StringIO(f"@prefix : <{BASE}> . {rule} ."))
    assert renderer.render_rule(clause) == sentence


def test_an_unknown_rule_component_raises_an_error(owl_file):
    """
    `RuleRenderer`: a part of a rule that the renderer does not know was worded `None`

    **Issue:** #19 (fixed)

    ## What was wrong, and why

    `render_rule_component` returned `None` for every kind of rule component without a branch of its own, so the
    sentence lost that part without an error. Issue #8 (built-ins) and issue #19 (`Exists`) both arose in this way.

    ## What the test exercises

    It gives the renderer a disjunction (`Or`), which has no wording, and expects an error that names it.
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    with pytest.raises(NotImplementedError, match="Or"):
        renderer.render_rule_component(Or([]))


# --- 4. property heads after a property body --------------------------------------------------------------------------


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
    `RuleRenderer`: a rule from one property to another lost its subject ("If ?x has ?y as their location, then has ...")

    **Issue:** #18 (fixed)

    ## What was wrong

    When a rule had one property statement in its body and one in its head, the conclusion did not name its subject.
    Subproperty axioms and inverse properties give rules of this form. For an inverse, the reader took the wrong subject
    from the condition, so the sentence said something else than the rule.

    ## Why it happened

    This is the counterpart of `test_a_subclass_rule_reads_as_an_english_sentence`, which explains when the *head* of a
    rule (its conclusion) should name its subject.

    `render_rule_component` named the subject of a property statement in a head only if the *body* (the conditions) had
    several conditions. A body with a single condition can be a class membership, "Every heart ...", after which the
    subject should be left out. It can also be a property statement, "If ?x has ?y ..., then", after which the subject
    is needed. The two were not told apart.

    ## What the test exercises

    It renders a rule whose head has the same subject as its body, and one whose head has the inverse direction. It
    compares each whole sentence. (`:near` has no label, so its name is used.)
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (rule,) = horn_from_n3(
        StringIO(f"@prefix : <{BASE}> . {{ ?x :locatedIn ?y }} => {{ {head} }} .")
    )
    assert (
        renderer.render_rule(rule)
        == f"If ?x has ?y as their location, then {conclusion}."
    )


# --- 5. conclusions about something else ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "head, conclusion",
    [
        (":Organ :near ?x", "organ has ?x as their near"),
        (":Organ a :Disease", "organ is a disease"),
        (
            "?x a :Organ . :Organ :near ?x",
            "?x is an organ and organ has ?x as their near",
        ),
    ],
    ids=["property", "class-membership", "one-of-several"],
)
def test_a_conclusion_about_something_else_is_a_conditional(owl_file, head, conclusion):
    """
    `RuleRenderer`: "Every heart ..." went on with a conclusion that is not about the heart

    **Issue:** none. It was found while issues #17 and #18 were being fixed, and is fixed with them.

    ## What was wrong

    The rule "if ?x is a heart, then the organ is near ?x" was worded "Every heart has ?x as their near." This is false:
    it is the organ that has it. When the subject was no longer left out, the sentence became "Every heart organ has ?x
    as their near.", which is not English, and does not say what `?x` is.

    ## Why it happened

    A *rule* such as `{ ?x a :Heart } => { ?x a :Organ }` has a *body*, the conditions before the arrow, and a *head*,
    the conclusion after it. The library FuXi reads the rule, and `RuleRenderer` words it: `render_rule_component`
    words one part at a time, and `render_rule` joins the text of the body and the text of the head into a sentence.

    If the body is a single class membership, the sentence began with "Every heart", whatever the head was about. This
    form suits only a head that says something about each heart, because "heart" becomes the subject of the sentence.
    `render_rule` looked at the body alone when it chose the form.

    ## What the test exercises

    It renders rules with the body `?x a :Heart` and a head that is about `:Organ`: a property statement, a class
    membership, and two statements of which only one is about `?x`. It expects the form "If ?x is a heart, then ...",
    and compares each whole sentence. `test_a_subclass_rule_reads_as_an_english_sentence` covers a head about `?x`.
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (rule,) = horn_from_n3(
        StringIO(f"@prefix : <{BASE}> . {{ ?x a :Heart }} => {{ {head} }} .")
    )
    assert renderer.render_rule(rule) == f"If ?x is a heart, then {conclusion}."


# --- 6. rules that "Every ..." does not suit --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rule, sentence",
    [
        (
            "{ ?x a :Heart } => { ?x :near ?x }",
            "If ?x is a heart, then ?x has ?x as their near.",
        ),
        (
            "{ ?x a :Heart } => { ?x :locatedIn _:y . _:y a :Organ . _:y :near ?x }",
            "If ?x is a heart, then ?x has some organ as their location and some organ has ?x as their near.",
        ),
        (
            "{ :Heart a :Organ } => { :Heart :near :Organ }",
            "If heart is an organ, then heart has organ as their near.",
        ),
    ],
    ids=["reflexive", "mentioned-by-something-unnamed", "individual"],
)
def test_every_is_not_used_if_it_hides_what_the_rule_is_about(owl_file, rule, sentence):
    """
    `RuleRenderer`: "Every ..." hid what a rule is about

    **Issue:** none. It was found while issues #17 to #19 were being fixed, and is fixed with them.

    ## What was wrong

    * `{ ?x a :Heart } => { ?x :near ?x }` was worded "Every heart has ?x as their near." The sentence does not say what
      `?x` is.
    * `{ :Heart a :Organ } => { :Heart :near :Organ }` was worded "Every organ has organ as their near." This is false:
      the rule is only about `:Heart`, and not about every organ.

    ## Why it happened

    "Every heart ..." takes the place of the variable `?x`, so `?x` must not occur in the rest of the sentence. It also
    speaks of all hearts, so it suits only a body about a variable, and not one about a particular thing. The renderer
    checked neither when it chose this form.

    ## What the test exercises

    It renders the two rules above, and one in which something unnamed refers back to `?x`. It expects the form "If ...,
    then ...", and compares each whole sentence.
    """
    renderer = RuleRenderer(pyhornedowl.open_ontology(str(owl_file)), BASE)
    (clause,) = horn_from_n3(StringIO(f"@prefix : <{BASE}> . {rule} ."))
    assert renderer.render_rule(clause) == sentence
