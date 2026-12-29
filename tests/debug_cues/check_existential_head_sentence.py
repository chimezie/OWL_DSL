"""
Re-check the debugging cues documented for rules with an existential head that are worded ``None``

The test runs in-process, so each cue runs it under ``python -m pdb -m pytest`` with ``--runxfail``. See ``pdb_cues.py``
for what is checked.

Run: ``uv run python tests/debug_cues/check_existential_head_sentence.py``
"""

import sys

from pdb_cues import Cue, check_all

NODE = "tests/test_rule_cli_issues.py::test_a_rule_with_an_existential_head_is_worded"
PROGRAM = ["-m", "pytest", NODE, "--runxfail", "-s", "-q", "-p", "no:cacheprovider"]
RENDERER = "src/owl_dsl/rule_renderer.py"

CUES = [
    # An Exists matches no branch, so the method returns None.
    Cue(
        RENDERER,
        239,
        "elif isinstance(rule_component, And):",
        "not isinstance(rule_component, And)",
        [("type(rule_component).__name__", "'Exists'")],
        PROGRAM,
    ),
    # The None goes into the sentence.
    Cue(RENDERER, 111, 'if body.startswith("Every ")', "", [("head", "None")], PROGRAM),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
