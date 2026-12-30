"""Annotation loading utilities for OWL_DSL.

Configures how a renderer words things: the phrases of properties, the
class inferences to ignore, the expert definition properties, and the
phrases of reflexive roles.

The settings come from a YAML file, from the ``OWL_DSL_*`` annotations in
the ontology, or from both. ``resolve_definition_properties`` is the entry
point for the commands. It reads the annotations from the ontology that
py-horned-owl already holds in memory, so it works for every file format.

``configure_cnl_from_annotations`` is separate. It is for callers that build
the annotations themselves, as an rdflib Graph.
"""

from __future__ import annotations

import yaml
from yaml import CLoader as Loader
from pyhornedowl import PyIndexedOntology
from pyhornedowl.model import (
    IRI,
    AnnotationAssertion,
    AnonymousIndividual,
    OntologyAnnotation,
)
from rdflib import Graph, Literal, RDF, URIRef, RDFS
from rdflib.namespace import OWL, Namespace
from rdflib.term import Identifier

from owl_dsl import RDFCollectionAnnotationDeprecated

BASE_IRI = "http://purl.org/ontology-dsl#"
OBO = Namespace("http://purl.obolibrary.org/obo/")
OWL_DSL = Namespace("http://purl.org/ontology-dsl#")

OWL_DSL_000001 = OWL_DSL.OWL_DSL_000001  # singular predicate string template
OWL_DSL_000002 = OWL_DSL.OWL_DSL_000002  # plural predicate string template
OWL_DSL_000003 = (
    OWL_DSL.OWL_DSL_000003
)  # phrase using the predicate to request a definition of the term
OWL_DSL_000004 = (
    OWL_DSL.OWL_DSL_000004
)  # class inferences to ignore (repeated for each class)
OWL_DSL_000005 = OWL_DSL.OWL_DSL_000005  # expert definition properties
OWL_DSL_000006 = OWL_DSL.OWL_DSL_000006  # standard role restriction is phrasing
OWL_DSL_000007 = OWL_DSL.OWL_DSL_000007  # reflexive roles

DEFAULT_EXPERT_DEFINITION_PROPERTIES = ["http://purl.obolibrary.org/obo/IAO_0000115"]
RDFS_LABEL = "http://www.w3.org/2000/01/rdf-schema#label"

# The annotations of the ontology itself, and those of its properties. They are strings, as py-horned-owl gives them.
SETTINGS = frozenset(map(str, (OWL_DSL_000004, OWL_DSL_000005, OWL_DSL_000006)))
TEMPLATES = frozenset(map(str, (OWL_DSL_000001, OWL_DSL_000002, OWL_DSL_000003)))
PHRASES = TEMPLATES | {str(OWL_DSL_000007)}


def _is_phrasing(label: str) -> tuple[str, str, str]:
    """Return the singular, plural and prompt phrases of a property that is worded as "is <label> ..."."""
    phrase = f"is {label} " + "{}"
    return phrase, phrase, "What is {}" + f" {label}?"


def get_annotation_value(
    graph: Graph, subject: URIRef, predicate: URIRef, default: Identifier | None = None
) -> str | None:
    """Get the first literal annotation value for a subject-predicate pair."""
    for obj in graph.objects(subject, predicate):
        if isinstance(obj, Literal):
            return str(obj)
    return default


