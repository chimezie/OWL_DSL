"""
Tests for owl_dsl.annotations: how the OWL_DSL annotations configure a renderer

The annotations are read from a py-horned-owl ontology (`apply_annotations_to_handler`), or from an rdflib graph that the
caller has built (`configure_cnl_from_annotations`).
"""

import pyhornedowl
import pytest
from rdflib import Graph, URIRef, Literal, RDF, RDFS, OWL
from rdflib.namespace import Namespace
from owl_dsl import RDFCollectionAnnotationDeprecated
from owl_dsl.annotations import (
    OBO,
    OWL_DSL,
    apply_annotations_to_handler,
    get_annotation_value,
)

TEST_NS = "https://github.com/chimezie/owl_dsl/test#"
TEST = Namespace(TEST_NS)


class TestGetAnnotationValue:
    def test_returns_literal(self):
        g = Graph()
        g.add((TEST.Sub, TEST.p, Literal("hello")))
        assert get_annotation_value(g, TEST.Sub, TEST.p) == "hello"

    def test_default_when_missing(self):
        g = Graph()
        assert (
            get_annotation_value(g, TEST.Sub, TEST.p, default="fallback") == "fallback"
        )

    def test_none_default_when_missing(self):
        g = Graph()
        assert get_annotation_value(g, TEST.Sub, TEST.p) is None


# -- apply_annotations_to_handler --

PREFIXES = f"""@prefix : <{TEST_NS}> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix owl_dsl: <{OWL_DSL}> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
"""
# py-horned-owl drops an annotation on a property if the annotation's own property is not declared
DECLARATIONS = "".join(
    f"owl_dsl:OWL_DSL_00000{n} a owl:AnnotationProperty .\n" for n in range(1, 8)
)
HAS_PET = URIRef(TEST.has_pet)
ALL_PHRASES = (
    ':has_pet a owl:ObjectProperty ; owl_dsl:OWL_DSL_000001 "has a pet {}" ;'
    ' owl_dsl:OWL_DSL_000002 "have pets {}" ; owl_dsl:OWL_DSL_000003 "What pets does {} have?" .'
)


def ontology(statements: str = "", settings: str = "", declarations=DECLARATIONS):
    """
    Open a small Turtle ontology with py-horned-owl.

    statements: what it says about its classes and properties.
    settings: annotations of the ontology itself, for example "owl_dsl:OWL_DSL_000005 :MyDef".
    declarations: the declarations of the OWL_DSL annotation properties.
    """
    header = "<http://example.org/onto> a owl:Ontology" + (
        f" ; {settings} .\n" if settings else " .\n"
    )
    return pyhornedowl.open_ontology(
        PREFIXES + declarations + header + statements,
        "ttl",
        index_strategy=pyhornedowl.IndexCreationStrategy.OnLoad,
    )


