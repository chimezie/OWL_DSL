# OWL_DSL Project

This project helps to render [OWL 2 ontologies](https://www.w3.org/TR/owl-overview/) as natural language sentences
that a domain expert without knowledge of [Description Logic](https://en.wikipedia.org/wiki/Description_logic) or mathematical logic can understand.
It primarily uses [py-horned-owl](https://ontology-tools.github.io/py-horned-owl/) (a Rust-backed, axiom-centric OWL model)
for ontology loading and rendering, and [owlapy](https://github.com/dice-group/owlapy) for ELK reasoning and Manchester
syntax parsing.

## Loading an ontology
An ontology is loaded directly from an OWL file using py-horned-owl:

```python
from pyhornedowl import open_ontology
ontology = open_ontology(owl_url_or_path)
```

An instance of `owl_dsl.renderer.CNLRenderer` can be instantiated:
```python
renderer = CNLRenderer(ontology, ontology_namespace_uri)
```

A configuration file (`configuration_file`), a YAML file, can be used with the renderer to get the definition properties:

```python
from owl_dsl.annotations import resolve_definition_properties
definition_properties = resolve_definition_properties(handler, None, configuration_file)
```

Most importantly, `renderer` has a `handle_owl_class` method that takes a class IRI string
and returns a human-readable description of the class as a string.

The rendering capability, which should have full unit test coverage, is designed to provide a clear and concise 
representation of OWL classes in a natural language format and is in the `owl_dsl.renderer` module.

The SQLite backend used by the reasoning path can be destroyed by removing the corresponding SQLite file (`sqlite_file`):
```python
os.remove(sqlite_file)
```

## Project Structure

- `src/owl_dsl/` - Core code for the application
- `src/owl_dsl/cli.py` - The core library for the owl_dsl.review command
- `src/owl_dsl/reasoner.py` - The core library for the owl_dsl.reason command
- `tests/` - Contains unit tests for the owl_dsl commands

## Rule rendering (added in v1.0.1)

`RuleRenderer` (extends `CNLRenderer`) renders FuXi Horn rules from N3 as CNL sentences, using shared `OWL_DSL_000001` templates.

- CLI: `owl_dsl.render_rules`
- Python: `owl_dsl.rule_renderer.RuleRenderer.render_rule`
- Example: `tests/test_introspective_rule_rendering.py`

## General Principles
- **BEFORE** making any changes I didn't ask for you **MUST** tell me first
- **Script deterministic work.** Don't do reproducible, deterministic work in an ad hoc fashion; write a script for it. All deterministic tasks should be done by a deterministic system, i.e., a script (or a logic-based rule evaluation mechanism).
- **Third-party issues.** When issues in third-party tools are uncovered and the locations of their local git repositories are known:
    1. Create tests that replicate the issue.
    2. Document those tests well enough to capture the context of the issue in markup that can be used directly to create a git issue, to understand what the failing test exercises (for unfixed issues), and to know how to address it.

## Writing and Documentation Language

- For PR descriptions, code comments, commit messages, and requirement/planning documentation, always translate your internal AI language into simplified, readable, proper English. Your English output must pass an English professor's language test.
- When writing plans or requirement documentation, avoid the term "gates". Instead, use "decision tree" or "threshold" for the noun and verb senses.

## Python Language and Style

- Python 3.12+, unless otherwise specified.
- Try to stick to 120 characters per line.
- Be Pythonic. Avoid complex abstract class hierarchies for their own sake, though classes are fine in many usage patterns (dictionaries, dynamic dispatch, etc.).
- Don't use Pydantic; use dataclasses instead.
- Use type hints in moderation; don't litter the code with them.
    - No excess imports and symbols, e.g. use `type | None` rather than `Optional[type]`.
- Use iterator patterns as much as practical, along with functional programming approaches, including partials (currying) and decorators.

## Concurrency

- Use async (e.g. `asyncio`) wherever it makes sense.
- Avoid multithreading; multiprocessing is OK.
    - Multiprocessing for CPU-bound concurrency.
    - asyncio for I/O-bound, cooperative work, etc.

## Docstrings and Comments

- Document as many functions, classes, data structures, and modules that are not self-explanatory as possible.
    - The top of every module should have a docstring that tells a narrative of the module's purpose.
    - Methods and functions should document their arguments.
- Use a decent amount of comments: not *too* many, just enough that anybody familiar with the code can use them as a reference point. They are not meant to teach a newcomer every intricacy of the code, only to keep the savvy reader oriented.
- If it saves a line, put a comment after a line rather than above it, with the standard two spaces before the comment character, e.g. `CODE  # COMMENT`.
    - If that would break the 120-character guideline, put the comment above the line instead, as is standard convention.

## Packaging and Project Layout

- If there is a `pyproject.toml` in place, use it as the reference for coding conventions, builds, installs, etc.
- Basic packaging preferences, including when you have to supply your own `pyproject.toml`:
    - Prefer the hatchling build system over setuptools, poetry, etc. Avoid setuptools as much as possible. No `setup.py`.
    - Reusable Python modules are developed in the `src` folder and installed with e.g. `uv pip install .`, which includes proper mapping to the Python package namespace via `tool.hatch.build.sources`.
    - A CLI provided as part of a library should still be properly installed via `[project.scripts]` entry points, live in `src/cli/`, be installed via uv, and expose a `main()` function. Use `click` if complex options or command-line arguments are needed.

## Environment and Tooling (uv)

- Use uv, but pay attention to the following.
- **uv venv gotcha:** `uv run` uses the project's `.venv/` (auto-created), ignoring `$VIRTUAL_ENV`. `uv pip install` does the opposite: it follows `$VIRTUAL_ENV`, NOT the project `.venv/`. So `uv pip install .` run from inside an outer venv will *not* update what `uv run` sees. Either deactivate the outer venv before installing, or let `uv run` manage things.
- **`uv.lock` is not part of this dev loop:** `uv pip install` ignores `uv.lock` entirely, so nothing above ever consults a lock; a committed `uv.lock` is inert here, not a reproducibility guarantee. Only `uv sync` reads/writes it, and `uv sync` makes the target environment an *exact mirror* of the lock: it prunes anything not in that lockfile. That's actively wrong for a venv shared by more than one project (it strips out the other project's packages), and it tailors the environment to a single lockfile. We deliberately do **not** rely on `uv.lock` for reproducibility; prefer testing the actual built distribution via `uv pip install .`. If a specific repo genuinely needs locked, reproducible installs, adopt `uv sync` wholesale for that repo and give it its own dedicated (non-shared) venv.
- **Debugging package issues:** when modules aren't importing correctly after installation, check:
    - That you are in the correct virtualenv (you may have to ask the developer).
    - The package structure in site-packages (e.g. `ls -la /path/to/site-packages/package_name/`).

## Testing
- When issues are found, create tests that replicate the issue. Document those tests well enough to capture the context of the issue in markup that can be used directly to create a git issue, to understand what the failing test exercises (for unfixed issues), and to know how to address it.
- Keep the default run fast, cheap, and deterministic (unit tests only).
- Tests that hit unowned code or live services (DB, HTTP, browser) are integration tests:
    - Mark them `@pytest.mark.integration` and register the marker.
    - Exclude them by default via `addopts = '-m "not integration"'` in `pyproject.toml`.
- Don't mock third-party internals. Own the boundary and ship a real in-memory implementation alongside the production one.
- Let callers inject the `httpx.AsyncClient` so tests can use `MockTransport`.

## LLM Prompts

- Prompts sent to LLMs (Claude, OpenAI, OpenRouter, etc.) are content, not code.
- Keep them in [WordLoom](https://github.com/OoriData/WordLoom/) `.loom.toml` files under `prompts/`, loaded through a shared `prompts.py` module.
- Use WordLoom's [file inclusion](https://github.com/OoriData/WordLoom/blob/main/implementation.md#extension-file-inclusion) (`file:` / `glob:` / `dir:`) to compose prompts from external assets rather than pasting them into TOML.
- No inline `system = 'You are...'` strings in Python source.
- See the `python-prompting` skill for the full pattern.

## Debugging Failing Tests

When a failing test is to be fixed, the developer makes the fix (unless you are given explicit permission to do so and, in which case, this debugging section would not apply). 
The agent diagnoses the failure, then gives the developer, in its reply, everything needed to debug it: the run configuration, the rerun loop, the breakpoints with their conditions and current values, and cues to the solution (where to change, what to test for, what the test requires). The agent does not edit library code unless asked to, and it does not give finished code for the fix.

Every `xfail` replicating test carries a `## Debugging` section in its docstring, after `## How to fix` and before the
`Replicating test:` line. It lets a developer step through the failure in the PyDev debugger (PyCharm) and know when the
fix is complete. Write it as follows.
- **Write for a developer who has not read the code.** Before any breakpoint, explain in full sentences what a user sees,
  and provide sufficient background context needed to understand the line at fault. Define each library, class and term when it first appears. 
- **Say how the test reports the failure.** Name the exception or assertion that the developer will see, and where. If
  something catches the original error, say so, but the explanation of the exception should serve as further, informative context 
- **Explain every value.** For each expression at a breakpoint that is relevant to the underlying issue (or its resolution) provide its current value, what it should be after fix, and what it
  tells the developer about the defect.
- **Keep the defect and the fix apart.** Say whether a line of code causes the problem, shows it, or is where the fix belongs.
- **Describe the fix by its behaviour.** Say what it must achieve, where it belongs and why, without giving finished code.
- **How to run it.** Give the pytest node ID and say whether the failure happens in the test process or in a subprocess
  (for example a `fuxi.cli.*` command run through `subprocess`).
    - In-process: debug the pytest configuration for that node ID, with `--runxfail` under *Additional Arguments*, so
      that the strict `xfail` marker does not hide the real failure.
    - Subprocess: either enable *Attach to subprocess automatically while debugging* (Settings → Build, Execution,
      Deployment → Python Debugger), or give a *Module name* run configuration (`fuxi.cli.proof`, …) with the exact
      parameters and the input files to create.
- **A rerun loop** that stops when the test passes:
  `until uv run pytest '<node id>' --runxfail -q --tb=short; do read -p 'Edit, then press Enter to rerun… '; done`
- **Breakpoints, in the order they are hit.** For each one, give:
    - The location: `path:line`, the function, and the code on that line. Line numbers move as code is edited, so the
      code text is what to search for. A breakpoint must sit on an executable line, never on a comment or a blank line.
    - A condition, when the line is hit more than once, so that the debugger stops only on the case that matters.
    - The expressions to evaluate (*Evaluate Expression*, Alt+F8, or *Watches*), with their values **now** and
      **after the fix**.
    - Whether the breakpoint should still fire after the fix. A breakpoint that no longer fires can be the sign of a
      correct fix (for example, a lazy generator that no longer needs to backtrack), so say so.
- **Layers.** When fixing one cause exposes the next, list the layers in order. For each, give the error it raises and
  the test that exposes it.
- **Verify the cues by script before writing them down.** Run the reproduction under `python -m pdb` in batch mode,
  with absolute paths in `b <path>:<line>, <condition>`, and print the documented expressions. Record the values it
  prints, not the values you expect. Keep that check as a script in `tests/debug_cues/` (one per issue, for example
  `check_s3.py`), so the cues can be re-verified after the code moves.
- These scripts are local debugging aids: git ignores the folder, so never commit them, and do not mention them in docstrings or issues.
- **Name the commit** that the line numbers and values were recorded on. Run Black before recording them. After each
  merge, rerun the cue scripts and correct the cues of the issues that are still open.
- **Verify the "after" values too.** Apply a trial fix in a scratch copy, never in the repository, and run every
  documented command there. A reproduction command must succeed once the defect is fixed; if it still fails, it has
  found another defect.
- **Warn about the tempting wrong fix.** If an obvious change passes the test but breaks something else, say so, and name
  the control test that guards against it.
- **Tests that capture the terminal** (for example, through Click's `CliRunner`) cannot be debugged with `pdb`. Say so,
  and have the cue script run the command directly.
- **Performance defects** that raise no error need no breakpoints. Give a measuring script that exits with 0 only when
  the defect is fixed.
- **Skipped is not passed.** If a test needs an optional dependency, say so in its docstring, and make sure that CI
  installs it. Read the number of skipped tests in the CI log, not only the result.
- **Several defects at once.** Give the order, the branch for each, and the expected test totals after each step. Defects
  that change the same function share a branch.
- **Before pushing a fix**, run `git show --stat HEAD` and confirm that it lists both the library file and the test file.
  Wait for `gh pr checks --watch` before merging.
- **When the test is fixed**, remove its xfail marker, delete its cue script, and reduce its docstring to the issue as it originally was: what was wrong, why, and what the test exercises. Leave out debugging, cues and the fix, which the commit covers. Correct any introduction that still says the test fails.
- **Explain the obvious alternative.** If an existing argument or helper looks sufficient, say why it is or is not.
- **Separate needed changes from optional ones**, and say what must be deleted.
- **Read the output, not only the test result**. Give the exact output to expect, and say when a test passes with a wrong one. Try variations of the input, such as another order, on the trial fix.