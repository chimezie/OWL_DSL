"""
Re-check the debugging cues documented for the stray variable in the sentence for a subclass rule

The test runs in-process, so each cue runs it under ``python -m pdb -m pytest`` with ``--runxfail``. See ``pdb_cues.py``
for what is checked.

Run: ``uv run python tests/debug_cues/check_subclass_rule_sentence.py``
"""

import sys

from pdb_cues import Cue, check_all

NODE = (
    "tests/test_rule_cli_issues.py::test_a_subclass_rule_reads_as_an_english_sentence"
)
PROGRAM = ["-m", "pytest", NODE, "--runxfail", "-s", "-q", "-p", "no:cacheprovider"]
RENDERER = "src/owl_dsl/rule_renderer.py"

CUES = [
    # The class-membership branch always names the subject.
    Cue(
        RENDERER,
        210,
        'f"{subject_terms} is "',
        "",
        [
            ("subject_terms", "'?x'"),
            ("body_is_conjunction", "False"),
        ],
        PROGRAM,
    ),
    # The body has already named it.
    Cue(
        RENDERER,
        111,
        'if body.startswith("Every ")',
        "",
        [
            ("body", "'Every heart'"),
            ("head", "'?x is an organ'"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
