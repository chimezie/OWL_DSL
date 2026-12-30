"""
Re-check the debugging cue documented for the crash of the action ``list_ontologies``

The test calls the command through Click's ``CliRunner``, which captures the streams that pdb needs. The cue therefore
runs the command itself, on the test's ontology. See ``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_list_ontologies_prefixes.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all

sys.path.insert(0, str(REPO / "tests"))
from test_unhandled_input import PREFIXED_OFN  # noqa: E402

OFN_FILE = Path(tempfile.mkdtemp()) / "onto.ofn"
OFN_FILE.write_text(PREFIXED_OFN)
PROGRAM = [
    "-m",
    "owl_dsl.cli",
    "-a",
    "list_ontologies",
    "--ontology-uri",
    "http://example.org/onto",
    "--ontology-namespace-baseuri",
    "http://example.org/onto#",
    str(OFN_FILE),
]

CUES = [
    # The method does not exist, although the prefixes are there.
    Cue(
        "src/owl_dsl/cli.py",
        408,
        "for p, ns in onto.prefix_mapping.get_prefixes().items():",
        "",
        [
            ("num_classes", "2"),
            ("hasattr(onto.prefix_mapping, 'get_prefixes')", "False"),
            ("len(list(onto.prefix_mapping))", "2"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
