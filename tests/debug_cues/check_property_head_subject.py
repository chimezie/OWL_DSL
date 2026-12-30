"""
Re-check the debugging cues documented for the missing subject in a rule from one property to another

The test runs in-process, so each cue runs its first case under ``python -m pdb -m pytest`` with ``--runxfail``. See
``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_property_head_subject.py``
"""

import sys

from pdb_cues import Cue, check_all

NODE = "tests/test_rule_cli_issues.py::test_a_property_head_keeps_its_subject_after_a_property_body[same-direction]"
PROGRAM = ["-m", "pytest", NODE, "--runxfail", "-s", "-q", "-p", "no:cacheprovider"]
RENDERER = "src/owl_dsl/rule_renderer.py"

CUES = [
    # The property branch leaves the subject out of the head.
    Cue(
        RENDERER,
        226,
        "subject_prefix = (",
        "not rendering_body",
        [
            ("subject.n3()", "'?x'"),
            ("body_is_conjunction", "False"),
        ],
        PROGRAM,
    ),
    # The body does not start with "Every", so the head should have named its subject.
    Cue(
        RENDERER,
        111,
        'if body.startswith("Every ")',
        "",
        [
            ("body", "'?x has ?y as their location'"),
            ("head", "'has ?y as their near'"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
