# Contributing to UniShield 360

Thank you for your interest in improving UniShield 360. This guide explains how the project is organised and how to propose changes.

## Ground rules

- Be respectful. All participation is governed by the [Code of Conduct](CODE_OF_CONDUCT.md).
- Never commit personal data. That includes databases, camera captures, face images and dataset images. The `.gitignore` blocks the common cases; please double-check before committing.
- Report security problems privately as described in [SECURITY.md](SECURITY.md), never in a public issue.

## How the project is developed

The rebuild follows the [30-module roadmap](docs/roadmap.md). Each module is planned, implemented with tests, and released as a version tag. When you open an issue or pull request, mention the module it relates to.

## Development setup

See the [Quick Start](README.md#-quick-start) in the README. In short:

```bash
python scripts/download_weights.py
cd backend && python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"   # macOS/Linux: .venv/bin/pip
cd ../frontend && npm install
```

Before opening a pull request that touches the backend, run from `backend/`:

```bash
pytest
ruff check .
ruff format --check .
```

Every new endpoint must declare who may call it (`require_roles(...)` or `CurrentUser` from `app/api/deps.py`) and get a row in the permission matrix in `tests/test_rbac.py` and [docs/authentication.md](docs/authentication.md). In tests, the `client` fixture is signed in as an administrator, `client_as(Role.X)` gives any role, and `anon` is not signed in.

For the frontend, run `npm run typecheck` and `npm run lint` (zero warnings allowed) from `frontend/`, and call the API only through `src/lib/api.ts`.

The ML tooling installs on top of the backend (`pip install -e backend` then `pip install -e "ml[dev]"`). Before a pull request that touches `ml/` or `backend/app/cv/`, run `pytest`, `ruff check .` and `ruff format --check .` from `ml/`. Never commit images, videos, labels or evaluation reports of real people: `ml/datasets/` and `ml/runs/` are git-ignored for that reason. See [docs/model-evaluation.md](docs/model-evaluation.md).

Every push and pull request runs the same checks in GitHub Actions, plus the backend tests on PostgreSQL, CodeQL and a Docker build; a pull request needs them green. If you change backend dependencies in `pyproject.toml`, regenerate `backend/requirements.lock` with `python scripts/lock_backend.py` (needs Docker).

Use `python -m app.db seed` for demo data; never commit or share real student data. Every model change needs an Alembic migration. Follow the workflow in [docs/database.md](docs/database.md#writing-a-new-migration), which ends with `alembic check` reporting no differences.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<scope>): <summary>

feat(attendance): lock sessions on the server after submission
fix(cv): map all 7 detector classes
docs(ml): add evaluation protocol
```

Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `perf`, `build`.
Common scopes: `backend`, `frontend`, `cv`, `ml`, `attendance`, `auth`, `db`, `repo`, `docs`.

## Pull requests

1. Keep each pull request focused on a single change.
2. Add or update tests for any behaviour you change.
3. Update the documentation and `CHANGELOG.md` (under **Unreleased**) when user-facing behaviour changes.
4. Make sure every check passes. From Module 5 onward this includes CI: tests, linting and type checks.
5. Fill in the pull-request template, including any privacy implications.

## Code style

- **Python:** PEP 8, type hints on public functions, 100-character lines. Ruff and mypy become mandatory in Module 5.
- **TypeScript/React:** strict TypeScript and the project ESLint configuration.
- **Formatting:** follow `.editorconfig` (LF line endings, UTF-8, final newline).
