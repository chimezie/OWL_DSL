"""
Replicating tests for the hot spots found while profiling OWL_DSL on `ro.owl` and `uberon-base.owl` (2026-12-20)

Each `xfail(strict=True)` test states the correct behaviour and currently fails. When a defect is fixed, the test passes,
strict mode reports that as a failure, and the marker is removed. The control tests pass today, and must still pass
after the fixes. The number of the GitHub issue is beside each test.

1. `test_spacy_model_is_loaded_once` (issue #2)
2. `test_entity_lists_are_not_rebuilt_for_each_property` (issue #3)
3. `test_annotations_are_read_from_non_rdf_serializations` (issue #5, fixed)

A fourth hot spot, issue #4 (indexes), shows only as time on a large ontology. It has no test.
"""

from collections import Counter

import pyhornedowl
import pytest

from owl_dsl import _get_nlp
from owl_dsl.annotations import resolve_definition_properties
from owl_dsl.renderer import CNLRenderer

NS = "http://example.org/onto#"
PART_OF = NS + "partOf"
MY_DEFINITION = NS + "myDefinition"


# --- 1. the spaCy model -----------------------------------------------------------------------------------------------


@pytest.mark.requires_nlp
def test_spacy_model_is_loaded_once():
    """
    `_get_nlp()` loads the spaCy model again for every new term

    **Component:** `owl_dsl` (`_get_nlp`) · **Issue:** #2

    ## What the test exercises

    It calls `_get_nlp()` twice, and expects the same model object both times. It is skipped if the model is not
    installed.

    ## How to fix

    Remember the outcome of the first call, whether that is a model or `None`, and return it from then on.

    Fixed by using lru.cache on _get_nlp()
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

    Fixed by caching all known IRIs and data properties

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
    return renderer, resolve_definition_properties(renderer, ontology)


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


@pytest.mark.parametrize("extension", ["ofn", "owx"])
def test_annotations_are_read_from_non_rdf_serializations(ontology_files, extension):
    """
    The OWL_DSL annotations are read from ontologies in OWL functional syntax and OWL/XML

    **Component:** `owl_dsl.annotations` (`resolve_definition_properties`) · **Issue:** #5

    ## What was wrong

    An OWL ontology can be saved in several formats. Some are forms of RDF (`.owl`, `.ttl`), and others are not: OWL
    functional syntax (`.ofn`) and OWL/XML (`.owx`). OWL_DSL opened all of them, but stopped with `ParserError` as soon
    as it rendered something from an `.ofn` or `.owx` file.

    ## Why it happened

    The file was read twice. py-horned-owl, which reads every format, opened the ontology. rdflib, which reads only RDF,
    then read the same file again to find OWL_DSL's own annotations: for example, the phrase "is a component of {}" on
    the property `partOf`.

    ## How it was resolved

    `apply_annotations_to_handler` takes the annotations from the ontology that is already in memory. It no longer
    accepts settings that are given as an RDF collection, because py-horned-owl does not keep the members. They raise
    `RDFCollectionAnnotationDeprecated`, which `tests/test_annotations.py` tests.

    ## What the test exercises

    It saves one ontology as `.ofn` and `.owx`, configures a renderer from each file, and expects the phrases of
    `partOf` and the custom definition property. The control does the same with RDF/XML.

    ## Debugging

    Fixed by `_collect_dsl_annotations`, which reads the components of the open ontology.

    Replicating test: `tests/test_performance_hotspots.py::test_annotations_are_read_from_non_rdf_serializations`
    """
    assert_annotations_applied(*configure(ontology_files[extension]))
