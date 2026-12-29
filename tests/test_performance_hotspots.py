"""
Replicating tests for the hot spots found while profiling OWL_DSL on `ro.owl` and `uberon-base.owl` (2026-12-20)

Each `xfail(strict=True)` test states the correct behaviour and currently fails. When a defect is fixed, the test passes,
strict mode reports that as a failure, and the marker is removed. The control tests pass today, and must still pass
after the fixes. The number of the GitHub issue is beside each test.

1. `test_spacy_model_is_loaded_once` (issue #2)
2. `test_entity_lists_are_not_rebuilt_for_each_property` (issue #3)
3. `test_annotations_are_read_from_non_rdf_serializations` (issue #5)

A fourth hot spot, issue #4 (indexes), shows only as time on a large ontology. It has no test;
`tests/debug_cues/measure_open_without_indexes.py` measures it instead.
"""

from collections import Counter

import pyhornedowl
import pytest
from rdflib import Graph

from owl_dsl import _get_nlp
from owl_dsl.annotations import resolve_definition_properties
from owl_dsl.renderer import CNLRenderer

NS = "http://example.org/onto#"
PART_OF = NS + "partOf"
MY_DEFINITION = NS + "myDefinition"


# --- 1. the spaCy model -----------------------------------------------------------------------------------------------


@pytest.mark.requires_nlp
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="_get_nlp() loads the spaCy model on every call",
)
def test_spacy_model_is_loaded_once():
    """
    `_get_nlp()` loads the spaCy model again for every new term

    **Component:** `owl_dsl` (`_get_nlp`) · **Issue:** #2

    ## What the test exercises

    It calls `_get_nlp()` twice, and expects the same model object both times. It is skipped if the model is not
    installed.

    ## How to fix

    Remember the outcome of the first call, whether that is a model or `None`, and return it from then on.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. `tests/debug_cues/check_spacy_model_reloaded.py` re-checks every value below. Rerun until
    it passes:

        until uv run pytest 'tests/test_performance_hotspots.py::test_spacy_model_is_loaded_once' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoint (line as of 2026-12-28; search for the code shown if it has moved):

    1. **The model is loaded.** `src/owl_dsl/__init__.py:38`, `_get_nlp`, `return spacy.load("en_core_web_sm")`. No
       condition. It stops twice now, once for each call. Look at the second stop.
       - `_nlp_loaded` → `False`, and `globals()['nlp']` → `None`: nothing was remembered from the first call.
       - After the fix: fires once only. The second stop no longer happens.

    Replicating test: `tests/test_performance_hotspots.py::test_spacy_model_is_loaded_once`
    """
    first = _get_nlp()
    if first is None:
        pytest.skip("spaCy or its en_core_web_sm model is not installed")
    assert _get_nlp() is first


# --- 2. the lists of entities -----------------------------------------------------------------------------------------


class CountingOntology:
    """
    A real py-horned-owl ontology that also counts the calls made to each of its methods.

    ontology: the ontology that answers every call.
    """

    def __init__(self, ontology):
        self.ontology = ontology
        self.calls = Counter()

    def __getattr__(self, name):
        member = getattr(self.ontology, name)
        if not callable(member):
            return member

        def counted(*args, **kwargs):
            self.calls[name] += 1
            return member(*args, **kwargs)

        return counted


def ontology_with_properties(count: int) -> CountingOntology:
    """
    Build an ontology whose class `:A` has one existential restriction on each of its properties.

    count: the number of object properties (`:p0`, `:p1`, ...).
    """
    properties = "\n".join(
        f"Declaration(ObjectProperty(:p{n}))\n"
        f'AnnotationAssertion(rdfs:label :p{n} "relation {n}")\n'
        f"SubClassOf(:A ObjectSomeValuesFrom(:p{n} :B))"
        for n in range(count)
    )
    return CountingOntology(
        pyhornedowl.open_ontology(
            f"""Prefix(:=<{NS}>)
Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)
Ontology(<http://example.org/onto>
Declaration(Class(:A))
Declaration(Class(:B))
AnnotationAssertion(rdfs:label :A "a")
AnnotationAssertion(rdfs:label :B "b")
{properties}
)""",
            "ofn",
        )
    )


