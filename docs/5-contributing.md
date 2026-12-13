# 5. Contributing

## Setup

```bash
git clone https://github.com/BHOOMIJ256/AgentShield.git
cd AgentShield
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest -q
```

On macOS/Linux use `.venv/bin/python` instead of `.venv/Scripts/python`. Python 3.10 or newer.

## How changes reach `main`

Since 2026-12-13 (decision D22) there are no feature branches or pull requests:

- **Everything is committed directly on `main`.**
- **Bhoomi closes out the project and makes every commit and push.** Hand your changes to her; she runs the checks below, commits and pushes.
- Claude, in anyone's session, edits files only. It never commits or pushes.

Before every push, both of these must pass:

```bash
.venv/Scripts/python -m pytest -q
.venv/Scripts/python demo/run.py --human deny
```

The demo is the integration test: it runs the flagship scenario with the real components and fails if any milestone check fails. Always `git pull` before starting work so nothing is overwritten.

## Definition of done

A task is done when:

- [ ] The "done when" line in your track is true
- [ ] Tests cover it, including the failure cases (what must be blocked, not just what passes)
- [ ] `pytest` passes and `python demo/run.py --human deny` passes
- [ ] [Status](3-status.md) is updated: task status, done log, "Waiting on" if relevant
- [ ] Any decision you made is in [Decisions](4-decisions.md)
- [ ] Any new term is in the [Glossary](glossary.md)

## Code conventions

Match the existing code:

- `from __future__ import annotations` at the top; type hints on public functions.
- Shared data types are frozen `dataclass`es; enums subclass `str, Enum` so they serialize as plain strings.
- Labelers and policies are small classes following the rules in [Architecture](2-architecture.md#rules-for-anything-you-plug-in).
- Comments say *why*, not *what*. A short module docstring explaining the module's job.
- Tests are plain `pytest` functions named for the behavior: `test_unparseable_sql_is_blocked`.
- **The core package has no required dependencies.** Heavy libraries (`sqlglot`, `presidio-analyzer`, an MCP SDK) go in an optional extra in `pyproject.toml`, e.g. `pip install -e ".[sql]"`, and are imported inside the module that needs them. Mention a new dependency in the commit message.

## Changing the shared contract

`model.py` and `kernel.py` are what all three of us build against.

1. Agree the change with both other members first.
2. Change the contract **and** [Architecture](2-architecture.md) in the same commit.
3. Add a decision entry to [Decisions](4-decisions.md).

## Commit messages

First line: what changed, imperative, under ~70 characters (`Add SQL classification policy`). Then a blank line and the why, if it isn't obvious.

## Weekly sync — 30 minutes

1. Each person: what landed on `main`, what's next, what's blocking (5 min each).
2. Walk the "Waiting on" table in [Status](3-status.md).
3. Decide any open questions in [Decisions](4-decisions.md) that are now blocking.
