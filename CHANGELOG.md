# Changelog

## 🚀 Major Evolution: The 1.0 Milestone
The 1.0 release marks a fundamental shift from a lightweight rendering utility to a robust OWL 2 EL reasoning and rule-rendering engine.

* **Semantic Standardization**: Migrated the ontology annotation namespace to `http://purl.org/ontology-dsl#` to ensure self-describing, portable ontologies.
* **Rule-Based Rendering**: Introduced the `RuleRenderer` to support FuXi Horn rules, expanding capability beyond simple class definitions.
* **Reasoning Capabilities**: Integrated EL++ profile support for tractable TBox reasoning, including reflexive roles and range restrictions.
* **Core Engine Upgrade**: Transitioned to `py-horned-owl` for an axiom-centric, high-performance ontology model.

---

## [Unreleased]

### Changed
- **BREAKING**: `OWL_DSL_000004`, `OWL_DSL_000005` and `OWL_DSL_000006` no longer
  accept an RDF collection, and raise `owl_dsl.RDFCollectionAnnotationDeprecated`.
  Repeat the annotation for each value instead. Definition properties from an
  ontology are now tried in alphabetical order.
- **BREAKING**: `resolve_definition_properties(handler, ontology,
  configuration_file, verbose)` no longer takes the path of the ontology, and
  returns only the definition properties. `ontology` must be a py-horned-owl
  `PyIndexedOntology` or `None`.
- **BREAKING**: `apply_annotations_to_handler` takes a `PyIndexedOntology`
  instead of an rdflib graph, and returns only the definition properties.
  `load_annotations_graph`, `load_global_annotations` and
  `load_property_annotations` are removed.
- **BREAKING**: In RDF files, the `OWL_DSL_*` annotation properties must be
  declared. py-horned-owl leaves out annotations of undeclared properties.
- `owl_dsl.reason` reads the annotations only from the given file, and no longer
  from the ontologies that it imports.
- The diff that `lint_ontology` prints shows only the statements it adds.

- A class that uses a property declared only in an imported ontology raises
  `owl_dsl.PyHornedOWLUndeclaredPropertyException`, which says how to avoid the
  error. It is a `ValueError`, like the unclear error it replaces.

- `RuleRenderer.render_rule_component` takes `named_subject` instead of
  `body_is_conjunction`, and raises a `NotImplementedError` for a part of a rule
  that it cannot word. It used to write `None` into the sentence.
- "Every ..." is used only if the whole conclusion of a rule is about the member
  of the class. Other rules read "If ..., then ...".
- **BREAKING**: `owl_dsl.render_rules` reads the ontology only from a file, and no
  longer has the `--sqlite-file` option. It does no reasoning, so it does not
  use owlready2.
- FuXi 2.1.0 or later is required. Calculations in rules, such as `math:sum`,
  need a FuXi later than 2.1.0.

### Fixed
- `RuleRenderer` words the N3 built-ins (`math:`, `string:` and `log:`
  comparisons) and the calculations in them. They became `None` or raised an
  error (#8).
- A rule body that mixes classes and properties reads "If ..., then ..." (#8).
- The sentence for a subclass rule no longer contains a variable: "Every heart is
  an organ." (#17).
- The conclusion of a rule from one property to another names its subject (#18).
- A conclusion about something unnamed is worded: "Every heart has some organ as
  their location." It used to be `None` (#19).
- `owl_dsl.render_rules` no longer crashes on every ontology, and reads every format
  that py-horned-owl does (#20).
- Ontologies in OWL functional syntax and OWL/XML can be rendered. They used to
  stop with a `ParserError` (#5).
- `OWL_DSL_000006` on an ontology no longer raises an `AttributeError`.
- `OWL_DSL.owl` is well-formed for py-horned-owl.
- Nested conditions read as relative clauses: "a person that plays a role",
  or "something that plays a role" when no class is named.
- Unions render with "or" (two-member unions said "and").
- Universal (allValuesFrom) restrictions keep "only"; they were phrased as
  existential ones, and could be merged with them into one sentence.
- Later sentences that start with class names keep their verb ("It is a ...").
- `py-horned-owl` is held below 3.0, whose API differs.

## [1.0.1] - 2026-09-27

### Fixed
- Pin minimum FuXi version to `fuxi>=2.0.1` for Horn rule rendering
  (`owl_dsl.render_rules`, `RuleRenderer`), which relies on the latest
  FuXi release's DLP and N3 rule APIs.

## [1.0.0] - 2026-09-26

### Changed
- **BREAKING**: OWL_DSL annotation namespace is now `http://purl.org/ontology-dsl#` (previously `https://github.com/chimezie/OWL_DSL/tree/main/ontology_configurations/`). Ontologies using the old URI must migrate.
- **Horn rule** rendering implementation
- Added **py-horned-owl** dependency
- Updated **configuration** instructions
- **Truth-maintenance graph** maintainance and serialization
- Support for **ASK** in BGP interlocution helper (sparql_interlocution_basic_graph_pattern)

### Added
- **Reasoning Context**: Documentation and tool support now explicitly recognize the EL++ profile capabilities:
- Supports tractable TBox reasoning (subsumption, classification) for large biomedical ontologies.
- Handles reflexive roles and range restrictions under defined syntactic constraints to maintain tractability.
- Distinguishes between intensional (TBox) and extensional (ABox) reasoning tasks.

## [0.4.2] - 2026-08-01

### Added
- `render_class` now honors the same ontology self-describing configuration as the
  reasoner: embedded OWL_DSL annotations (`OWL_DSL_000001`–`OWL_DSL_000007`) are
  applied to the CNL renderer and override any `--configuration-file`-derived
  definition properties / phrasing when present.

### Changed
- Resolution precedence for CNL configuration is now: embedded ontology
  annotations (self-describing) → explicit `--configuration-file` → auto-discovered
  `<stem>.cnl.yaml` naming convention. When an ontology carries embedded
  annotations, they win over a passed config file at the Python layer.

## [0.2.2] - 2025-07-25

### Added
- Module-level and function-level docstrings across all core modules
- MkDocs documentation site with mkdocstrings auto-generated API reference
- CONTRIBUTING.md with development setup and contribution guidelines
- CHANGELOG.md for version tracking
- Standalone examples in the `examples/` directory
- OWL_DSL annotation ontology configuration (`OWL_DSL.CNL.yaml`)
- `lint_ontology` action for `owl_dsl.review` command
- `--exact-class-labels` flag to preserve original label casing

### Fixed
- AGENTS.md incorrectly specified "TypeScript" instead of "Python" in Code Standards

## [0.2.1] - 2025-07-14

### Added
- SNOMED CT CNL configuration example
- BUG bacterial sepsis CNL rendering documentation

## [0.2.0] - 2025-07-10

### Added
- Initial public release
- `owl_dsl.review` CLI with `render_class`, `find_properties`, `find_classes` actions
- `owl_dsl.reason` CLI with `explain_logical_inferences` action
- `owl_dsl.render_rules` CLI for Horn rule rendering
- CNL configuration system with YAML configuration files
- OWL annotation-driven configuration
- Owlready2 and owlapy integration
- ELK reasoner support via ROBOT explain
- FMA and Uberon ontology examples
