"""
Re-check the debugging cue documented for the spaCy model that is loaded on every call

The cue is about the second stop at one breakpoint. The reproduction therefore sets a name in the ``owl_dsl`` module
after its first call, and the condition waits for that name. See ``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_spacy_model_reloaded.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import Cue, check_all

SCRIPT = Path(tempfile.mkdtemp()) / "repro.py"
SCRIPT.write_text("""import owl_dsl
owl_dsl._get_nlp()
owl_dsl.second_call = True
owl_dsl._get_nlp()
""")

CUES = [
    # The second call reaches the load again.
    Cue(
        "src/owl_dsl/__init__.py",
        38,
        'return spacy.load("en_core_web_sm")',
        "'second_call' in globals()",
        [
            ("_nlp_loaded", "False"),
            ("globals()['nlp']", "None"),
        ],
        [str(SCRIPT)],
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
