"""
Re-check the debugging cues documented for the entity lists that the renderer rebuilds

The cues render the test's class with two properties. See ``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_entity_iri_set_rebuilt.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all

SCRIPT = Path(tempfile.mkdtemp()) / "repro.py"
SCRIPT.write_text(f"""import sys
sys.path.insert(0, {str(REPO / 'tests')!r})
from test_performance_hotspots import entity_list_calls
entity_list_calls(2)
""")
PROGRAM = [str(SCRIPT)]

CUES = [
    # The set of known IRIs is built a second time.
    Cue(
        "src/owl_dsl/renderer.py",
        736,
        "known.update(self.ontology.get_classes())",
        "len(self._entity_by_iri) == 1",
        [
            ("len(self._entity_by_iri)", "1"),
            ("self.ontology.calls['get_classes']", "1"),
        ],
        PROGRAM,
    ),
    # The data properties are listed again.
    Cue(
        "src/owl_dsl/renderer.py",
        930,
        "is_data_prop = prop_iri in self.ontology.get_data_properties()",
        "len(self._entity_by_iri) == 2",
        [
            ("self.ontology.calls['get_data_properties']", "4"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
