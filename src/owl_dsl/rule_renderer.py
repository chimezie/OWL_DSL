"""Horn rule rendering for Controlled Natural Language.

This module provides functionality to translate Description Logic (DL) Horn rules
and General Concept Inclusions (GCIs) into human-readable natural language sentences.
It processes logical premises and conclusions to generate narrative explanations
that describe the implications of the ontology's rules.
"""

from __future__ import annotations

from typing import Any

from fuxi.Rete.BuiltinPredicates import LOG_NS, MATH_NS, STRING_NS
from fuxi.Rete.RuleStore import N3Builtin
from pyhornedowl import PyIndexedOntology
from rdflib import BNode, RDF, RDFS, URIRef, Variable

from fuxi.Horn import PositiveConditions
from fuxi.Horn.PositiveConditions import And, Exists, Uniterm

from owl_dsl import prefix_with_indefinite_article, pretty_print_list
from owl_dsl.renderer import CNLRenderer, RDFS_LABEL
from rdflib.term import Literal

try:
    from fuxi.Rete.BuiltinPredicates import Expression
except ImportError:
    # FuXi 2.1.0 and older do not support calculations, such as math:sum

    class Expression:
        """Stands in for FuXi's class, so that no argument is taken for a calculation."""


# The words for each N3 built-in in FuXi's ``FILTERS`` (``fuxi.Rete.BuiltinPredicates``). As in the ``OWL_DSL_000001``
# templates, ``{}`` stands for the object, and the subject goes before the phrase: "?v" + "is at least 3".
# For the meaning of each, see https://w3c-cg.github.io/N3/reports/20230703/builtins.html
N3_BUILTIN_PHRASES: dict[URIRef, str] = {
    # log: whether two terms are the same term. The values are not compared, so 1 and 1.0 are different
    LOG_NS.equalTo: "is the same as {}",
    LOG_NS.notEqualTo: "is not the same as {}",
    # math: comparisons of numbers
    MATH_NS.equalTo: "is equal to {}",
    MATH_NS.notEqualTo: "is not equal to {}",
    MATH_NS.greaterThan: "is greater than {}",
    MATH_NS.notGreaterThan: "is at most {}",
    MATH_NS.lessThan: "is less than {}",
    MATH_NS.notLessThan: "is at least {}",
    # string: comparisons of text
    STRING_NS.contains: "contains the text {}",
    STRING_NS.containsIgnoringCase: "contains the text {} regardless of capitalization",
    STRING_NS.startsWith: "starts with the text {}",
    STRING_NS.endsWith: "ends with the text {}",
    STRING_NS.equalIgnoringCase: "is the same text as {} regardless of capitalization",
    STRING_NS.notEqualIgnoringCase: "differs from the text {} in more than capitalization",
    STRING_NS.matches: "matches the pattern {}",  # a regular expression, which may match any part of the text
    STRING_NS.notMatches: "does not match the pattern {}",
    # string: order. It follows the character codes, so every capital letter comes before every lowercase one
    STRING_NS.greaterThan: "comes after {} in alphabetical order",
    STRING_NS.notGreaterThan: "does not come after {} in alphabetical order",
    STRING_NS.lessThan: "comes before {} in alphabetical order",
    STRING_NS.notLessThan: "does not come before {} in alphabetical order",
}

# The words for each calculation in FuXi's ``FUNCTIONS``. A calculation stands in place of one side of a built-in, so each
# phrase reads as a noun: "?v is at least" + "the sum of ?w and 5". ``{0}`` and ``{1}`` are the arguments of a calculation
# that takes two, and ``{all}`` is the list of them, for a calculation that takes any number
N3_FUNCTION_PHRASES: dict[URIRef, str] = {
    MATH_NS.sum: "the sum of {all}",
    MATH_NS.difference: "the result of subtracting {1} from {0}",
    MATH_NS.product: "the product of {all}",
    MATH_NS.quotient: "the result of dividing {0} by {1}",
    MATH_NS.integerQuotient: "the rounded-down result of dividing {0} by {1}",
    MATH_NS.remainder: "the remainder of dividing {0} by {1}",
}


