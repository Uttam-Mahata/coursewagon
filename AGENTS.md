# Repository Guidelines

## Project Structure

- `angular-client/` contains the Angular frontend. Feature components, shared UI, and services live in `src/app/`. Put static assets in `public/` and environment configuration in `src/environments/`. Keep Angular specs beside the code they test.
- `python-server/` contains the FastAPI backend. `app.py` is the entry point. Put HTTP handlers in `routes/`, business logic in `services/`, database access in `repositories/`, and SQLAlchemy models in `models/`. Course generation uses Google ADK definitions in `agents/`. Backend tests live in `tests/`.

## Build and Local Development

- From `angular-client/`, run `npm ci` to install locked dependencies, `npm start` to serve at `http://localhost:4200`, and `npm run build` to produce the production bundle in `dist/`.
- From `python-server/`, use Python 3.12 or newer. Create a virtual environment with `uv venv`, activate it with `source .venv/bin/activate`, and install dependencies with `uv pip install -r requirements.txt`. Copy `.env.example` to `.env` on first setup and configure local credentials and `DATABASE_URL`. Run `uvicorn app:app --reload` to serve the API at `http://localhost:8000`. Keep credentials out of Git.

## Coding Style

- Follow `angular-client/.editorconfig` for two-space indentation and single quotes in TypeScript. Use descriptive names such as `course-preview.component.ts` and keep application logic in services.
- Follow PEP 8 in Python. Use four-space indentation, `snake_case` for functions and modules, and type hints for new interfaces.

## Testing

- In `angular-client/`, run `npm test -- --watch=false` for Jasmine tests through Karma. Add colocated `*.spec.ts` files.
- In `python-server/`, install `pytest` in the active environment and run `python -m pytest tests/`. Name new test files `test_*.py`. Run a focused check with `python -m pytest tests/test_cache.py -v`. Cover new behavior and bug fixes.

## Commits and Pull Requests

Use Conventional Commits with an optional scope, for example `fix(auth): handle expired reset links`. Explain what changed and why in the PR, list the checks you ran, link related issues, and include screenshots for visual changes. Update relevant documentation and request maintainer review.