def entity_list_calls(count: int) -> dict[str, int]:
    """
    Render `:A`, and return how often the renderer asked for each complete list of entities.

    count: the number of properties used in the definition of `:A`.
    """
    ontology = ontology_with_properties(count)
    sentence = CNLRenderer(ontology, NS, verbose=False).handle_owl_class(NS + "A")
    assert all(
        f"relation {n}" in sentence for n in range(count)
    )  # every property was rendered
    return {
        name: ontology.calls[name]
        for name in (
            "get_classes",
            "get_object_properties",
            "get_data_properties",
            "get_annotation_properties",
        )
    }


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="the renderer lists every entity again for each property",
)
def test_entity_lists_are_not_rebuilt_for_each_property():
    """
    `CNLRenderer` lists every class and property of the ontology again for each property that it renders

    **Component:** `owl_dsl.renderer` (`_get_entity_by_iri`) · **Issue:** #3

    ## What the test exercises

    It renders a class with 2 properties and a class with 20, and counts the calls to the four methods that list all
    entities. The counts must be the same. They grow now: `get_classes` is called 2 and 20 times, and
    `get_data_properties` 5 and 41 times. The wrapper only counts; a real ontology answers each call.

    ## How to fix

    Two places need the change, and the test fails until both are done:

    1. `_get_entity_by_iri` builds the set of known IRIs on each cache miss. Build it once for each renderer.
    2. The `is_data_prop` test in `extract_definitional_phrases` lists the data properties each time. Keep them as a
       set too.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. `tests/debug_cues/check_entity_iri_set_rebuilt.py` re-checks every value below. Rerun
    until it passes:

        until uv run pytest 'tests/test_performance_hotspots.py::test_entity_lists_are_not_rebuilt_for_each_property' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in
    `src/owl_dsl/renderer.py`:

    1. **The set is built again.** Line 736, `_get_entity_by_iri`, `known.update(self.ontology.get_classes())`.
       Condition: `len(self._entity_by_iri) == 1`, which skips the first, legitimate build.
       - `len(self._entity_by_iri)` → `1`: one property is cached already, but the set it was found in was discarded.
       - `self.ontology.calls['get_classes']` → `1`, and this line is about to make it 2.
       - After the fix: no longer fires with this condition.
    2. **The data properties are listed again.** Line 930, `extract_definitional_phrases`,
       `is_data_prop = prop_iri in self.ontology.get_data_properties()`. Condition: `len(self._entity_by_iri) == 2`.
       - `self.ontology.calls['get_data_properties']` → `4` now. After the fix it stays the same at every stop.
       - After the fix: may still fire, but it reads the stored set.

    ## Layers

    With only the first place fixed, the test still fails, and only the `get_data_properties` counts differ.

    Replicating test: `tests/test_performance_hotspots.py::test_entity_lists_are_not_rebuilt_for_each_property`
    """
    assert entity_list_calls(20) == entity_list_calls(2)


# --- 3. the OWL_DSL annotations ---------------------------------------------------------------------------------------

# A property with all three templates (the renderer needs all three), and an ontology annotation that names a custom
# definition property.
ONTOLOGY_OFN = f"""Prefix(:=<{NS}>)
Prefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)
Prefix(owl_dsl:=<http://purl.org/ontology-dsl#>)
Ontology(<http://example.org/onto>
Annotation(owl_dsl:OWL_DSL_000005 :myDefinition)
Declaration(Class(:A))
Declaration(Class(:B))
Declaration(ObjectProperty(:partOf))
Declaration(AnnotationProperty(:myDefinition))
Declaration(AnnotationProperty(owl_dsl:OWL_DSL_000001))
Declaration(AnnotationProperty(owl_dsl:OWL_DSL_000002))
Declaration(AnnotationProperty(owl_dsl:OWL_DSL_000003))
Declaration(AnnotationProperty(owl_dsl:OWL_DSL_000005))
AnnotationAssertion(rdfs:label :A "a")
AnnotationAssertion(rdfs:label :B "b")
AnnotationAssertion(rdfs:label :partOf "part of")
AnnotationAssertion(owl_dsl:OWL_DSL_000001 :partOf "is a component of {{}}")
AnnotationAssertion(owl_dsl:OWL_DSL_000002 :partOf "are components of {{}}")
AnnotationAssertion(owl_dsl:OWL_DSL_000003 :partOf "What is {{}} a component of?")
SubClassOf(:A ObjectSomeValuesFrom(:partOf :B))
)
"""

# The same kind of ontology annotation, but its value is an RDF list of two definition properties.
ONTOLOGY_WITH_LIST_TTL = f"""
@prefix : <{NS}> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix owl_dsl: <http://purl.org/ontology-dsl#> .
owl_dsl:OWL_DSL_000005 a owl:AnnotationProperty .
:myDefinition a owl:AnnotationProperty .
:otherDefinition a owl:AnnotationProperty .
<http://example.org/onto> a owl:Ontology ; owl_dsl:OWL_DSL_000005 ( :myDefinition :otherDefinition ) .
"""


