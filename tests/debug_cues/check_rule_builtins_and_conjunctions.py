"""
Re-check the debugging cues documented for built-ins and mixed rule bodies in ``RuleRenderer`` (issue #8)

The cues render the rules of the four tests. See ``pdb_cues.py`` for what is checked.

Run: ``uv run python tests/debug_cues/check_rule_builtins_and_conjunctions.py``
"""

import sys
import tempfile
from pathlib import Path

from pdb_cues import REPO, Cue, check_all

FOLDER = Path(tempfile.mkdtemp())
RENDERER = "src/owl_dsl/rule_renderer.py"
IS_BUILTIN = "type(rule_component).__name__ == 'N3Builtin'"


def program(name: str, rule: str) -> list[str]:
    """
    Write a script that renders one rule as the tests do, and return the arguments that run it.

    name: the name of the script.
    rule: the rule, in N3.
    """
    script = FOLDER / f"{name}.py"
    script.write_text(f"""import sys
sys.path.insert(0, {str(REPO / 'tests')!r})
from test_unhandled_input import HEAD, render
render(HEAD + {rule!r})
""")
    return [str(script)]


VARIABLES = program(
    "variables",
    "{ ?x :n ?v . ?x :startsOn ?w . ?v math:notLessThan ?w } => { ?x :partOf ?v } .",
)
LITERAL = program(
    "literal", "{ ?x :n ?v . ?v math:notLessThan 3 } => { ?x :partOf ?v } ."
)
MIXED = program(
    "mixed", "{ ?v :n ?d . ?v a :Visit . ?d math:notLessThan 3 } => { ?v :partOf ?d } ."
)
MEMBERSHIP = program(
    "membership", "{ ?v a :Visit . ?v :startsOn ?d } => { ?v :partOf ?d } ."
)

CUES = [
    # test_builtin_with_variable_arguments_renders
    Cue(
        RENDERER,
        239,
        "elif isinstance(rule_component, And):",
        IS_BUILTIN,
        [
            ("str(rule_component.uri)", "#notLessThan"),
            ("rule_component.argument.n3()", "'?v'"),
            ("rule_component.result.n3()", "'?w'"),
            ("hasattr(rule_component, 'arg')", "False"),
        ],
        VARIABLES,
    ),
    Cue(
        RENDERER,
        285,
        'return pretty_print_list([i[0] for i in items], and_char=", and ")',
        "",
        [
            ("items[2][0]", "None"),
            ("items[0][0]", "'?x has the number ?v'"),
        ],
        VARIABLES,
    ),
    # test_builtin_with_literal_argument_does_not_render_none
    Cue(
        RENDERER,
        239,
        "elif isinstance(rule_component, And):",
        IS_BUILTIN,
        [
            ("type(rule_component.result).__name__", "'Literal'"),
            ("str(rule_component.result)", "'3'"),
        ],
        LITERAL,
    ),
    Cue(
        RENDERER,
        111,
        'if body.startswith("Every ")',
        "",
        [
            ("body", "'?x has the number ?v and None'"),
        ],
        LITERAL,
    ),
    # test_conjunctive_body_with_class_membership_atom
    Cue(
        RENDERER,
        203,
        'return f"Every {class_label}"',
        "",
        [
            ("class_label", "'visit'"),
            ("rendering_body", "True"),
        ],
        MEMBERSHIP,
    ),
    Cue(
        RENDERER,
        111,
        'if body.startswith("Every ")',
        "",
        [
            ("body", "'Every visit and ?v starts on ?d'"),
            ("head", "'?v is part of ?d'"),
        ],
        MEMBERSHIP,
    ),
    # test_builtin_after_a_property_and_a_class_membership_renders
    Cue(
        RENDERER,
        256,
        "for var in [i for i in condition.arg if isinstance(i, Variable)]:",
        "type(condition).__name__ == 'N3Builtin'",
        [
            ("hasattr(condition, 'arg')", "False"),
            ("len(condition.variables)", "1"),
            ("fragments", "['Every visit', '?v has the number ?d']"),
        ],
        MIXED,
    ),
]


if __name__ == "__main__":
    sys.exit(check_all(CUES))