class TestSettingsOfTheOntology:
    """OWL_DSL_000004 to OWL_DSL_000006, which annotate the ontology itself."""

    def test_no_annotations_change_nothing(self, cnl_renderer):
        assert apply_annotations_to_handler(cnl_renderer, ontology()) == []
        assert cnl_renderer.class_inference_to_ignore == []
        assert cnl_renderer.relevant_role_restriction_cnl_phrasing == {}
        assert cnl_renderer.reflexive_property_customizations == {}

    def test_repeated_definition_properties_are_sorted(self, cnl_renderer):
        """py-horned-owl returns them in a different order on each run, so the order must not depend on it."""
        onto = ontology(settings="owl_dsl:OWL_DSL_000005 :c , :a , :b")
        assert apply_annotations_to_handler(cnl_renderer, onto) == [
            TEST_NS + name for name in "abc"
        ]

    def test_classes_to_ignore_are_added_without_duplicates(self, cnl_renderer):
        """The values can be addresses or labels."""
        cnl_renderer.class_inference_to_ignore = ["process", "material entity"]
        onto = ontology(settings='owl_dsl:OWL_DSL_000004 :ClassA , "material entity"')
        apply_annotations_to_handler(cnl_renderer, onto)
        assert cnl_renderer.class_inference_to_ignore == [
            "process",
            "material entity",
            TEST_NS + "ClassA",
        ]

    def test_is_phrasing_uses_the_label(self, cnl_renderer):
        """This used to raise AttributeError, because the code called a method that only owlready2 has."""
        onto = ontology(
            ':near a owl:ObjectProperty ; rdfs:label "near" .',
            "owl_dsl:OWL_DSL_000006 :near",
        )
        apply_annotations_to_handler(cnl_renderer, onto)
        phrasing = cnl_renderer.relevant_role_restriction_cnl_phrasing
        assert phrasing[URIRef(TEST.near)] == (
            "is near {}",
            "is near {}",
            "What is {} near?",
        )

    def test_is_phrasing_does_not_replace_a_phrase(self, cnl_renderer):
        onto = ontology(
            ALL_PHRASES + ' :has_pet rdfs:label "has pet" .',
            "owl_dsl:OWL_DSL_000006 :has_pet",
        )
        apply_annotations_to_handler(cnl_renderer, onto)
        phrasing = cnl_renderer.relevant_role_restriction_cnl_phrasing
        assert phrasing[HAS_PET][0] == "has a pet {}"

    @pytest.mark.parametrize("number", [4, 5, 6])
    @pytest.mark.parametrize("collection", ["( :a :b )", "()"], ids=["full", "empty"])
    def test_a_collection_raises_an_error(self, cnl_renderer, number, collection):
        """py-horned-owl loses the members of a collection, so ignoring it would silently change the output."""
        name = f"OWL_DSL_00000{number}"
        onto = ontology(settings=f"owl_dsl:{name} {collection}")
        with pytest.raises(RDFCollectionAnnotationDeprecated, match=name):
            apply_annotations_to_handler(cnl_renderer, onto)


class TestPhrasesOfProperties:
    """OWL_DSL_000001 to OWL_DSL_000003, and OWL_DSL_000007, which annotate a property."""

    def test_all_phrases(self, cnl_renderer):
        apply_annotations_to_handler(cnl_renderer, ontology(ALL_PHRASES))
        phrasing = cnl_renderer.relevant_role_restriction_cnl_phrasing
        assert phrasing == {
            HAS_PET: ("has a pet {}", "have pets {}", "What pets does {} have?")
        }

    def test_an_incomplete_set_is_not_stored(self, cnl_renderer):
        onto = ontology(':has_pet owl_dsl:OWL_DSL_000001 "has a pet {}" .')
        apply_annotations_to_handler(cnl_renderer, onto)
        assert cnl_renderer.relevant_role_restriction_cnl_phrasing == {}

    def test_missing_phrases_are_kept_from_before(self, cnl_renderer):
        """For example, from the YAML file, which is applied first."""
        phrasing = cnl_renderer.relevant_role_restriction_cnl_phrasing
        phrasing[HAS_PET] = ("old {}", "olds {}", "Old {}?")
        onto = ontology(':has_pet owl_dsl:OWL_DSL_000001 "has a pet {}" .')
        apply_annotations_to_handler(cnl_renderer, onto)
        assert phrasing[HAS_PET] == ("has a pet {}", "olds {}", "Old {}?")

    def test_a_phrase_with_a_language_is_read(self, cnl_renderer):
        onto = ontology(ALL_PHRASES.replace('"has a pet {}"', '"has a pet {}"@en'))
        apply_annotations_to_handler(cnl_renderer, onto)
        phrasing = cnl_renderer.relevant_role_restriction_cnl_phrasing
        assert phrasing[HAS_PET][0] == "has a pet {}"

    def test_a_reflexive_phrase_beside_another_phrase(self, cnl_renderer):
        onto = ontology(ALL_PHRASES + ':has_pet owl_dsl:OWL_DSL_000007 "owns itself" .')
        apply_annotations_to_handler(cnl_renderer, onto)
        reflexive = cnl_renderer.reflexive_property_customizations
        assert reflexive == {HAS_PET: "owns itself"}

    def test_a_reflexive_phrase_alone_is_not_used(self, cnl_renderer):
        """Records the present behaviour, which may not be intended."""
        onto = ontology(':has_pet owl_dsl:OWL_DSL_000007 "owns itself" .')
        apply_annotations_to_handler(cnl_renderer, onto)
        assert cnl_renderer.reflexive_property_customizations == {}

    def test_an_undeclared_annotation_property_is_not_seen(self, cnl_renderer):
        """Records a limit of py-horned-owl 2, which drops these annotations when it opens an RDF file."""
        apply_annotations_to_handler(
            cnl_renderer, ontology(ALL_PHRASES, declarations="")
        )
        assert cnl_renderer.relevant_role_restriction_cnl_phrasing == {}