@pytest.fixture
def ontology_files(tmp_path):
    """The same ontology in OWL functional syntax, RDF/XML and OWL/XML, as a dictionary from extension to path."""
    paths = {
        extension: str(tmp_path / f"onto.{extension}")
        for extension in ("ofn", "owl", "owx")
    }
    ontology = pyhornedowl.open_ontology(ONTOLOGY_OFN, "ofn")
    for extension, path in paths.items():
        ontology.save_to_file(path, extension)
    return paths


def configure(path: str) -> tuple[CNLRenderer, list[str]]:
    """
    Open an ontology and configure a renderer from its annotations, as the `render_class` action does.

    path: the ontology file.
    """
    ontology = pyhornedowl.open_ontology(path)
    renderer = CNLRenderer(ontology, NS, verbose=False)
    definition_properties, _ = resolve_definition_properties(
        renderer, ontology, path, None
    )
    return renderer, definition_properties


def assert_annotations_applied(renderer: CNLRenderer, definition_properties: list[str]):
    """Check that the templates of `:partOf` and the custom definition property were found."""
    templates = {
        str(iri): phrases
        for iri, phrases in renderer.relevant_role_restriction_cnl_phrasing.items()
    }
    assert templates.get(PART_OF) == (
        "is a component of {}",
        "are components of {}",
        "What is {} a component of?",
    )
    assert definition_properties == [MY_DEFINITION]


def test_control_annotations_are_read_from_rdf_xml(ontology_files):
    assert_annotations_applied(*configure(ontology_files["owl"]))


def test_control_a_list_of_definition_properties_is_read_from_rdf_xml(tmp_path):
    """py-horned-owl does not keep the members of an RDF list, so a fix that uses only its model would break this."""
    path = tmp_path / "onto.owl"
    Graph().parse(data=ONTOLOGY_WITH_LIST_TTL, format="turtle").serialize(
        path, format="xml"
    )
    _, definition_properties = configure(str(path))
    assert definition_properties == [MY_DEFINITION, NS + "otherDefinition"]


@pytest.mark.xfail(
    strict=True, reason="the annotations are read by parsing the file again with rdflib"
)
@pytest.mark.parametrize("extension", ["ofn", "owx"])
def test_annotations_are_read_from_non_rdf_serializations(ontology_files, extension):
    """
    Rendering crashes with `ParserError` for ontologies in OWL functional syntax or OWL/XML

    **Component:** `owl_dsl.annotations` (`load_annotations_graph`) · **Issue:** #5

    ## What the test exercises

    It saves one ontology as `.ofn` and `.owx`, configures a renderer from each file, and expects the phrase templates
    and the custom definition property. The first control does the same with RDF/XML, and passes.

    ## How to fix

    Take the annotations from the py-horned-owl ontology, which is already open, and put them in a small rdflib graph,
    so that the code that reads the graph can stay as it is. The issue body lists the annotations to copy, and three
    cases that must keep working.

    ## Debugging

    The failure is in the test process: debug the pytest configuration for this test, with `--runxfail` under
    *Additional Arguments*. `tests/debug_cues/check_annotations_need_rdf_file.py` re-checks every value below. Rerun
    until it passes:

        until uv run pytest 'tests/test_performance_hotspots.py::test_annotations_are_read_from_non_rdf_serializations' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done

    Breakpoints (lines as of 2026-12-28; search for the code shown if they have moved), both in
    `src/owl_dsl/annotations.py`:

    1. **The annotations are already in memory.** Line 418, `resolve_definition_properties`,
       `annotation_graph = load_annotations_graph(ontology, owl_url_or_path)`. No condition.
       - `type(ontology).__name__` → `'PyIndexedOntology'`.
       - `ontology.get_annotations(ontology_property, template)`, with `'http://example.org/onto#partOf'` and
         `'http://purl.org/ontology-dsl#OWL_DSL_000001'` as the arguments → `['is a component of {}']`.
       - After the fix: still fires, with the same values.
    2. **The file is parsed again.** Line 325, `load_annotations_graph`, `graph.parse(owl_url_or_path)`. No condition.
       - `hasattr(ontology, 'world')` → `False`, which is why this branch runs.
       - `owl_url_or_path` ends in `.ofn` (or `.owx`). Stepping over the line raises `ParserError`.
       - After the fix: no longer fires for these two files.

    Replicating test: `tests/test_performance_hotspots.py::test_annotations_are_read_from_non_rdf_serializations`
    """
    assert_annotations_applied(*configure(ontology_files[extension]))
