"""
Measure whether the commands look up labels in constant time, for issue #4

Without py-horned-owl's indexes, each annotation lookup scans the whole ontology, so an action that looks up every
class takes time proportional to the square of the ontology's size. This script runs such actions on a generated
ontology of two sizes, one four times the other, and prints how much longer the larger one takes. The growth is about
4 when lookups take constant time, and approaches 16 when they scan. Timings vary between runs, which is why this is a
script and not a test.

Run: ``uv run python tests/debug_cues/measure_open_without_indexes.py``. The exit status is 0 when every action
grows by less than the threshold.
"""

import sys
import tempfile
import time
from pathlib import Path

import pyhornedowl
from click.testing import CliRunner

from owl_dsl.cli import main as cli

NS = "http://example.org/onto#"
SIZES = (5000, 20000)
THRESHOLD = 8  # halfway, on a logarithmic scale, between linear growth (4) and quadratic growth (16)


def write_ontology(path: Path, size: int):
    """
    Write an RDF/XML ontology of labelled classes.

    path: the file to write.
    size: the number of classes.
    """
    classes = "\n".join(
        f'Declaration(Class(:C{n}))\nAnnotationAssertion(rdfs:label :C{n} "class {n}")'
        for n in range(size)
    )
    pyhornedowl.open_ontology(
        f"Prefix(:=<{NS}>)\nPrefix(rdfs:=<http://www.w3.org/2000/01/rdf-schema#>)\n"
        f"Ontology(<http://example.org/onto>\n{classes}\n)",
        "ofn",
    ).save_to_file(str(path), "owl")


def seconds(path: Path, *options: str) -> float:
    """
    Run one action of the command-line tool, and return the time that it took.

    path: the ontology file.
    options: the action and its own options.
    """
    start = time.perf_counter()
    CliRunner().invoke(
        cli,
        [
            "--ontology-uri",
            "http://example.org/onto",
            "--ontology-namespace-baseuri",
            NS,
            *options,
            str(path),
        ],
        catch_exceptions=False,
    )
    return time.perf_counter() - start


def main() -> int:
    """Print the times and the growth for each action; return 0 only when all grow by less than the threshold."""
    folder = Path(tempfile.mkdtemp())
    paths = [folder / f"classes_{size}.owl" for size in SIZES]
    for path, size in zip(paths, SIZES, strict=True):
        write_ontology(path, size)
    growths = []
    for name, *options in (
        (
            "find_classes",
            "-a",
            "find_classes",
            "--class-search",
            "nothing matches this",
        ),
        (
            "render_class by label",
            "-a",
            "render_class",
            "--class-reference",
            "nothing matches this",
        ),
    ):
        small, large = (seconds(path, *options) for path in paths)
        growths.append(large / small)
        verdict = "ok" if growths[-1] < THRESHOLD else "SCANS"
        print(
            f"{name}: {small:.2f} s for {SIZES[0]} classes, {large:.2f} s for {SIZES[1]}; "
            f"growth {growths[-1]:.1f} ({verdict})"
        )
    return 0 if max(growths) < THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