def configure_cnl_from_annotations(handler, graph: Graph) -> None:
    """Configure a CNLRenderer handler directly from an rdflib Graph of annotations.

    Sets property phrasing templates, class inference ignore list,
    expert definition properties, and reflexive property customizations.
    """
    handler._rdflib_graph = graph
    # standard_role_restriction_is_phrasing
    template_predicates = [
        OWL_DSL.OWL_DSL_000001,
        OWL_DSL.OWL_DSL_000002,
        OWL_DSL.OWL_DSL_000003,
    ]
    namespace_bindings = f"BASE <{OWL_DSL}>\nPREFIX owl: <{OWL}>\nPREFIX owl_dsl: <{OWL_DSL}>\nPREFIX rdfs: <{RDFS}>\n"
    QUERY = (
        f"SELECT ?property ?pred ?template {{ ?property ?pred ?template "
        f"FILTER({' || '.join([f'?pred = <{p}>' for p in template_predicates])}) }}"
    )

    # Group template information by annotation_property URI
    template_info = {}

    for ontology_property, annotation_property, template in graph.query(QUERY):
        if ontology_property not in template_info:
            template_info[ontology_property] = {}
        if annotation_property == OWL_DSL.OWL_DSL_000001:
            template_info[ontology_property]["singular"] = str(template)
        elif annotation_property == OWL_DSL.OWL_DSL_000002:
            template_info[ontology_property]["plural"] = str(template)
        elif annotation_property == OWL_DSL.OWL_DSL_000003:
            template_info[ontology_property]["prompt"] = str(template)

    # Iterate over grouped template_info by unique keys
    for prop_uri, templates in template_info.items():
        singular_value = templates.get("singular")
        plural_value = templates.get("plural", singular_value)
        prompt_value = templates.get("prompt")

        if singular_value or plural_value or prompt_value:
            handler.relevant_role_restriction_cnl_phrasing[prop_uri] = (
                singular_value,
                plural_value,
                prompt_value,
            )

    # OWL_DSL_000004: class inference to ignore
    for class_to_ignore in graph.query(
        f"{namespace_bindings}SELECT ?class "
        f"{{ ?class a owl:Class; owl_dsl:OWL_DSL_000004 true }}"
    ):
        handler.class_inference_to_ignore.append(class_to_ignore)

    handler.expert_definition_properties = [OBO.IAO_0000115]
    # OWL_DSL_000005: expert definition properties
    for definition_prop in graph.query(
        f"{namespace_bindings}SELECT ?property "
        f"{{ ?property owl_dsl:OWL_DSL_000005 true }}"
    ):
        handler.expert_definition_properties.append(definition_prop)

    # OWL_DSL_000006: standard role restriction is phrasings :
    for object_property, prop_label in graph.query(
        f"{namespace_bindings}SELECT ?property ?label "
        f"{{ ?property owl_dsl:OWL_DSL_000006 true; rdfs:label ?label }}"
    ):
        handler.relevant_role_restriction_cnl_phrasing[object_property] = (
            f"is {prop_label} " + "{}",
        ) * 2 + ("What is {}" + f" {prop_label}?",)
    # OWL_DSL.OWL_DSL_000007: reflexive roles
    for object_property, template in graph.query(
        f"{namespace_bindings}SELECT ?property ?template "
        f"{{ ?property owl_dsl:OWL_DSL_000007 ?template }}"
    ):
        handler.reflexive_property_customizations[object_property] = str(template)


def _collect_dsl_annotations(
    ontology: PyIndexedOntology,
) -> tuple[dict[str, list[str]], dict[str, dict[str, list[str]]]]:
    """Collect the ``OWL_DSL_*`` annotations of an ontology in one pass over its components.

    Values are sorted, because py-horned-owl returns the components in a different order on each run. Without this, the
    output could differ between two runs on the same file.

    Args:
        ontology: The ontology to read.

    Returns:
        A tuple of (settings, phrases). ``settings`` maps an annotation property to its values on the ontology itself.
        ``phrases`` maps the IRI of each annotated entity to its own annotations, from annotation property to values.

    Raises:
        RDFCollectionAnnotationDeprecated: If a setting is given as an RDF collection.
    """
    settings: dict[str, list[str]] = {}
    phrases: dict[str, dict[str, list[str]]] = {}
    for annotated_component in ontology.get_components():
        match annotated_component.component:
            case OntologyAnnotation(annotation):  # on the ontology itself
                predicate = str(annotation.ap.first)
                if predicate not in SETTINGS:
                    continue
                value = annotation.av
                # A collection arrives as a blank node without its members, and an empty one as rdf:nil
                if isinstance(value, AnonymousIndividual) or str(value) == str(RDF.nil):
                    raise RDFCollectionAnnotationDeprecated(predicate)
                text = str(value) if isinstance(value, IRI) else value.literal
                settings.setdefault(predicate, []).append(text)
            case AnnotationAssertion(subject, annotation):  # on a class or property
                predicate = str(annotation.ap.first)
                # Phrases are always text, so an address or a blank node is not one
                if predicate in PHRASES and not isinstance(
                    annotation.av, (IRI, AnonymousIndividual)
                ):
                    phrases.setdefault(str(subject), {}).setdefault(
                        predicate, []
                    ).append(annotation.av.literal)
    for values in (settings, *phrases.values()):
        for texts in values.values():
            texts.sort()
    return settings, phrases


