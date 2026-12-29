"""
Re-check the debugging cues documented for the crash on ontologies that are not in an RDF format

The cues run the same calls as the test, on the test's ontology in OWL functional syntax. See ``pdb_cues.py`` for what
is checked.

Run: ``uv run python tests/debug_cues/check_annotations_need_rdf_file.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all

sys.path.insert(0, str(REPO / "tests"))
from test_performance_hotspots import ONTOLOGY_OFN  # noqa: E402

FOLDER = Path(tempfile.mkdtemp())
OFN_FILE = FOLDER / "onto.ofn"
OFN_FILE.write_text(ONTOLOGY_OFN)
SCRIPT = FOLDER / "repro.py"
SCRIPT.write_text(f"""import sys
sys.path.insert(0, {str(REPO / 'tests')!r})
from test_performance_hotspots import configure
configure({str(OFN_FILE)!r})
""")
PROGRAM = [str(SCRIPT)]

CUES = [
    # The annotations are already in memory.
    Cue(
        "src/owl_dsl/annotations.py",
        418,
        "annotation_graph = load_annotations_graph(ontology, owl_url_or_path)",
        "",
        [
            ("type(ontology).__name__", "'PyIndexedOntology'"),
            (
                "ontology.get_annotations('http://example.org/onto#partOf', "
                "'http://purl.org/ontology-dsl#OWL_DSL_000001')",
                "['is a component of {}']",
            ),
        ],
        PROGRAM,
    ),
    # The file is parsed again, by a library that cannot read it.
    Cue(
        "src/owl_dsl/annotations.py",
        325,
        "graph.parse(owl_url_or_path)",
        "",
        [
            ("hasattr(ontology, 'world')", "False"),
            ("owl_url_or_path", ".ofn"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
