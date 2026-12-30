"""OWL_DSL - Library for extracting Domain Specific Languages from OWL ontologies."""

__version__ = "1.0.1"

import warnings
from functools import lru_cache
from typing import Union
import types
import owlready2
import pyhornedowl
from owlready2 import (
    Restriction,
    owl,
    Construct,
    EntityClass,
    ThingClass,
    PropertyClass,
    LogicalClassConstruct,
    Or,
    And,
    Not,
    Inverse,
    OneOf,
    ConstrainedDatatype,
    PropertyChain,
    IndividualValueList,
)

nlp = None
_nlp_loaded = False


# https://github.com/explosion/spaCy/blob/master/spacy/glossary.py
@lru_cache(maxsize=2048)
def _get_nlp():
    """Load the spaCy English model, returning None if unavailable."""
    try:
        import spacy

        return spacy.load("en_core_web_sm")
    except (OSError, ImportError):
        nlp = None
    return nlp


VOWELS = "aeiou"

_FACETS = {
    "length": "length",
    "min_length": "minLength",
    "max_length": "maxLength",
    "pattern": "pattern",
    "max_inclusive": "\u2264",
    "max_exclusive": "\u003c",
    "min_inclusive": "\u2265",
    "min_exclusive": "\u003e",
    "total_digits": "totalDigits",
    "fraction_digits": "fractionDigits",
}

# Redefined from owlready2.dl_render in order to redefine dl_render_concept_str
_DL_SYNTAX = types.SimpleNamespace(
    SUBCLASS="⊑",
    EQUIVALENT_TO="≡",
    NOT="¬",
    DISJOINT_WITH="⊑" + " " + "¬",
    EXISTS="∃",
    FORALL="∀",
    IN="∈",
    MIN="≥",
    EQUAL="=",
    NOT_EQUAL="≠",
    MAX="≤",
    INVERSE="⁻",
    AND="⊓",
    TOP="⊤",
    BOTTOM="⊥",
    OR="⊔",
    COMP="∘",
    WEDGE="⋀",
    IMPLIES="←",
    COMMA=",",
    SELF="self",
)


def base_uri(uri: str) -> tuple[str, str]:
    """Returns a tuple containing the base URI and the remaining portion."""
    index = uri.rfind("/") + 1
    return uri[:index], uri[index:]


_RESTRICTION_TYPE_FORMATS = {
    owlready2.base.SOME: lambda prop, val, _card: f"{_DL_SYNTAX.EXISTS} {prop} .{val}",
    owlready2.base.ONLY: lambda prop, val, _card: f"{_DL_SYNTAX.FORALL} {prop} .{val}",
    owlready2.base.HAS_SELF: lambda prop, _val, _card: f"{_DL_SYNTAX.EXISTS} {prop} .{_DL_SYNTAX.SELF}",
    owlready2.base.EXACTLY: lambda prop, val, card: f"{_DL_SYNTAX.EQUAL} {card} {prop} .{val}",
    owlready2.base.MIN: lambda prop, val, card: f"{_DL_SYNTAX.MIN} {card} {prop} .{val}",
    owlready2.base.MAX: lambda prop, val, card: f"{_DL_SYNTAX.MAX} {card} {prop} .{val}",
}


def _render_restriction(concept: Restriction) -> str:
    """Render an OWL restriction in Description Logic syntax."""
    rendered_property = dl_render_concept_str(concept.property)

    if concept.type == owlready2.base.VALUE:
        value_str = (
            concept.value.name
            if isinstance(concept.value, owl.Thing)
            else concept.value
        )
        return f"{_DL_SYNTAX.EXISTS} {rendered_property} .{{{value_str}}}"

    rendered_value = dl_render_concept_str(concept.value)
    formatter = _RESTRICTION_TYPE_FORMATS.get(concept.type)
    if formatter is not None:
        return formatter(
            rendered_property, rendered_value, getattr(concept, "cardinality", None)
        )

    raise NotImplementedError(f"Unknown restriction type: {concept.type}")


