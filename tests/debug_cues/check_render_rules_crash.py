"""
Re-check the debugging cues documented for the crash of ``owl_dsl.render_rules``

The test calls the command through Click's ``CliRunner``, which captures the streams that pdb needs. Each cue therefore
runs the command itself under ``python -m pdb -m owl_dsl.rule_cli``, on the test's ontology. See ``pdb_cues.py`` for
what is checked.

Run: ``uv run python tests/debug_cues/check_render_rules_crash.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all
from rdflib import Graph

sys.path.insert(0, str(REPO / "tests"))
from test_rule_cli_issues import ONTOLOGY  # noqa: E402

OWL_FILE = Path(tempfile.mkdtemp()) / "onto.owl"
Graph().parse(data=ONTOLOGY, format="turtle").serialize(OWL_FILE, format="xml")
PROGRAM = ["-m", "owl_dsl.rule_cli", str(OWL_FILE)]

CUES = [
    # The renderer is given an owlready2 ontology.
    Cue(
        "src/owl_dsl/rule_cli.py",
        171,
        "renderer = RuleRenderer(ontology, ontology_namespace_baseuri, verbose=verbose)",
        "",
        [
            ("type(ontology).__name__", "'Ontology'"),
            ("len(program)", "2"),
        ],
        PROGRAM,
    ),
    # owlready2 returns None for the py-horned-owl method.
    Cue(
        "src/owl_dsl/renderer.py",
        334,
        "result.update(self.ontology.get_object_properties())",
        "",
        [
            ("self.ontology.get_object_properties", "None"),
        ],
        PROGRAM,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