def n3_builtin_phrase(operator: URIRef) -> str:
    """Return the phrase template of an N3 built-in, with ``{}`` in place of its object.

    Args:
        operator: IRI of the built-in, which FuXi keeps in ``N3Builtin.uri``.

    Returns:
        The template from :data:`N3_BUILTIN_PHRASES`.

    Raises:
        NotImplementedError: If the built-in has no phrase.

    Examples:
        >>> n3_builtin_phrase(MATH_NS.notLessThan).format("?w")
        'is at least ?w'
    """
    try:
        return N3_BUILTIN_PHRASES[operator]
    except KeyError:
        raise NotImplementedError(
            f"The N3 built-in {operator} has no phrase. Add one to N3_BUILTIN_PHRASES."
        ) from None


def n3_function_phrase(function: URIRef, arguments: list[str]) -> str:
    """Return the words for an N3 calculation, with its arguments filled in.

    Args:
        function: IRI of the calculation, which FuXi keeps in ``Expression.function``.
        arguments: The text of each argument, in the order of ``Expression.args``.

    Returns:
        The phrase from :data:`N3_FUNCTION_PHRASES`, with the arguments in their places.

    Raises:
        NotImplementedError: If the calculation has no phrase.

    Examples:
        >>> n3_function_phrase(MATH_NS.sum, ["?w", "5"])
        'the sum of ?w and 5'
        >>> n3_function_phrase(MATH_NS.difference, ["?w", "5"])
        'the result of subtracting 5 from ?w'
    """
    try:
        phrase = N3_FUNCTION_PHRASES[function]
    except KeyError:
        raise NotImplementedError(
            f"The N3 calculation {function} has no phrase. Add one to N3_FUNCTION_PHRASES."
        ) from None
    return phrase.format(
        *arguments, all=pretty_print_list(arguments, and_char=", and ")
    )


