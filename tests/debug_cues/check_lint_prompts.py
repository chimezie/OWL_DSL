"""
Re-check the debugging cues documented for the questions that ``lint_ontology`` asks, and the templates it misses

These cues belong to issue #6.

The test calls the command through Click's ``CliRunner``, which captures the streams that pdb needs. Each cue therefore
runs the command itself, on the ontology of its test. See ``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_lint_prompts.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all

sys.path.insert(0, str(REPO / "tests"))
from test_unhandled_input import ANNOTATED, UNLABELLED  # noqa: E402

FOLDER = Path(tempfile.mkdtemp())
OPTIONS = [
    "-m",
    "owl_dsl.cli",
    "-a",
    "lint_ontology",
    "--ontology-uri",
    "http://example.org/onto",
    "--ontology-namespace-baseuri",
    "http://example.org/onto#",
]
(FOLDER / "unlabelled.ttl").write_text(UNLABELLED)
(FOLDER / "annotated.ttl").write_text(ANNOTATED)
PROGRAM = [*OPTIONS, str(FOLDER / "unlabelled.ttl")]
ANNOTATED_PROGRAM = [*OPTIONS, str(FOLDER / "annotated.ttl")]

CUES = [
    # A term without a label.
    Cue(
        "src/owl_dsl/cli.py",
        459,
        "if label is None and (",
        "label is None",
        [
            ("iri", "'http://example.org/onto#Unlabelled'"),
            ("is_class", "True"),
            ("is_property", "False"),
            ("__import__('sys').stdin.isatty()", "False"),
        ],
        PROGRAM,
    ),
    # The question.
    Cue(
        "src/owl_dsl/cli.py",
        477,
        "label = input(",
        "",
        [
            ("local_name", "'Unlabelled'"),
        ],
        PROGRAM,
    ),
    # The templates of a property were not found.
    Cue(
        "src/owl_dsl/cli.py",
        459,
        "if label is None and (",
        "is_property and label is None",
        [
            ("iri", "'http://example.org/onto#partOf'"),
            ("type(iri).__name__", "'str'"),
            ("len(list(graph.predicates(iri)))", "0"),
            ("len(list(graph.predicates(URIRef(iri))))", "2"),
            ("cnl_annotations", "set()"),
        ],
        ANNOTATED_PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