def dl_render_concept_str(concept: Union[Construct, EntityClass]) -> str:
    """Render an OWL concept as a Description Logic (DL) syntax string."""
    if concept is None:
        return _DL_SYNTAX.BOTTOM
    if isinstance(concept, ThingClass):
        if concept is owl.Thing:
            return _DL_SYNTAX.TOP
        if concept is owl.Nothing:
            return _DL_SYNTAX.BOTTOM
        # Updated to return properly labeled concept
        return f"{concept.name}{' ({})'.format(str(concept.label[0])) if concept.label else ''}"
    if isinstance(concept, PropertyClass):
        return concept.name
    if isinstance(concept, LogicalClassConstruct):
        s = []
        for x in concept.Classes:
            if isinstance(x, LogicalClassConstruct):
                s.append("(" + dl_render_concept_str(x) + ")")
            else:
                s.append(dl_render_concept_str(x))
        if isinstance(concept, Or):
            return (" %s " % _DL_SYNTAX.OR).join(s)
        if isinstance(concept, And):
            return (" %s " % _DL_SYNTAX.AND).join(s)
    if isinstance(concept, Not):
        return "%s %s" % (_DL_SYNTAX.NOT, dl_render_concept_str(concept.Class))
    if isinstance(concept, Inverse):
        return "%s%s" % (dl_render_concept_str(concept.property), _DL_SYNTAX.INVERSE)
    if isinstance(concept, Restriction):
        return _render_restriction(concept)
    if isinstance(concept, OneOf):
        return "{%s}" % (" %s " % _DL_SYNTAX.OR).join(
            "%s" % (item.name if isinstance(item, owl.Thing) else item)
            for item in concept.instances
        )
    if isinstance(concept, ConstrainedDatatype):
        s = []
        for k in _FACETS:
            v = getattr(concept, k, None)
            if not v is None:
                s.append("%s %s" % (_FACETS[k], v))
        return "%s[%s]" % (
            concept.base_datatype.__name__,
            (" %s " % _DL_SYNTAX.COMMA).join(s),
        )
    if isinstance(concept, PropertyChain):
        return (" %s " % _DL_SYNTAX.COMP).join(
            dl_render_concept_str(property) for property in concept.properties
        )
    if concept in owlready2.base._universal_datatype_2_abbrev:
        iri = owlready2.base._universal_abbrev_2_iri.get(
            owlready2.base._universal_datatype_2_abbrev.get(concept)
        )
        if iri.startswith("http://www.w3.org/2001/XMLSchema#"):
            return "xsd:" + iri[33:]
        hash, slash = iri.rindex("#"), iri.rindex("/")
        return iri[max(hash, slash) + 1 :]
    if owlready2.rdfs_datatype in [
        some_class.storid for some_class in concept.is_a
    ]:  # rdfs:Datatype
        return concept.name
    raise NotImplementedError(concept)


def pretty_print_list(my_list, sep=", ", and_char=", & ", binary_op="and"):
    """Format a list as a human-readable string with separators and a conjunction."""
    return (
        and_char.join([sep.join(my_list[:-1]), my_list[-1]])
        if len(my_list) > 2
        else (
            "{} {} {}".format(my_list[0], binary_op, my_list[1])
            if len(my_list) == 2
            else my_list[0]
        )
    )


def _indefinite_article(word: str) -> str:
    """Return 'an' or 'a' based on whether the word starts with a vowel sound."""
    return "an" if word and word[0].lower() in VOWELS else "a"


@lru_cache(maxsize=2048)
def prefix_with_indefinite_article(term: str | None, unquoted: bool = True) -> str:
    """Prefix a term with the appropriate indefinite article based on its part of speech."""
    if term is None:
        return "something"
    else:
        _term = term if unquoted else f"'{term}'"
        nlp_instance = _get_nlp()
        if not nlp_instance is None:
            doc = nlp_instance(term)
            last_idx = len(doc) - 1
            for idx, token in enumerate(doc):
                if token.tag_ == "VBG":
                    return _term
                elif token.tag_ == "NN" and idx == last_idx:
                    return f"{_indefinite_article(term)} " + _term
        else:
            # warnings.warn("nlp not initialized")
            return _indefinite_article(term) + f" {term}"
        return f"{_indefinite_article(term)} " + _term


