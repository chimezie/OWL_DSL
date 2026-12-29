"""
Re-check the debugging cues documented for an equivalence between undeclared classes (issue #7)

The test calls the command through Click's ``CliRunner``, which captures the streams that pdb needs. Each cue therefore
runs the command itself, on the test's ontology. See ``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_undeclared_equivalence.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all

sys.path.insert(0, str(REPO / "tests"))
from test_unhandled_input import UNDECLARED  # noqa: E402

TTL_FILE = Path(tempfile.mkdtemp()) / "onto.ttl"
TTL_FILE.write_text(UNDECLARED)
PROGRAM = [
    "-m",
    "owl_dsl.cli",
    "-a",
    "lint_ontology",
    "--ontology-uri",
    "http://example.org/onto",
    "--ontology-namespace-baseuri",
    "http://example.org/onto#",
    str(TTL_FILE),
]

CUES = [
    # The file is opened. The second documented breakpoint is not reached until the fix, so it is not checked here.
    Cue(
        "src/owl_dsl/cli.py",
        418,
        "onto = pyhornedowl.open_ontology(owl_url_or_path)",
        "",
        [
            ("action", "'lint_ontology'"),
            ("open(owl_url_or_path).read().count('a owl:Class')", "1"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
