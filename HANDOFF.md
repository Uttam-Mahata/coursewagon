# CourseWagon development handoff

Read [AGENTS.md](AGENTS.md) for repository conventions. The working tree includes existing Angular and Python changes alongside this UI work. Review the current diff before editing, and preserve work outside your task.

## Angular UI

- [Global styles](angular-client/src/styles.css) define the CourseWagon palette. Mulberry is the primary action color, with emerald and gold used for icons and supporting accents. Light and dark modes have their own foreground and surface tokens.
- [The navbar](angular-client/src/app/app.component.html) and [the browser tab](angular-client/src/index.html) share [the CourseWagon SVG logo](angular-client/public/coursewagon.svg).
- [The shared icon component](angular-client/src/app/shared/ui-icon/ui-icon.component.ts) renders icons from [the local Lucide sprite](angular-client/public/icons/lucide.svg). Font Awesome is still used for feature-specific icons and brand marks.
- [The homepage](angular-client/src/app/home/home.component.html) shows a sample course outline and visible Step 1–3 labels. [How It Works](angular-client/src/app/how-it-works/how-it-works.component.html) uses outline icons and visible Step 1–4 labels. On mobile, each numbered card appears before its screenshot.
- Headings use solid colors, cards use neutral borders, and the app retains Plus Jakarta Sans.

## Run locally

Start Angular from the repository root with npm if available:

```bash
cd angular-client
npm ci
npm start
```

The Angular CLI also runs directly with Bun:

```bash
cd angular-client
bun install --no-save
bun --bun node_modules/@angular/cli/bin/ng.js serve
```

Open [the course catalog](http://localhost:4200/courses/browse) for a connectivity check that does not require signing in. The backend development CORS configuration allows port 4200, and the local Angular environment points to the API on port 8000.

The normal backend command uses Python 3.12 and the dependencies in the project lockfile:

```bash
cd python-server
uv sync --locked --python 3.12
uv run --no-sync uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

The current application also imports packages declared in [requirements.txt](python-server/requirements.txt), including `slowapi` and Google ADK, that were missing from the locked environment during setup. Use that file to identify missing dependencies. A normal startup requires working OCI object storage configuration and runs migrations against the configured database. Check the database target before starting against a shared environment.

## Last verified state

- Both local servers responded at handoff. [FastAPI health](http://localhost:8000/health) returned version `1.0.3`, and Chrome confirmed that the catalog on port 4200 received HTTP 200 from `GET /api/learning/courses?limit=12&offset=0`.
- The local API smoke test was launched with `uv` using a temporary launcher at `/tmp/cw-local-api.py` and an environment at `/tmp/cw-api-dev-env`. These paths are specific to this machine. The launcher uses an empty SQLite database, in-memory rate limiting, and disables OCI uploads. SQL Server-specific migrations failed against SQLite, as expected for this smoke test. An empty course catalog is expected.
- The Angular production build passed after the palette change, and the latest development build passed after removing gradient text. Browser checks covered the homepage and How It Works numbering at desktop and mobile widths, the SVG icons, the mobile menu, and theme switching.
- All 15 Jasmine specs passed in Chrome through a temporary harness after Karma failed to start under Bun. The regular npm/Node Karma run remains unverified.

## Open blocker

Google sign-in returns `401 deleted_client` for Firebase project `coursewagon`. The configured OAuth web client needs to be restored or replaced in the Google Cloud and Firebase consoles before sign-in can be tested end to end. The public catalog check already verifies frontend-to-backend connectivity. [Firebase OAuth troubleshooting](https://firebase.google.com/docs/auth/faq-and-troubleshooting)