def get_owl_class_label(owl_class: ThingClass) -> str | None:
    """Return the first string label for an OWL class, or None."""
    labels: IndividualValueList = owl_class.label
    return next((item for item in labels if isinstance(item, str)), None)


class PyHornedOWLImportClosureException(Exception):
    """
    Raised when pyhornedowl complains about a class reference possibly because it didn't follow the import closure

    For the archetypal example, ontology A can specify:

    ```turtle
    :X owl:equivalentClass :Y .
    ```

    Without adding an owl:Class type assertion to :X and :Y, because they are made in an imported
    ontology
    """

    def __init__(self, owl_url_or_path, original_error):
        """
        :param owl_url_or_path: the ontology that could not be opened
        :param original_error: the error from pyhornedowl, whose text names the class
        """
        self.message = (
            f"Cannot open {owl_url_or_path}: it states an equivalence for a class that is "
            f"not declared in the file itself. py-horned-owl 2 does not look for "
            f"declarations in imported ontologies. Declare the class in this file as an "
            f"owl:Class to avoid this error. The original error was: {original_error}"
        )
        super().__init__(self.message)


class PyHornedOWLUndeclaredPropertyException(ValueError):
    """
    Raised when a class uses a property that is not declared in the ontology's own file

    This happens when only an imported ontology declares the property, because pyhornedowl does not read imports:

    ```
    Import(<http://example.org/imported>)
    SubClassOf(:A ObjectSomeValuesFrom(:partOf :B))
    ```

    It is a ``ValueError``, as the error it replaces was. Issue #22 tracks the limits of pyhornedowl with imports.
    """

    def __init__(self, property_iri, imports=()):
        """
        :param property_iri: the IRI of the property that is not declared
        :param imports: the IRIs of the ontologies that the file imports, which are named in the message
        """
        self.property_iri = str(property_iri)
        self.message = (
            f"Cannot word the property {property_iri}: it is not declared in the ontology's own file, and "
            f"py-horned-owl does not look for declarations in imported ontologies. Merge the imported ontologies "
            f"into this file (for example, with 'robot merge'), or declare the property in it. In that case, also give "
            f"the property an rdfs:label or OWL_DSL phrases, or its statements are left out of the text."
        )
        if imports:
            self.message += f" The file imports: {', '.join(map(str, imports))}."
        super().__init__(self.message)


class RDFCollectionAnnotationDeprecated(Exception):
    """
    Raised when an ontology gives an OWL_DSL setting as an RDF collection, which is no longer supported

    The settings on the ontology itself (``OWL_DSL_000004``, ``OWL_DSL_000005`` and ``OWL_DSL_000006``) can have several
    values. They used to be written as a collection:

    ```turtle
    <http://example.org/onto> owl_dsl:OWL_DSL_000005 ( :definition :otherDefinition ) .
    ```

    pyhornedowl does not keep the members of a collection, so the annotation must be repeated for each value instead:

    ```turtle
    <http://example.org/onto> owl_dsl:OWL_DSL_000005 :definition , :otherDefinition .
    ```
    """

    def __init__(self, annotation_property):
        """
        :param annotation_property: the IRI of the OWL_DSL annotation property whose value is a collection
        """
        name = str(annotation_property).rsplit("#", 1)[-1]
        self.message = (
            f"The ontology gives {name} an RDF collection as its value, which is no longer supported. "
            f"Repeat the annotation for each value instead. In Turtle, for example, change "
            f"'{name} ( :a :b )' to '{name} :a , :b'."
        )
        super().__init__(self.message)


def load_ontology(owl_url_or_path) -> pyhornedowl.PyIndexedOntology:
    """
    Load a pyhornedowl ontology using proper indexing

    :param owl_url_or_path:
    :return: pyhornedowl.PyIndexedOntology
    """
    try:
        onto = pyhornedowl.open_ontology(
            owl_url_or_path, index_strategy=pyhornedowl.IndexCreationStrategy.OnLoad
        )
    except ValueError as e:
        if "Unknown entity in equivalent class statement" in e.args[0]:
            raise PyHornedOWLImportClosureException(owl_url_or_path, e) from e
        else:
            raise e
    return onto