class RuleRenderer(CNLRenderer):
    """Renders FuXi Horn rules as CNL sentences using ontology phrase templates.

    Inherits OWL class/property CNL rendering from :class:`~owl_dsl.renderer.CNLRenderer`
    and adds :meth:`render_rule` / :meth:`render_rule_component` for Horn logic.

    Property phrase templates (``OWL_DSL_000001`` annotation values) must be
    loaded into :attr:`relevant_role_restriction_cnl_phrasing` before calling
    :meth:`render_rule`.  Use
    :func:`~owl_dsl.annotations.configure_cnl_from_annotations` to do this from
    the ontology's annotation graph.

    Args:
        ontology: ``PyIndexedOntology`` object whose properties carry the CNL
            annotation templates.
        ontology_namespace: Base URI string of the ontology namespace, used to
            resolve entity labels via ``get_annotations(term, RDFS_LABEL)``.
        verbose: Passed through to :class:`~owl_dsl.renderer.CNLRenderer`.
        custom_role_rendering: When ``True`` (default) CNL phrase templates are
            used; when ``False`` property names are rendered in DL syntax.
        lowercase_labels: When ``True`` (default) entity labels are lower-cased
            before rendering, matching standard OBO Foundry conventions.
        collect_definition_info: Passed through to
            :class:`~owl_dsl.renderer.CNLRenderer`.
    """

    def __init__(
        self,
        ontology: PyIndexedOntology | None,
        ontology_namespace: str,
        verbose: bool = False,
        custom_role_rendering: bool = True,
        lowercase_labels: bool = True,
        collect_definition_info: bool | None = None,
    ) -> None:
        super().__init__(
            ontology=ontology,
            ontology_namespace=ontology_namespace,
            verbose=verbose,
            custom_role_rendering=custom_role_rendering,
            lowercase_labels=lowercase_labels,
            collect_definition_info=collect_definition_info,
        )

    def render_rule(self, rule) -> str:
        """Render a FuXi ``HornClause`` as a CNL sentence.

        Dispatches to :meth:`render_rule_component` for body and head, then
        assembles the final sentence.  A body that is a single class-membership
        Uniterm (``?x rdf:type :C``), with a head that is about ``?x``, produces
        the ``"Every …"`` form; any other rule produces the ``"If …, then …"``
        conditional form (see :meth:`subject_named_by_every`).

        Args:
            rule: A FuXi ``HornClause`` (element of the list returned by
                :func:`fuxi.Horn.HornRules.HornFromN3`).

        Returns:
            A single CNL sentence ending with ``"."``.

        Example — universal rule (body is a class-membership Uniterm)::

            # "Every Web Slinger has flying as their means of locomotion."

        Example — conditional rule (body is a conjunction)::

            # "If ?x has ?y as their parent and ?y has ?z as their sister,
            #  then ?x has ?z as their aunt."

        .. seealso::
            :func:`~owl_dsl.annotations.configure_cnl_from_annotations` —
            must be called before ``render_rule`` to populate phrase templates.
        """
        variables = [
            *(
                rule.formula.body.variables
                if isinstance(rule.formula.body, And)
                else rule.declare
            )
        ]
        named_subject = self.subject_named_by_every(rule)
        head = self.render_rule_component(
            rule.formula.head,
            named_subject=named_subject,
            body_variables=variables,
        )
        body = self.render_rule_component(
            rule.formula.body, named_subject=named_subject, rendering_body=True
        )
        rule_phrase = (
            f"{body} {head}."
            if named_subject is not None
            else f"If {body}, then {head}."
        )
        return rule_phrase

    def subject_named_by_every(self, rule) -> Variable | None:
        """Return the variable that ``"Every …"`` names in the sentence for *rule*.

        ``"Every heart …"`` takes the place of ``?x``, so it suits a rule only if:

        * the body is a single class membership of a variable, such as
          ``?x a :Heart``;
        * every statement of the head has the same ``?x`` as its subject;
        * the head does not mention ``?x`` anywhere else.

        Any other rule needs the conditional form: ``"If ?x is a heart, then …"``.

        The subject may also be a blank node, because such a statement only
        describes something unnamed that another statement of the head mentions.

        Args:
            rule: A FuXi ``HornClause``.

        Returns:
            The subject of the body, or ``None`` if the rule needs the
            conditional form.
        """
        body = rule.formula.body
        if not (isinstance(body, Uniterm) and self.is_class_membership_uniterm(body)):
            return None
        subject = body.arg[0]
        statements = list(rule.formula.head)  # a single Uniterm yields itself
        head_subjects = {
            statement.arg[0]
            for statement in statements
            if not isinstance(statement.arg[0], BNode)
        }
        is_mentioned_again = any(
            subject in statement.arg[1:] for statement in statements
        )
        return (
            subject
            if isinstance(subject, Variable)
            and head_subjects == {subject}
            and not is_mentioned_again
            else None
        )

    def get_term_label(self, term: str) -> str:
        """Return the ``rdfs:label`` of an ontology entity identified by IRI.

        Args:
            term: IRI string of the entity (e.g. ``"http://example.org/aunt"``).

        Returns:
            The first ``rdfs:label`` value, as a plain string.

        Raises:
            AttributeError: If the IRI is not found in the ontology.
        """
        if isinstance(term, Literal):
            return None
        elif self.ontology is not None:
            labels = self.ontology.get_annotations(term, RDFS_LABEL)
            if labels:
                return labels[0]

        graph = getattr(self, "_rdflib_graph", None)
        if graph is not None:
            term_ref = term if isinstance(term, URIRef) else URIRef(str(term))
            label = graph.value(term_ref, RDFS.label)
            if label is not None:
                return str(label)

        term_str = str(term)
        if "#" in term_str:
            return term_str.rsplit("#", 1)[-1]
        if "/" in term_str:
            return term_str.rsplit("/", 1)[-1]
        return term_str

    def render_rule_component(
        self,
        rule_component: PositiveConditions,
        named_subject: Variable | None = None,
        body_variables: list[Variable] | None = None,
        rendering_body: bool = False,
        unnamed: dict[BNode, str] | None = None,
    ) -> str:
        """Recursively render one component of a Horn rule body or head.

        Handles these structural cases:

        **Single Uniterm** — a triple pattern ``(subject, predicate, object)``:

        * ``rdf:type`` predicate → class membership.  As the whole body, if its
          subject is *named_subject*: ``"Every <label>"``.  Otherwise:
          ``"?x is a(n) <label>"``.
        * Other predicate → property assertion.  The registered CNL template for
          the predicate (index 0, singular form) is filled with the rendered
          object term.

        Any other statement begins with its subject, unless the subject is
        *named_subject*, which ``"Every <label>"`` has already named.

        **Conjunction (And)** — iterates over member Uniterms, interleaving
        class-membership Uniterms immediately before the property triples that
        reference their variables, producing readable output such as::

            "?x has ?y as their parent and ?y has ?z as their sister"

        **Built-in (N3Builtin)** — a comparison, worded with
        :data:`N3_BUILTIN_PHRASES`.

        **Existential (Exists)** — statements about something unnamed, which is
        worded by its class: ``"?x has some organ as their location"``.

        Args:
            rule_component: A :class:`~fuxi.Horn.PositiveConditions.Uniterm`,
                :class:`~fuxi.Horn.PositiveConditions.And`,
                :class:`~fuxi.Horn.PositiveConditions.Exists` or
                :class:`~fuxi.Rete.RuleStore.N3Builtin`.
            named_subject: The variable that the body names with ``"Every …"``,
                such as ``?x`` in ``"Every heart"``.  The body is worded in this
                way only if its subject is this variable.  A statement
                in the head leaves its subject out if it is this variable:
                ``"is an organ"``.  ``None`` means that no subject has been
                named, so every statement names its own: ``"?x is an organ"``.
            body_variables: Variables declared in the rule body, used when
                rendering the head of a conjunction-body rule.
            rendering_body: ``True`` when rendering the body fragment; affects
                whether class-membership Uniterms emit ``"Every …"`` vs.
                ``"a(n) …"``.
            unnamed: The words for the blank nodes of an ``Exists``, such as
                ``"some organ"``.  See :meth:`render_condition_argument`.

        Returns:
            The rendered phrase fragment (no trailing punctuation).

        Raises:
            NotImplementedError: If there is no wording for this kind of
                component, or for the operator of a built-in.

        Note:
            If a property predicate has no CNL template in
            :attr:`relevant_role_restriction_cnl_phrasing`, a default template
            ``"has {} as their <label>"`` is derived from the property's
            ``rdfs:label`` as a fallback.
        """
        if isinstance(rule_component, Uniterm):
            object_term = rule_component.arg[-1]
            if self.is_class_membership_uniterm(rule_component):
                class_label = self.get_term_label(object_term)
                if rendering_body and rule_component.arg[0] == named_subject:
                    # Universal antecedent: "Every <C>"
                    return f"Every {class_label}"
                else:
                    # "?x is a(n) <C>", or "is a(n) <C>" if "Every ..." has named ?x
                    subject = rule_component.arg[0]
                    subject_prefix = (
                        f"{self.render_condition_argument(subject, unnamed)} "
                        if subject != named_subject
                        else ""
                    )
                    return f"{subject_prefix}is {prefix_with_indefinite_article(class_label)}"
            else:
                custom_phrases = self.relevant_role_restriction_cnl_phrasing.get(
                    rule_component.op
                )
                if custom_phrases is None:
                    prop_label = self.get_term_label(rule_component.op)
                    custom_phrases = (f"has {{}} as their {prop_label}",)
                subject, object_ = rule_component.arg
                # Leave the subject out only if "Every <C>" has already named it.
                subject_prefix = (
                    f"{self.render_condition_argument(subject, unnamed)} "
                    if subject != named_subject
                    else ""
                )
                return (
                    f"{subject_prefix}"
                    f"{custom_phrases[0].format(self.render_condition_argument(object_, unnamed))}"
                )
        elif isinstance(rule_component, N3Builtin):
            if rule_component.uri not in N3_BUILTIN_PHRASES:
                raise NotImplementedError(
                    f"Unsupported builtin operator: {rule_component.uri}"
                )
            built_in_phrase = (
                f"{self.render_condition_argument(rule_component.argument)} "
                f"{N3_BUILTIN_PHRASES[rule_component.uri].format(
                        self.render_condition_argument(rule_component.result))}"
            )
            return built_in_phrase

        elif isinstance(rule_component, Exists):
            unnamed = dict.fromkeys(rule_component.declare, "something")
            statements = []
            classified = []  # the unnamed things with a class, in the order of the head
            for statement in rule_component.formula:  # a Uniterm yields itself
                subject = statement.arg[0]
                if (
                    self.is_class_membership_uniterm(statement)
                    and unnamed.get(subject) == "something"
                ):
                    # The first class of an unnamed thing gives its words, and needs no
                    # statement of its own.
                    unnamed[subject] = f"some {self.get_term_label(statement.arg[-1])}"
                    classified.append(subject)
                else:
                    statements.append(statement)
            fragments = [
                self.render_rule_component(
                    statement, named_subject=named_subject, unnamed=unnamed
                )
                for statement in statements
            ]
            # Say that an unnamed thing exists if no other statement mentions it.
            mentioned = {term for statement in statements for term in statement.arg}
            fragments += [
                f"there is {unnamed[node]}"
                for node in classified
                if node not in mentioned
            ]
            return pretty_print_list(fragments, and_char=", and ")

        elif isinstance(rule_component, And):
            fragments: list[str] = []
            processed_conditions: set[int] = set()

            # Pre-render all items once; pairs of (rendered string, original Uniterm)
            items = [
                (
                    self.render_rule_component(
                        i,
                        named_subject=named_subject,
                        rendering_body=rendering_body,
                        unnamed=unnamed,
                    ),
                    i,
                )
                for i in rule_component
            ]

            for rule_string, condition in items:
                if id(condition) in processed_conditions:
                    continue

                # Collect variables in this condition that also appear in a class-membership Uniterm
                vars: list[Variable] = []
                class_instance_variables: dict[Variable, Uniterm] = {}
                for var in [i for i in condition.variables]:
                    for component in [
                        i
                        for i in rule_component
                        if i != condition
                        and isinstance(i, Uniterm)
                        and self.is_class_membership_uniterm(i)
                        and var in i.variables
                    ]:
                        # Insert the class-membership fragment immediately before this property fragment
                        class_instance_variables[var] = component
                        vars.append(var)
                        break

                if any(var in class_instance_variables for var in vars):
                    # Emit each class-membership fragment once, then the current property fragment
                    for var in vars:
                        if var in class_instance_variables:
                            membership_component = class_instance_variables[var]
                            if id(membership_component) not in processed_conditions:
                                membership_string = next(
                                    s for s, c in items if c is membership_component
                                )
                                fragments.append(membership_string)
                                processed_conditions.add(id(membership_component))
                    fragments.append(rule_string)
                else:
                    # No class-membership context;
                    fragments.append(rule_string)
                processed_conditions.add(id(condition))

            return pretty_print_list(fragments, and_char=", and ")

        raise NotImplementedError(
            f"No wording for this kind of rule component: {type(rule_component).__name__}"
        )

    def is_class_membership_uniterm(self, rule_component: Uniterm) -> bool:
        """Return ``True`` if *rule_component* asserts ``rdf:type`` membership.

        A Uniterm is a class-membership assertion when its predicate is
        ``rdf:type``; these are rendered as ``"Every <C>"`` (body) or
        ``"a(n) <C>"`` (head) rather than via a property phrase template.

        Args:
            rule_component: The Uniterm to inspect.

        Returns:
            ``True`` iff ``rule_component.op == rdf:type``.

        Examples:
            >>> from unittest.mock import MagicMock
            >>> from rdflib import RDF, URIRef
            >>> from fuxi.Horn.PositiveConditions import Uniterm
            >>> uniterm_type = MagicMock(spec=Uniterm)
            >>> uniterm_type.op = RDF.type
            >>> renderer = MagicMock(spec=RuleRenderer)
            >>> RuleRenderer.is_class_membership_uniterm(renderer, uniterm_type)
            True
            >>> uniterm_prop = MagicMock(spec=Uniterm)
            >>> uniterm_prop.op = URIRef("http://example.org/parent")
            >>> RuleRenderer.is_class_membership_uniterm(renderer, uniterm_prop)
            False
        """
        return rule_component.op == RDF.type

    def render_condition_argument(
        self, object_term, unnamed: dict[BNode, str] | None = None
    ) -> str:
        """Render a single Uniterm argument as a CNL token.

        Variables become ``"?<name>"``; IRI terms are looked up in the ontology
        and their ``rdfs:label`` is returned.

        Args:
            object_term: A :class:`rdflib.Variable` or an IRI string/URIRef.
            unnamed: The words for each blank node of an ``Exists``: its class,
                such as ``"some organ"``, or ``"something"`` if it has none.

        Returns:
            ``"?<name>"`` for variables; the entity's ``rdfs:label`` for IRIs;
            the words in *unnamed* for blank nodes.

        Examples:
            >>> from rdflib import Variable
            >>> from unittest.mock import MagicMock
            >>> renderer = MagicMock(spec=RuleRenderer)
            >>> RuleRenderer.render_condition_argument(renderer, Variable("x"))
            '?x'
        """
        if unnamed and object_term in unnamed:
            return unnamed[object_term]
        return (
            n3_function_phrase(
                object_term.function,
                [self.render_condition_argument(arg) for arg in object_term.args],
            )
            if isinstance(object_term, Expression)
            else (
                f"?{object_term}"
                if isinstance(object_term, Variable)
                else (
                    f"'{str(object_term)}'"
                    if isinstance(object_term, Literal)
                    else self.get_term_label(object_term)
                )
            )
        )
