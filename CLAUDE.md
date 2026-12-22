# blockwork-scnd

A public frame for supply chain network design. Functions, numbers and panels plug into it. The person you work with may have no coding background: explain in plain words, and say exactly what to open.

## Commands

- `uv run scnd desk` opens the desk. `uv run scnd check` checks every function and twin. `uv run pytest -q` runs the tests. `uv run ruff check src tests` lints.
- New study: `/scnd-brief`. Research a sheet: `/scnd-research`. Add a function: `/scnd-function`.

## Rules

1. This repo is public. Private functions, client names, real rates and private spec text stay out of code, tests, comments and commit notes.
2. A function computes and does nothing else. The checker refuses files, networks and imports beyond `math` and `numpy`.
3. A twin is written from the spec by a session that has not seen the Python. When they differ, fix whichever misread the spec.
4. The answer may not depend on block size, order, number of workers or a stop in the middle. `tests/test_run.py` holds that line.
5. Every figure a person reads comes from the engine. The solver only picks which networks to run.
6. Passwords and keys go in no file, log, reply or commit. `.env` stays ignored.
7. Every message a person can see is a plain sentence that says what to do next.

## Map

`contract.py` cards and rules · `library.py` reading them · `chooser.py` rules or a decision model · `assemble.py` engines · `model.py` a study as arrays · `runtime.py` running functions · `job.py` scenarios and counts · `milp.py` solver · `execute.py` the run · `results.py` the answer · `pack.py` and `lock.py` the file · `sheet.py` Excel · `world.py` facts and disruptions · `workspace.py` ties the steps together · `desk.py` and `desk/` the page · `viewer/` the panels