# -- configure_cnl_from_annotations (integration) --


class TestConfigureCnlFromAnnotations:
    def test_configure_templates(self, cnl_renderer):
        g = Graph()
        g.add((TEST.has_pet, OWL_DSL.OWL_DSL_000001, Literal("has a pet {}")))
        from owl_dsl.annotations import configure_cnl_from_annotations

        configure_cnl_from_annotations(cnl_renderer, g)
        key = URIRef(str(TEST.has_pet))
        assert key in cnl_renderer.relevant_role_restriction_cnl_phrasing
        s, p, pr = cnl_renderer.relevant_role_restriction_cnl_phrasing[key]
        assert s == "has a pet {}"

    def test_configure_reflexive(self, cnl_renderer):
        g = Graph()
        g.add(
            (
                TEST.interacts_with,
                OWL_DSL.OWL_DSL_000007,
                Literal("that interacts with itself"),
            )
        )
        from owl_dsl.annotations import configure_cnl_from_annotations

        configure_cnl_from_annotations(cnl_renderer, g)
        key = URIRef(str(TEST.interacts_with))
        assert key in cnl_renderer.reflexive_property_customizations
        assert (
            cnl_renderer.reflexive_property_customizations[key]
            == "that interacts with itself"
        )

    def test_standard_role_restriction_is_phrasing(self, cnl_renderer):
        g = Graph()
        onto_uri = URIRef(str(TEST.MyOnt))
        g.add((onto_uri, RDF.type, OWL.Ontology))
        g.add((onto_uri, OWL_DSL.OWL_DSL_000006, TEST.has_pet))
        g.add((TEST.has_pet, RDF.type, OWL.ObjectProperty))
        g.add((TEST.has_pet, RDFS.label, Literal("has pet")))
        from owl_dsl.annotations import configure_cnl_from_annotations

        configure_cnl_from_annotations(cnl_renderer, g)
        key = URIRef(str(TEST.has_pet))
        if key in cnl_renderer.relevant_role_restriction_cnl_phrasing:
            phrasing = cnl_renderer.relevant_role_restriction_cnl_phrasing[key]
            assert "is has pet" in phrasing[0]

    def test_expert_definition_properties(self, cnl_renderer):
        g = Graph()
        onto_uri = URIRef(str(TEST.MyOnt))
        g.add((onto_uri, RDF.type, OWL.Ontology))
        g.add((TEST.MyDef, RDF.type, OWL.AnnotationProperty))
        g.add((TEST.MyDef, OWL_DSL.OWL_DSL_000005, Literal(True)))
        from owl_dsl.annotations import configure_cnl_from_annotations

        configure_cnl_from_annotations(cnl_renderer, g)
        # configure_cnl_from_annotations sets expert_definition_properties
        assert hasattr(cnl_renderer, "expert_definition_properties")
        assert OBO.IAO_0000115 in cnl_renderer.expert_definition_properties
        # SPARQL results are appended as single-element tuples
        assert (TEST.MyDef,) in cnl_renderer.expert_definition_properties