def apply_annotations_to_handler(handler, ontology: PyIndexedOntology) -> list[str]:
    """Apply the ``OWL_DSL_*`` annotations of an ontology to a renderer.

    Args:
        handler: The renderer to configure. What it already holds (from a YAML file, for example) is kept, unless the
            ontology says otherwise.
        ontology: The ontology to read the annotations from.

    Returns:
        The expert definition properties that the ontology declares (``OWL_DSL_000005``), in alphabetical order. The list
        is empty if it declares none.

    Raises:
        RDFCollectionAnnotationDeprecated: If a setting is given as an RDF collection.
    """
    settings, phrases = _collect_dsl_annotations(ontology)
    phrasing = handler.relevant_role_restriction_cnl_phrasing

    # OWL_DSL_000004: class inferences to ignore, added to those already known, without duplicates
    if ignored := settings.get(str(OWL_DSL_000004)):
        handler.class_inference_to_ignore = list(
            dict.fromkeys([*handler.class_inference_to_ignore, *ignored])
        )

    # OWL_DSL_000006: properties worded as "is <label> ...", unless they have a phrase of their own
    for prop_iri in settings.get(str(OWL_DSL_000006), []):
        if TEMPLATES.isdisjoint(phrases.get(prop_iri, {})):
            if labels := ontology.get_annotations(prop_iri, RDFS_LABEL):
                phrasing[URIRef(prop_iri)] = _is_phrasing(labels[0])

    for entity_iri, own_phrases in phrases.items():
        if TEMPLATES.isdisjoint(own_phrases):
            continue
        key = URIRef(entity_iri)

        # OWL_DSL_000001 to 000003: a missing phrase is filled from what the renderer already holds. The renderer needs
        # all three, so an incomplete set is not stored.
        known = phrasing.get(key) or (None, None, None)
        templates = tuple(
            own_phrases.get(str(predicate), [None])[0] or fallback
            for predicate, fallback in zip(
                (OWL_DSL_000001, OWL_DSL_000002, OWL_DSL_000003), known
            )
        )
        if all(templates):
            phrasing[key] = templates

        # OWL_DSL_000007: a reflexive phrase counts only beside at least one of the three phrases above
        if reflexive := own_phrases.get(str(OWL_DSL_000007)):
            handler.reflexive_property_customizations[key] = reflexive[0]

    return settings.get(str(OWL_DSL_000005), [])


def setup_configuration_from_yaml(
    handler, configuration_file: str, verbose: bool = False
) -> list[str]:
    """Initialize a renderer using settings from a YAML configuration file.

    The configuration file defines how the renderer should behave, including:
    - Reflexive roles and their custom phrases.
    - Class inferences that should be ignored during rendering.
    - Properties that denote 'expert' definitions.
    - Custom phrasing templates for role restrictions.
    - Lists of properties that should be rendered without articles.

    Args:
        handler: The renderer instance to configure (``CNLRenderer`` or
            ``RuleRenderer``, which subclasses it).
        configuration_file: Path to the YAML configuration file.
        verbose: If True, prints warnings for missing labels.

    Returns:
        A list of IRIs representing the definition properties.
    """
    with open(configuration_file, "r") as file:
        config = yaml.load(file, Loader=Loader)
        reflexive_roles = config.get("reflexive_roles") or []
        handler.class_inference_to_ignore = config.get("class_inference_to_ignore", [])
        for role in reflexive_roles:
            for property_uri, phrase in role.items():
                handler.reflexive_property_customizations[URIRef(property_uri)] = (
                    phrase[0]
                )

        tooling = config.get("tooling") or {}
        definition_properties = tooling.get("expert_definition_properties", [])
        for prop in config.get("standard_role_restriction_is_phrasing", []):
            labels = handler.ontology.get_annotations(prop, RDFS_LABEL)
            if labels:
                prop_label = labels[0]
                handler.relevant_role_restriction_cnl_phrasing[URIRef(prop)] = (
                    f"is {prop_label} " + "{}",
                ) * 2 + ("What is {}" + f" {prop_label}?",)
            elif verbose:
                print(f"Warning: Could not find label for property {prop}")
        for prop_uri, info in config.get("role_restriction_phrasing", {}).items():
            handler.relevant_role_restriction_cnl_phrasing[URIRef(prop_uri)] = tuple(
                info
            )
        for prop_uri in config.get("role_restriction_wo_articles", []):
            handler.role_restriction_wo_articles.add(URIRef(prop_uri))
    return definition_properties


def resolve_definition_properties(
    handler,
    ontology: PyIndexedOntology | None,
    configuration_file: str | None = None,
    verbose: bool = False,
) -> list[str]:
    """Configure a renderer from a YAML file and from the annotations in an ontology.

    This is the single shared entry point for CNL configuration. The YAML file is applied first, and then the ontology's
    ``OWL_DSL_*`` annotations, so phrases, ignored classes and reflexive roles accumulate from both. The ontology takes
    precedence where both say something.

    Args:
        handler: The renderer instance to configure.
        ontology: The ontology whose annotations are applied, or ``None`` to use only the YAML file.
        configuration_file: Optional path to a YAML configuration file.
        verbose: If True, prints warnings for missing labels.

    Returns:
        The expert definition properties: those that the ontology declares, or else those of the YAML file, or else
        ``DEFAULT_EXPERT_DEFINITION_PROPERTIES``.

    Raises:
        RDFCollectionAnnotationDeprecated: If the ontology gives a setting as an RDF collection.
    """
    from_yaml = (
        setup_configuration_from_yaml(handler, configuration_file, verbose)
        if configuration_file
        else []
    )
    from_ontology = (
        apply_annotations_to_handler(handler, ontology) if ontology is not None else []
    )
    return from_ontology or from_yaml or list(DEFAULT_EXPERT_DEFINITION_PROPERTIES)
