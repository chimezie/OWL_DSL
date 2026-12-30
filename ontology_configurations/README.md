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

`OWL_DSL_000004`, `OWL_DSL_000005` and `OWL_DSL_000006` annotate the ontology itself. To give one of them several values, repeat the
annotation. RDF collections are no longer supported.
