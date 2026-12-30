# OWL_DSL

A Python library for transforming OWL ontologies into human-readable Controlled Natural Language (CNL).
It bridges the gap between formal Description Logic (DL) and domain experts by rendering OWL 2 ontology class
expressions, Horn rules, and logical entailments as fluent English NL sentences in a configurable way, 
for use with Natural Language Processing tools such as Large Language Models (LLMs).

It primarily targets the [OWL 2 EL profile](https://www.w3.org/TR/owl2-profiles/#Feature_Overview)
while maintaining broad compatibility with other OWL 2 profiles.

## Table of Contents

- [Core Concepts](#core-concepts)
- [Dependencies](#dependencies)
- [Installation](#installation)
- [Getting Started (Python API)](#getting-started-python-api)
- [Configuration](#configuration)
  - [OWL Annotation Properties](#owl-annotation-properties)
  - [YAML Configuration File](#yaml-configuration-file)
- [CLI Tools](#cli-tools)
  - [owl_dsl.review](#owl_dslreview)
  - [owl_dsl.reason](#owl_dslreason)
  - [owl_dsl.render_rules](#owl_dslrender_rules)
- [Horn Rule Rendering (Python API)](#horn-rule-rendering-python-api)
- [Tests](#tests)
- [Citations](#citations)

## Core Concepts

OWL_DSL is built around a few key components:

- **Rendering Engine** (`owl_dsl.renderer.CNLRenderer`): Converts DL axioms into English sentences using py-horned-owl's axiom-centric model and a configurable set of phrasing templates.
- **Horn Rule Renderer** (`owl_dsl.rule_renderer.RuleRenderer`): Extends the rendering engine to translate FuXi Horn rules (parsed from Notation 3) into CNL.
- **Annotation Loading** (`owl_dsl.annotations`): Reads OWL annotation properties from an RDF graph to configure phrasing templates, definition properties, and other rendering settings.
- **CLI Tools**:
  - `owl_dsl.review`: Review class definitions, find classes/properties, load ontologies, and lint annotations.
  - `owl_dsl.reason`: Extract and explain logical entailments using the ELK reasoner via ROBOT.
  - `owl_dsl.render_rules`: Extract Horn rules from an ontology via FuXi DLP and render them as CNL sentences.
- **Configuration**: Uses either OWL annotation properties embedded in the ontology (preferred) or a YAML-based configuration-file to customize how terms are rendered. It has one such file for OBO Ontologies

## Dependencies

| Library | Purpose |
|---------|---------|
| [py-horned-owl](https://ontology-tools.github.io/py-horned-owl/) | Primary OWL library — loads and queries OWL ontologies |
| [owlready2](https://github.com/pwin/owlready2) | Legacy/limited use — reasoning path only |
| [owlapy](https://github.com/dice-group/owlapy) | OWL API for Python — Manchester parsing and reasoning |
| [rdflib](https://github.com/RDFLib/rdflib) | RDF graph library — SPARQL queries and graph manipulation |
| [Click](https://click.palletsprojects.com/) | CLI framework |
| [FuXi](https://github.com/RDFLib/FuXi) | InfixOWL syntax, DLP Horn rule extraction, and reasoning |
| [spaCy](https://spacy.io/) (optional) | Indefinite article selection (a/an) via `en_core_web_sm` |
| [ROBOT](https://robot.obolibrary.org/) (optional, for reasoning) | ELK reasoner integration for entailment explanation |

## Installation

### From PyPI

```bash
pip install owl_dsl
```

With NLP support (spaCy for indefinite article selection):

```bash
pip install owl_dsl[nlp]
```

Then download the spaCy model:

```bash
python -m spacy download en_core_web_sm
```

### From Source

```bash
git clone https://github.com/chimezie/OWL_DSL.git
cd OWL_DSL
pip install -e .
```

For development:

```bash
pip install -e ".[test,nlp,docs]"
```

### Installing with uv

```bash
git clone https://github.com/chimezie/OWL_DSL.git owl_dsl
uv venv
source .venv/bin/activate
uv pip install owl_dsl
```

## Getting Started (Python API)

The simplest way to see OWL_DSL in action is to load an ontology and render a class:

```python
from pyhornedowl import open_ontology
from owl_dsl.renderer import CNLRenderer

# 1. Load your ontology
ontology = open_ontology("path/to/ontology.owl")
handler = CNLRenderer(ontology, "http://example.org#")

# 2. Render classes to natural language
for class_iri in ontology.get_classes():
    labels = ontology.get_annotations(class_iri, "rdfs:label")
    if labels:
        print(f"{labels[0]}: {handler.handle_owl_class(class_iri)}")
```

The `CNLRenderer` analyzes the logical structure of OWL 2 classes and generates natural English descriptions, with 
automated indefinite article selection (a/an), logical constructs (AND, OR, NOT), cardinality and role restrictions, 
and custom phrasing for specific properties.

## Configuration

Configuration is resolved by a single helper, `owl_dsl.annotations.resolve_definition_properties`.

It takes an instance of `CNLRenderer`, a loaded ontology (a py-horned-owl `PyIndexedOntology`, or `None` to use only a YAML file),
an optional path to a YAML configuration file, and a verbose keyword argument. It returns the list of definition properties.
The annotations are read from the ontology in memory, so they work in every format that py-horned-owl reads.

It applies an optional YAML file first, then ontology-embedded annotations. **Annotations take precedence**:
when the ontology declares expert definition properties (`OWL_DSL_000005`), those win; otherwise the
YAML file's definition properties are kept. Phrasing templates, ignore lists, and reflexive roles
accumulate from both sources.

### OWL Annotation Properties (Preferred)

The recommended approach is to embed the CNL configuration directly in your ontology using custom OWL 2 annotation properties,
combining the rendering logic with the knowledge model so the ontology is self-documenting and portable as well as
machine-understandable.

The annotation properties are defined in the namespace
`http://purl.org/ontology-dsl#`:

| Annotation | Purpose |
|---|---|
| `OWL_DSL_000001` | Singular predicate string template (e.g., `"has {} as their means of locomotion"`) |
| `OWL_DSL_000002` | Plural predicate string template |
| `OWL_DSL_000003` | Prompt phrase using the predicate to request a definition |
| `OWL_DSL_000004` | Class inferences to ignore (class IRIs or labels) |
| `OWL_DSL_000005` | Expert definition properties (e.g., `IAO_0000115`) |
| `OWL_DSL_000006` | Standard role restriction "is phrasing" — marks properties whose CNL template is derived as `"is <label> {}"` |
| `OWL_DSL_000007` | Reflexive roles — custom phrasing for reflexive property restrictions |

`OWL_DSL_000004`, `OWL_DSL_000005` and `OWL_DSL_000006` annotate the ontology itself. To give one of them several values, repeat it:

```turtle
<http://example.org/onto> a owl:Ontology ;
    owl_dsl:OWL_DSL_000005 :definition , :otherDefinition .
```

RDF collections, such as `owl_dsl:OWL_DSL_000005 ( :definition :otherDefinition )`, are no longer supported, and raise
`owl_dsl.RDFCollectionAnnotationDeprecated`. Repeated annotations have no order, so definition properties are tried in alphabetical
order. If the order matters, use `tooling.expert_definition_properties` in a YAML file instead.

In an RDF file, also declare every `OWL_DSL_*` property that you use, for example `owl_dsl:OWL_DSL_000001 a owl:AnnotationProperty .`
Without the declaration, py-horned-owl leaves out the annotations of classes and properties, and gives no warning.

py-horned-owl does not read imported ontologies either. If a class uses a property that only an imported ontology declares, rendering it
raises `owl_dsl.PyHornedOWLUndeclaredPropertyException`. Merge the imports into one file first, for example with
[ROBOT](https://robot.obolibrary.org/merge): `robot merge --input onto.owl --output merged.owl`. You can also declare the property in
the file itself, but then give it an `rdfs:label` or phrases there too. Without them, its statements are left out of the text.

To configure a renderer from the ontology alone (the preferred approach), use
`resolve_definition_properties` with no configuration file:

```python
from owl_dsl.annotations import resolve_definition_properties

# Ontology-embedded OWL_DSL_* annotations only
definition_properties = resolve_definition_properties(handler, ontology)
```

### YAML Configuration File

You can also use an external YAML configuration file for rapid prototyping or when annotations are not available.
OWL_DSL includes a sample config in `ontology_configurations/OBO.CNL.yaml` with templates for ontologies in the
[Open Biological and Biomedical Ontology Foundry](https://obofoundry.org/).

The YAML file supports the following directives:

#### tooling.expert_definition_properties

Specifies annotation properties that carry human-readable definitions. For example, the IAO definition property:

```yaml
tooling:
  expert_definition_properties: ['http://purl.obolibrary.org/obo/IAO_0000115']
```

#### standard_role_restriction_is_phrasing

A list of property URIs whose CNL template is determined by the pattern `"is <label> {}"`, derived from the
property's `rdfs:label`.

#### role_restriction_phrasing

Custom phrasing for role restrictions, with singular, plural, and definition prompt forms:

```yaml
role_restriction_phrasing:
  'http://purl.obolibrary.org/obo/RO_0002496':
    - 'began during or after {}'
    - 'began during or after {}'
    - 'What does {} begin during or after?'
```

#### reflexive_roles

Custom phrasing for reflexive property restrictions:

```yaml
reflexive_roles:
  - 'http://purl.obolibrary.org/obo/RO_0002481':
    - 'that interacts with itself via kinase activity'
```

#### role_restriction_wo_articles

A list of property URIs for which the CNL rendering should omit indefinite articles.

To use a configuration file from Python (used as a fallback when the ontology declares
no expert definition properties):

```python
from owl_dsl.annotations import resolve_definition_properties

definition_properties = resolve_definition_properties(
    handler, ontology, configuration_file="path/to/config.yaml"
)
```

#### class_inference_to_ignore

Classes whose entailed superclasses are too general to render usefully (e.g., upper ontology terms):

```yaml
class_inference_to_ignore: ['material entity', 'anatomical entity', 'process']
```

## CLI Tools

### owl_dsl.review

The `owl_dsl.review` command lets you load ontologies, render classes, find classes/properties, and lint
annotation coverage without writing Python.

```bash
$ owl_dsl.review --help
Usage: owl_dsl.review [OPTIONS] [OWL_URL_OR_PATH]

Options:
  -a, --action [render_class|find_properties|load_owl|destroy_sqlite|
                find_classes|list_ontologies|lint_ontology]
                                  Action to perform  [required]
  --by-id                         Find ontology class by ID (otherwise by
                                  rdfs:label)
  --class-reference TEXT          The ID (or label) of the Uberon class
  --class-search TEXT             The string to use for searching for a class
                                  to use
  --regex-search / --no-regex-search
  --verbose / --no-verbose
  --exact-class-labels / --no-exact-class-labels
                                  Render OWL class labels as is (don't
                                  convert to lower case by default)
  --configuration-file TEXT       Path to configuration YAML file for NL
                                  rendering of ontology terms. When omitted,
                                  ontology-embedded OWL_DSL_* annotations are
                                  used.
  --sqlite-file TEXT              Location of SQLite file used for persistence
                                  (only needed for destroy_sqlite action)
  --prefix TEXT                   Filter properties by URI prefix (only for
                                  'find_properties' action)
  --prop-reference-label TEXT     Filter properties by rdfs:label using REGEX
                                  (only for 'find_properties' action)
  --show-property-definition-usage
                                  Show class definition examples for listed
                                  properties (only for 'find_properties'
                                  action)
  --limit INTEGER                 Limit number of results (only for
                                  'find_properties' action with
                                  --show-property-definition-usage)
  --collect-definition-info / --no-collect-definition-info
                                  Collect definition info during rendering
                                  (default: on)
  --full-definition / --no-full-definition
                                  Include logical CNL in the class summary
                                  (default: on)
  --no-textual-definition         Suppress the textual definition, show only
                                  logical CNL
  --ontology-uri TEXT             The URI of the ontology  [required]
  --ontology-namespace-baseuri TEXT
                                  The base URI of the ontology namespace
                                  [required]
  --help                          Show this message and exit.
```

The `--ontology-uri` option specifies the URI of the ontology into which the ontology is loaded.
The `--ontology-namespace-baseuri` specifies the base URI used to resolve entity local names.

OWL_DSL loads ontologies directly using `pyhornedowl.open_ontology()`. The `--sqlite-file` option is only
needed for the `destroy_sqlite` action. The `--configuration-file` option is optional for every action:
when omitted, ontology-embedded `OWL_DSL_*` annotations supply the configuration.

#### Actions

| Action | Description                                                        |
|---|--------------------------------------------------------------------|
| `load_owl` | Load an OWL file into the SQLite backend (needed for inference)    |
| `render_class` | Render an OWL class definition as CNL (default)                    |
| `find_classes` | Search for classes by label (substring or regex)                   |
| `find_properties` | List properties, optionally filtered by prefix or label regex      |
| `lint_ontology` | Interactively inspect and annotate ontology classes and properties |
| `list_ontologies` | Show all ontologies loaded in the SQLite backend                   |
| `destroy_sqlite` | Remove the SQLite persistence file                                 |

#### Rendering a Class

Once the ontology is loaded, classes can be rendered via label or local identifier:

```bash
owl_dsl.review --ontology-uri "http://purl.obolibrary.org/obo/uberon/uberon-base.owl#" \
               --configuration-file ontology_configurations/OBO.CNL.yaml \
               --sqlite-file /tmp/uberon.sqlite3 \
               --ontology-namespace-baseuri=http://purl.obolibrary.org/obo/ \
               --class-reference "vestibular aqueduct"
```

Output includes the URI, label, textual definition (from the annotation property defined in configuration),
and a logical definition rendered as CNL:

```
# http://purl.obolibrary.org/obo/UBERON_0002279 (vestibular aqueduct) #
## Textual definition ##
At the hinder part of the medial wall of the vestibule is the orifice...

## Logical definition ##
The vestibular aqueduct is defined in Uber-anatomy ontology as a foramen
of skull that is a conduit for a vein of vestibular aqueduct. It is a
foramen of skull. It is part of an osseus labyrinth vestibule. It is a
conduit for a vein of vestibular aqueduct
```

The same class can be rendered using its local identifier:

```bash
owl_dsl.review ... --by-id --class-reference UBERON_0002279
```

The `--exact-class-labels` option renders labels as-is (no lowercasing), which is useful when later referring
to classes by exact label via `--class-reference`.

#### Finding Properties

List properties filtered by URI prefix:

```bash
owl_dsl.review ... -a find_properties \
    --prefix http://purl.obolibrary.org/obo/BFO_ \
    --show-property-definition-usage --limit 1
```

The `--show-property-definition-usage` flag includes example class definitions that reference each property.
Use `--limit` to control how many examples to show per property.

### owl_dsl.reason

The `owl_dsl.reason` command explains logical entailments using the ELK reasoner (via ROBOT) and renders
justifications for General Concept Inclusion (GCI) axioms in natural language.

```bash
$ owl_dsl.reason --help
Usage: owl_dsl.reason [OPTIONS] [OWL_URL_OR_PATH]

Options:
  -a, --action [explain_logical_inferences|justify_gci]
                                  Action to perform  [required]
  --ontology-uri TEXT             The URI of the ontology  [required]
  --ontology-namespace-baseuri TEXT
                                  The base URI of the ontology namespace
                                  [required]
  --sqlite-file TEXT              Location of SQLite file used for
                                  persistence  [required]
  --configuration-file TEXT       Path to configuration YAML file for NL
                                  rendering of ontology terms. When omitted,
                                  ontology-embedded OWL_DSL_* annotations are
                                  used.
  --class-reference TEXT          The IRI (or label) of the class
  --manchester-owl-expression TEXT
                                  Manchester OWL expression for GCI (used
                                  with justify_gci)
  --by-id                         Find ontology class by ID (otherwise by
                                  rdfs:label)
  --verbose / --no-verbose
  --exact-class-labels / --no-exact-class-labels
                                  Render OWL class labels as is (don't
                                  convert to lower case by default)
  --help                          Show this message and exit.
```

#### Explaining Logical Inferences

The `explain_logical_inferences` action displays logically entailed GCI axioms
(subClassOf/subsumption) that are *not* directly asserted in the ontology, using
the ELK reasoner:

```bash
owl_dsl.reason --ontology-uri "http://purl.obolibrary.org/obo/uberon/uberon-base.owl#" \
               --configuration-file ontology_configurations/OBO.CNL.yaml \
               --sqlite-file /tmp/ontology.sqlite3 \
               --ontology-namespace-baseuri=http://purl.obolibrary.org/obo/ \
               --class-reference "vestibular aqueduct" uberon-base-plus-ro.owl
```

Output shows a chain of justifications explaining how the entailed subsumption is derived:

```
How is every 'vestibular aqueduct' (UBERON_0002279) a 'bone foramen'?

  Every vestibular aqueduct is a foramen of skull that is a conduit for
  a vein of vestibular aqueduct and vice versa.
    Every foramen of skull is a bone foramen
```

#### Skipping General Classes

Classes that are too high in an upper ontology (e.g., BFO terms) can be excluded from
entailment output via the `class_inference_to_ignore` YAML directive or, preferably,
`OWL_DSL_000004` annotations embedded in the ontology.

#### Justifying Custom GCI Axioms

The `justify_gci` action explains an arbitrary GCI axiom expressed in
[Manchester OWL 2 syntax](https://www.w3.org/TR/owl2-manchester-syntax/):

```bash
owl_dsl.reason ... -a justify_gci \
    --class-reference "histamine secretion mediated by IgE immunoglobulin" \
    --manchester-owl-expression "'process' and 'part of' some 'inflammatory response'"
```

The `--manchester-owl-expression` option accepts labels (single-quoted) to refer to classes
and properties. The command then generates a human-readable chain of justifications showing
why the subsumption holds, including domain/range axioms, subproperty chains, and
equivalence relationships.

### owl_dsl.render_rules

The `owl_dsl.render_rules` command extracts Horn rules from an OWL ontology using FuXi's
Description Logic Programming (DLP) system and renders each rule as a CNL sentence via
`RuleRenderer`.

```bash
$ owl_dsl.render_rules --help
Usage: owl_dsl.render_rules [OPTIONS] [OWL_URL_OR_PATH]

  Render Horn rules extracted from an OWL ontology as CNL sentences.

  Loads the ontology from OWL_URL_OR_PATH (a file path or URL) or from a
  previously-populated SQLite backend (--sqlite-file), extracts Horn rules
  via FuXi's DLP system, and prints each rule as a natural-language sentence.

Options:
  --ontology-uri TEXT             URI of the ontology. Inferred from the OWL
                                  file when a local path is given.
  --ontology-namespace-baseuri TEXT
                                  Base URI of the ontology namespace. Defaults
                                  to --ontology-uri when omitted.
  --sqlite-file TEXT              SQLite backend file for an already-loaded
                                   world.
  --configuration-file TEXT       YAML configuration file for CNL rendering
                                  (same format as owl_dsl.review). Supplements
                                  ontology-embedded OWL_DSL_* annotations,
                                  which take precedence.
  --skip-subclass-rules / --no-skip-subclass-rules
                                  Skip pure rdf:type → rdf:type rules (already
                                  covered by OWL class rendering).
  --verbose / --no-verbose
  --help                          Show this message and exit.

  Example (from file):
    owl_dsl.render_rules --ontology-uri http://example.org/ \
        --ontology-namespace-baseuri http://example.org/ \
        path/to/my.owl

  Example (from SQLite world):
    owl_dsl.render_rules --ontology-uri http://example.org/ \
        --ontology-namespace-baseuri http://example.org/ \
        --sqlite-file my_world.sqlite
```

Derived predicates are identified automatically from the rule heads; hybrid predicates
(those that appear both as derived and as direct facts) are reported in verbose mode.

Property phrase templates are loaded from `OWL_DSL_000001` annotations on object properties
in the ontology graph. Properties without annotations fall back to a default template
derived from the property's `rdfs:label`. An optional YAML configuration file can supplement
or override annotation-derived templates.

## Horn Rule Rendering (Python API)

The `RuleRenderer` class extends `CNLRenderer` to render FuXi Horn rules as CNL sentences, reusing the same property phrase templates that drive OWL class rendering.

A Horn rule `{ body } => { head }` is rendered as:

- `"Every <Class> <phrase>."` — when the body is a single `rdf:type` assertion (universal rule).
- `"If <body phrases>, then <head phrase>."` — when the body is a conjunction of property triples.

### Example

```python
from io import StringIO
from fuxi.Horn.HornRules import horn_from_n3
from fuxi.Horn.PositiveConditions import Uniterm
from rdflib import RDF, Graph, Namespace, URIRef, Literal
from pyhornedowl import PyIndexedOntology
from pyhornedowl.model import Class, ObjectProperty, DeclareClass, DeclareObjectProperty, IRI
from owl_dsl.rule_renderer import RuleRenderer
from owl_dsl.annotations import configure_cnl_from_annotations

BASE_URI = "http://example.org/"
OWL_DSL = Namespace("http://purl.org/ontology-dsl#")

N3_RULES = """
@prefix : <http://example.org/>.
{ ?slinger a :WebSlinger } => { ?slinger :locomotion :flying } .
{ ?heli a :Helicopter } => { ?heli :locomotion :flying } .
{ ?flyer :locomotion :flying . ?street :traffic :heavy }
    => { ?street :suitable_observer ?flyer } .
"""

program = list(horn_from_n3(StringIO(N3_RULES)))

# Use PyIndexedOntology to define the ontology structure
ontology = PyIndexedOntology()
ontology.prefix_mapping.add_default_prefix_names()
ontology.prefix_mapping.add_prefix("", Namespace(BASE_URI))

classes = [
    ("WebSlinger", "Web Slinger"),
    ("Helicopter", "Helicopter"),
    ("flying", "flying"),
    ("heavy", "heavy"),
]
for suffix, label in classes:
    ontology.add_component(DeclareClass(Class(IRI.parse(BASE_URI + suffix))))
    ontology.set_label(IRI.parse(BASE_URI + suffix), label)

properties = [
    ("locomotion", "locomotion", "has {} as their means of locomotion"),
    ("traffic", "traffic", "has {} traffic"),
    ("suitable_observer", "suitable_observer", "has {} as a suitable observer"),
]
for suffix, label, template in properties:
    ontology.add_component(DeclareObjectProperty(ObjectProperty(IRI.parse(BASE_URI + suffix))))
    ontology.set_label(IRI.parse(BASE_URI + suffix), label)

# Add CNL templates as annotations in an rdflib graph
graph = Graph()
for suffix, _, template in properties:
    iri = BASE_URI + suffix
    graph.add((URIRef(iri), OWL_DSL.OWL_DSL_000001, Literal(template)))

renderer = RuleRenderer(ontology, BASE_URI, verbose=False, lowercase_labels=False)
configure_cnl_from_annotations(renderer, graph)

for rule in program:
    # Skip pure rdf:type => rdf:type rules (rendered by CNLRenderer)
    if not (isinstance(rule.formula.body, Uniterm) and
            rule.formula.body.op == RDF.type and
            isinstance(rule.formula.head, Uniterm) and
            rule.formula.head.op == RDF.type):
        print(renderer.render_rule(rule))
```

Output:

```
Every Web Slinger has flying as their means of locomotion.
Every Helicopter has flying as their means of locomotion.
If ?flyer has flying as their means of locomotion and ?street has heavy traffic,
then ?street has ?flyer as a suitable observer.
```

### Chaining Example (Complex Rules)

Horn rules can express complex logical chains, such as describing an aunt:

```python
N3_CHAINS = """
@prefix : <http://example.org/>.
{?x :parent ?y. ?y :sister ?z} => {?x :aunt ?z} .
"""
# ... (rest of setup) ...
# Output: "If ?x has ?y as their parent and ?y has ?z as their sister, then ?x has ?z as their aunt."
```

### Rule Rendering Summary

| Body | Head | Output form |
|---|---|---|
| `?x rdf:type :C` | property triple | `Every <C-label> <phrase>.` |
| conjunction of property triples | property triple | `If <conj phrases>, then <head phrase>.` |

Pure `rdf:type => rdf:type` rules (OWL subclass axioms) are typically skipped, since `CNLRenderer` already handles OWL class rendering.

For reasoning tests, [ROBOT](https://robot.obolibrary.org/) must be installed and on your PATH.

## Citations

1. Fuchs, N. E., Kaljurand, K., & Kuhn, T. (2008). *Attempto controlled english for knowledge representation*. In Reasoning Web: 4th International Summer School 2008, Venice, Italy, September 7-11, 2008, Tutorial Lectures (pp. 104-124). Berlin, Heidelberg: Springer Berlin Heidelberg.
2. Rosse, Cornelius, and José LV Mejino Jr. *A reference ontology for biomedical informatics: the Foundational Model of Anatomy.* Journal of biomedical informatics 36.6 (2003): 478-500.
3. Ogbuji, Chimezie, and Rong Xu. *Lattices for representing and analyzing organogenesis.* Conference on Semantics in Healthcare and Life Sciences (CSHALS 2014), 2014.
