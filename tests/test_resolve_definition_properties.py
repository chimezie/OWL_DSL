"""Tests for the unified ontology-first configuration resolution.

``owl_dsl.annotations.resolve_definition_properties`` is the single shared
entry point used by ``owl_dsl.review`` (render_class, find_properties,
lint_ontology), ``owl_dsl.reason`` (explain_logical_inferences, justify_gci)
and ``owl_dsl.render_rules``. Ontology-embedded ``OWL_DSL_*`` annotations take
precedence for expert definition properties; the YAML ``--configuration-file``
is applied first and kept as fallback.
"""

import pyhornedowl
import pytest
from click.testing import CliRunner
from rdflib import Namespace, URIRef
from unittest.mock import MagicMock, patch

from owl_dsl.annotations import (
    DEFAULT_EXPERT_DEFINITION_PROPERTIES,
    OWL_DSL,
    resolve_definition_properties,
)

TEST_NS = "https://github.com/chimezie/owl_dsl/test#"
TEST = Namespace(TEST_NS)
FILE_DEF = "http://example.org/file_definition"
ONTO_DEF = "http://example.org/onto_definition"


PREFIXES = f"""@prefix : <{TEST_NS}> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix owl_dsl: <{OWL_DSL}> .
"""
PLAIN = PREFIXES + ":MyOnt a owl:Ontology .\n"
ANNOTATED = (
    PREFIXES + f":MyOnt a owl:Ontology ; owl_dsl:OWL_DSL_000005 <{ONTO_DEF}> .\n"
)
TEMPLATES = """
owl_dsl:OWL_DSL_000001 a owl:AnnotationProperty .
owl_dsl:OWL_DSL_000002 a owl:AnnotationProperty .
owl_dsl:OWL_DSL_000003 a owl:AnnotationProperty .
:has_pet a owl:ObjectProperty ; owl_dsl:OWL_DSL_000001 "has a pet {}" ; owl_dsl:OWL_DSL_000002 "have pets {}" ;
    owl_dsl:OWL_DSL_000003 "What pets does {} have?" .
"""


def _open(turtle):
    """Open the text of a Turtle ontology with py-horned-owl."""
    return pyhornedowl.open_ontology(turtle, "ttl")


@pytest.fixture
def yaml_config(tmp_path):
    """YAML config declaring FILE_DEF as the expert definition property."""
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        "class_inference_to_ignore: []\n"
        "tooling:\n"
        f"  expert_definition_properties: ['{FILE_DEF}']\n"
        "standard_role_restriction_is_phrasing: []\n"
        "reflexive_roles: []\n"
        "role_restriction_phrasing: {}\n"
    )
    return str(config_file)


class TestResolveDefinitionProperties:
    def test_file_only(self, cnl_renderer, yaml_config):
        """Without an ontology, only the YAML file is used."""
        props = resolve_definition_properties(cnl_renderer, None, yaml_config)
        assert props == [FILE_DEF]

    def test_ontology_only(self, cnl_renderer):
        props = resolve_definition_properties(cnl_renderer, _open(ANNOTATED))
        assert props == [ONTO_DEF]

    def test_annotations_win_when_both_present(self, cnl_renderer, yaml_config):
        props = resolve_definition_properties(
            cnl_renderer, _open(ANNOTATED), yaml_config
        )
        assert props == [ONTO_DEF]

    def test_file_kept_when_no_annotation_definitions(self, cnl_renderer, yaml_config):
        props = resolve_definition_properties(cnl_renderer, _open(PLAIN), yaml_config)
        assert props == [FILE_DEF]

    def test_annotation_templates_merge_with_file(self, cnl_renderer, yaml_config):
        """Property templates from annotations apply even when the file's definition properties are used."""
        props = resolve_definition_properties(
            cnl_renderer, _open(PLAIN + TEMPLATES), yaml_config
        )
        assert props == [FILE_DEF]
        singular, _, _ = cnl_renderer.relevant_role_restriction_cnl_phrasing[
            URIRef(TEST.has_pet)
        ]
        assert singular == "has a pet {}"

    @pytest.mark.parametrize("turtle", [PLAIN, None], ids=["plain", "no ontology"])
    def test_neither_source_gives_defaults(self, cnl_renderer, turtle):
        props = resolve_definition_properties(cnl_renderer, turtle and _open(turtle))
        assert props == DEFAULT_EXPERT_DEFINITION_PROPERTIES
        props.append("changed")  # the caller gets its own list
        assert "changed" not in DEFAULT_EXPERT_DEFINITION_PROPERTIES


class TestBackwardsCompatibility:
    def test_cli_setup_configuration_still_importable(self, tmp_path):
        from owl_dsl.cli import setup_configuration

        config_file = tmp_path / "config.yaml"
        config_file.write_text(
            "class_inference_to_ignore: []\n"
            "tooling:\n"
            f"  expert_definition_properties: ['{FILE_DEF}']\n"
            "standard_role_restriction_is_phrasing: []\n"
            "reflexive_roles: []\n"
            "role_restriction_phrasing: {}\n"
        )
        handler = MagicMock()
        assert setup_configuration(handler, str(config_file)) == [FILE_DEF]

    def test_reasoner_configuration_file_is_optional(self):
        from owl_dsl.reasoner import main

        opt = next(p for p in main.params if p.name == "configuration_file")
        assert opt.required is False


class TestFindPropertiesWithoutConfigurationFile:
    """find_properties must no longer require --configuration-file."""

    @patch("owl_dsl.pyhornedowl.open_ontology")
    @patch("owl_dsl.cli.CNLRenderer")
    def test_find_properties_ontology_only(self, mock_renderer_cls, mock_open_onto):
        from owl_dsl.cli import main

        mock_onto = MagicMock()
        mock_open_onto.return_value = mock_onto
        mock_onto.get_components.return_value = []  # no annotations

        prop_iri = "http://test.org/onto.owl#has_pet"
        mock_onto.get_object_properties.return_value = {prop_iri}
        mock_onto.get_data_properties.return_value = set()
        mock_onto.get_annotation_properties.return_value = set()
        mock_onto.get_annotations.side_effect = lambda iri, prop: (
            ["has pet"] if prop == "http://www.w3.org/2000/01/rdf-schema#label" else []
        )

        mock_renderer = MagicMock()
        mock_renderer_cls.return_value = mock_renderer
        mock_renderer.class_inference_to_ignore = []
        mock_renderer.relevant_role_restriction_cnl_phrasing = {}
        mock_renderer.reflexive_property_customizations = {}

        runner = CliRunner()
        result = runner.invoke(
            main,
            [
                "--action",
                "find_properties",
                "--ontology-uri",
                "http://test.org/onto.owl",
                "--ontology-namespace-baseuri",
                "http://test.org/onto.owl#",
                "onto.owl",  # not read, because open_ontology is replaced
            ],
        )
        assert result.exit_code == 0, result.output
        assert prop_iri in result.output
