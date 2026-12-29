"""
Shared machinery for checking documented debugging cues

The AGENTS.md convention "Debugging Failing Tests" asks for each failing replicating test to document breakpoints,
their conditions, the expressions to evaluate and the values those expressions hold. Line numbers drift as code is
edited, so every ``check_*.py`` script in this folder re-checks its cues mechanically with the helpers here:

1. ``check_location`` confirms that the documented code is still on the documented line. If it is not, it reports
   where the code moved, so that the docstring can be updated.
2. ``run_cue`` runs the reproduction under ``python -m pdb`` in batch mode, with the breakpoint, its condition and
   absolute paths. It confirms that the breakpoint stops and that each expression prints the documented value.

A cue that is not hit is reported rather than treated as a crash. After a correct fix, some cues are expected to stop
firing; each test's ``## Debugging`` section says which.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
MARKER = "=== value ==="


@dataclass
class Cue:
    """
    One documented breakpoint.

    path: file, relative to the repository root.
    line: the documented line number.
    code: the code expected on that line, stripped of indentation.
    condition: the breakpoint condition, or '' for none.
    checks: pairs of (expression to print, substring its printed value must contain).
    program: what pdb runs, after ``python -m pdb``: a script path, or ``-m module`` and its arguments.
    """

    path: str
    line: int
    code: str
    condition: str
    checks: list[tuple[str, str]]
    program: Sequence[str] = ()


def check_location(cue: Cue) -> bool:
    """
    Report whether the cue's code is still on its documented line, and where it moved if not.

    cue: the breakpoint to check.
    """
    lines = (REPO / cue.path).read_text().splitlines()
    if cue.line <= len(lines) and lines[cue.line - 1].strip() == cue.code:
        return True
    found = [n for n, text in enumerate(lines, 1) if text.strip() == cue.code]
    print(
        f'  MOVED: {cue.code!r} is not on line {cue.line}; found on line(s) {found or "none"}'
    )
    return False


def run_cue(cue: Cue, cwd: Path = REPO) -> bool:
    """
    Run the cue's program under pdb with its breakpoint, and compare each printed value with the documented one.

    cue: the breakpoint to check.
    cwd: the directory to run the program in (where any relative input files are).
    """
    target = f"{REPO / cue.path}:{cue.line}" + (
        f", {cue.condition}" if cue.condition else ""
    )
    # Print a marker before each value so the output can be split per expression; quit after the last one.
    commands = "".join(f"p {MARKER!r}\np {expr}\n" for expr, _ in cue.checks) + "q\n"
    done = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "pdb",
            "-c",
            f"b {target}",
            "-c",
            "continue",
            *cue.program,
        ],
        input=commands,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
        cwd=cwd,
    )
    if f"{REPO / cue.path}({cue.line})" not in done.stdout:
        print("  NOT HIT: the breakpoint never stopped (expected only after a fix)")
        return False
    # pdb echoes each value after the next prompt: "(Pdb) '=== value ==='\n(Pdb) <value>\n(Pdb) ..."
    chunks = done.stdout.split(repr(MARKER))[1:]
    values = [
        chunk.split("(Pdb) ", 1)[-1].split("\n(Pdb)")[0].strip() for chunk in chunks
    ]
    ok = len(values) == len(cue.checks)
    for (expr, expected), value in zip(cue.checks, values, strict=False):
        match = expected in value
        ok &= match
        print(
            f'  {"ok " if match else "BAD"} {expr} -> {value}'
            + ("" if match else f"   (expected {expected!r})")
        )
    return ok


def check_all(cues: Sequence[Cue], cwd: Path = REPO) -> int:
    """
    Check every cue in order and print a summary; return 0 only when all are in place, hit, and print their values.

    cues: the breakpoints to check.
    cwd: the directory to run each program in.
    """
    results = []
    for number, cue in enumerate(cues, 1):
        print(
            f"Cue {number}: {cue.path}:{cue.line}  {cue.code}"
            + (f"  [if {cue.condition}]" if cue.condition else "")
        )
        results.append(check_location(cue) and run_cue(cue, cwd))
    print(f"\n{sum(results)} of {len(results)} cues confirmed")
    return 0 if all(results) else 1
