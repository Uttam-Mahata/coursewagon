# CourseWagon Handoff

Read [AGENTS.md](AGENTS.md) for repository conventions. Current `main` / `origin/main` HEAD is `5b0a481`.

## Production Architecture

- **Frontend:** Angular app deployed to **Firebase Hosting** via [firebase-hosting-merge.yml](.github/workflows/firebase-hosting-merge.yml) (working directory `angular-client/`, `npm ci --legacy-peer-deps && npm run build`, CI generates `src/environments/environment.prod.ts` pointing to `https://coursewagonapi.gradientgeeks.com/api`).
  - Live URL: `https://coursewagon.gradientgeeks.com`
- **Backend API:** FastAPI (`uvicorn app:app --host 0.0.0.0 --port 8000`) built for `linux/arm64` on `ubuntu-24.04-arm` via [backend-ghcr.yml](.github/workflows/backend-ghcr.yml) → `ghcr.io/uttam-mahata/coursewagon-backend:latest`.
  - Live URL: `https://coursewagonapi.gradientgeeks.com` (Cloudflare Proxy → Nginx with Cloudflare Origin SSL on **`saltoro`**, `80.225.222.81`, `aarch64` → `127.0.0.1:8000`).
  - Docker container `coursewagon-backend` on `saltoro` is capped at `--memory=750m --cpus=0.25`, mounts `--env-file /opt/coursewagon/.env` and `-v /opt/coursewagon/oci:/home/appuser/.oci:ro` (`appuser` UID `1000`).
- **Headless AI Runner (`agy-runner` on `saser`):**
  - `agy` CLI (`1.5.25`) is installed on **`saser`** (`130.210.18.204`, Tailscale IP `100.117.201.65`).
  - Systemd service `/etc/systemd/system/agy-runner.service` on `saser` listens only on `100.117.201.65:8787` (Bearer-authenticated, `Semaphore(2)`) and runs `agy -p ... --dangerously-skip-permissions --sandbox --disable-slash-commands --output-format json` for text, structured JSON, and native `generate_image`.
  - [llm_provider.py](python-server/utils/llm_provider.py) (`LLMProviderFactory`) supports `LLM_PROVIDER=gemini` (BYOK Google ADK) or `LLM_PROVIDER=agy` (local `agy` or remote `AGY_RUNNER_URL` + `AGY_RUNNER_TOKEN`).
- **Database (TiDB Cloud Serverless):**
  - Connected via `mysql+pymysql://...` in [extensions.py](python-server/extensions.py) using system CA bundle `/etc/ssl/certs/ca-certificates.crt` (`DATABASE_URL` in `/opt/coursewagon/.env` on `saltoro`).
  - `saltoro` (`80.225.222.81`) is allowlisted in TiDB Cloud.
  - Note: `daemonized.u@gmail.com` (`user.id = 1`) has `is_admin = 1`, `role = 'both'`.
- **Object Storage (OCI Object Storage):**
  - [oci_storage_helper.py](python-server/utils/oci_storage_helper.py) uploads cover images to `coursewagon-images` (`ap-mumbai-1`, namespace `bmevu63iwfzx`, `ObjectRead`).
  - `saltoro` mounts `/opt/coursewagon/oci/` containing credentials for the dedicated least-privilege IAM user `coursewagon-storage-svc` (group `coursewagon-storage-service`, policy `coursewagon-storage-service-policy` scoped strictly to `coursewagon-images`).
- **Caching (Sharded Upstash Redis):**
  - [cache_helper.py](python-server/utils/cache_helper.py) shards keys across 5 Upstash REST databases configured in `/opt/coursewagon/.env` on `saltoro`: `default`, `courses`, `subjects`, `topics`, and `content` (with exact-key `DELETE` fast path in `delete_pattern`).

## Headless `agy` Runner Integration (CourseWagon ↔ `agy-runner`)

- **Backend Configuration ([config.py](python-server/config.py)):**
  - `LLM_PROVIDER` (default `gemini`; overridden per request via `set_current_llm_provider(...)`).
  - `AGY_RUNNER_URL` (`http://100.117.201.65:8787` on `saltoro`; falls back to local `AGY_BIN` subprocess if empty).
  - `AGY_RUNNER_TOKEN` (shared Bearer secret in `/opt/coursewagon/.env` on `saltoro` and `/opt/agy-runner/.env` on `saser`; never commit to Git).
  - `AGY_BIN` (`agy`), `AGY_MODEL` (`""`), `AGY_TIMEOUT_SECONDS` (`180`; HTTP client timeout is `timeout_seconds + 15`).
- **Backend Client ([llm_provider.py](python-server/utils/llm_provider.py)):**
  - `AgyCLIProvider` implements `generate_structured(...)`, `generate_content(...)`, and `generate_image(..., raise_on_quota=False)`.
  - `_run_remote_agy(endpoint, body)` sends `POST {AGY_RUNNER_URL}{endpoint}` with `Authorization: Bearer <AGY_RUNNER_TOKEN>`.
  - On HTTP `429` or `resource_exhausted` / `quota` in response text, raises `QuotaExhaustedError` with `retry_after_seconds` parsed via `parse_retry_after_seconds()` (adds 60s buffer; defaults to `1800s`).
- **Remote Runner (`saser`, `/opt/agy-runner/server.py`, `/etc/systemd/system/agy-runner.service`):**
  - Tailscale-only `ThreadingHTTPServer` bound to `100.117.201.65:8787`, gated by `threading.Semaphore(AGY_MAX_CONCURRENT)` (default `2`), Bearer token verified via `hmac.compare_digest`.
  - `GET /health` → `200 {"status": "ok"}`. The Bearer-protected `GET /pool` reports worker names, in-flight work, and cooldowns.
  - The [runner source](deploy/agy-runner/) uses the host and the rootless Podman containers `agy-1` and `agy-3` for images. Each has its own CLI login. The containers must be running under the same OS user as the systemd service. Set `AGY_IMAGE_CONTAINERS` to change the space-separated list.
  - The pool is deployed on `saser`. The last live image smoke test reported upstream image-model capacity errors on the three remaining workers. The HTTP runner health check and automated failover tests passed.
  - `POST /run` → accepts `{prompt, model, json_schema, timeout_seconds}`; invokes `/home/ubuntu/.local/bin/agy -p "<prompt>" --dangerously-skip-permissions --sandbox --disable-slash-commands --output-format json [--model ...] [--json-schema ...]`; parses last stdout JSON line and returns `200 {"status": "SUCCESS", "response": "..."}`.
  - `POST /generate-image` rotates across available workers within the caller’s time budget. A quota hit puts that worker into cooldown and tries another worker with a new temporary directory. Replies keep the existing `image_b64` field on success and return HTTP 429 with `Retry-After` when all workers are cooling down for quota. `POST /run` still uses the host CLI.
- **Async Content & Diagram Pipeline:**
  - `POST .../generate_content` ([content_routes.py](python-server/routes/content_routes.py), [content_service.py](python-server/services/content_service.py)) queues generation in `background_task_service` and returns `202 Accepted` to avoid Cloudflare 100s `524` timeouts; Angular ([course-content.component.ts](angular-client/src/app/course-content/course-content.component.ts), [topics-content.component.ts](angular-client/src/app/topics-content/topics-content.component.ts)) polls `GET .../content` every 5s (up to 60 attempts).
  - [diagram_helper.py](python-server/utils/diagram_helper.py) resolves `diagram://` placeholders via Wikimedia Commons first (`_build_wikimedia_queries` progressive keyword search across SVG/PNG/JPEG/WebP, mirrored to OCI), falls back to `provider.generate_image(..., raise_on_quota=True)`, and enqueues quota/transient failures into TiDB `diagram_jobs` ([diagram_job.py](python-server/models/diagram_job.py)), retried every 5 minutes by `apscheduler` `BackgroundScheduler` in [app.py](python-server/app.py) (`process_pending_diagram_jobs`).
- **Operational Commands:**
  - `ssh saser "sudo systemctl status agy-runner --no-pager"`
  - `ssh saser "sudo journalctl -u agy-runner -n 50 --no-pager"`
  - `ssh saser "/home/ubuntu/.local/bin/agy usage --json"`
  - `ssh saltoro "sudo docker logs --tail 100 coursewagon-backend"`

## Auth & Security

- **Google OAuth2 (replaced Firebase popup auth):**
  - [oauth_routes.py](python-server/routes/oauth_routes.py) exposes `GET /oauth/google/login` and `GET /oauth/google/callback` (redirect URI: `https://coursewagonapi.gradientgeeks.com/oauth/google/callback`), using `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, HMAC-signed `state`, and `HttpOnly`/`Secure` JWT cookies (`set_auth_cookies`).
  - [auth.service.ts](angular-client/src/app/services/auth/auth.service.ts) and [auth.component.ts](angular-client/src/app/auth/auth.component.ts) redirect to `/oauth/google/login` and hydrate session from `GET /api/auth/profile` on `?oauth=success`.
  - OAuth branding logos: [coursewagon-oauth-logo.png](angular-client/public/coursewagon-oauth-logo.png) (`512x512`) and [coursewagon-oauth-logo.svg](angular-client/public/coursewagon-oauth-logo.svg).
- **Hardening applied (`8045e74`):**
  - Blocking sync routes in `python-server/routes/*.py` converted from `async def` to `def` so FastAPI runs them in AnyIO's threadpool instead of freezing `uvicorn`'s event loop; course/subject cover images queue in `background_task_service` ([image_service.py](python-server/services/image_service.py)).
  - SSRF guards (`https://` only, IP resolution blocking loopback/private/link-local/CGNAT, no redirects, generic 500s) on `/api/image` and `/api/check-image` in [utility_routes.py](python-server/routes/utility_routes.py).
  - Exact origin matching (`origin in self.allowed_origins`) and cookie-auth CSRF origin checks on state-changing `/api/` calls in [origin_validation_middleware.py](python-server/middleware/origin_validation_middleware.py).
  - `ENVIRONMENT=production` set on `saltoro`; `test_auth_router` gated behind `if not IS_PRODUCTION:` in [app.py](python-server/app.py).

## Local Tooling & MCP

- `~/.gemini/config/mcp_config.json` has `openwa` (`https://openwa.uttammahata.in/mcp`) and `TiDB` (`uvx --from pytidb[mcp] --with mcp<2 tidb-mcp-server`).
- Local `~/.oci/` has the `coursewagon@gmail.com` admin key for `oci` CLI (`uvx --from oci-cli oci ...`); `saltoro` has only `coursewagon-storage-svc`.

## Last Verified State

- **Backend (`saltoro`):** `coursewagon-backend` running image `sha256:5c85ff66ffa1346f4f317a15a0991fa139278f72c836868a3cbe6998cee30c99` (`5b0a481`), `Up (healthy)`, `ENVIRONMENT=production`, `http://127.0.0.1:8000/health` and `https://coursewagonapi.gradientgeeks.com/health` return `200 OK` (`{"status":"healthy","version":"1.0.3"}`).
- **Tests:** 48 Python unit tests (`tests/test_diagram_helper.py`, `tests/test_generation_lock.py`, `tests/test_ssrf_guard.py`, `tests/test_origin_validation.py`, `tests/test_cache_sharding.py`, `tests/test_background_images.py`, `tests/test_llm_provider.py`, `tests/test_oauth_routes.py`) passed using `.venv/bin/python -m unittest` (with third-party deps stubbed where `.venv` is minimal). Angular `npm run build` passed.

## Known Non-Blocking Gaps / Next Follow-Ups

1. **Migration runner dialect:** `app.py` startup logs a non-fatal `Migration runner failed` SQL syntax error because `migrations/runner.py` uses Azure T-SQL (`IF OBJECT_ID(...) ... IDENTITY(1,1)`). SQLAlchemy `Base.metadata.create_all` already creates/verifies tables on TiDB; `migrations/runner.py` should be updated for MySQL/TiDB if schema migrations are needed later.
2. **Optional env vars on `saltoro`:** `ENCRYPTION_KEY`/`ENCRYPTION_SALT` (only needed if users save BYOK Gemini keys while `LLM_PROVIDER=gemini`) and `RESEND_API_KEY`/`MAIL_*` (email sending) are not set in `/opt/coursewagon/.env`.
3. **Rate limiter storage:** `slowapi` uses in-memory storage (resets on container restart).
4. **Audio mode:** `create_course_from_audio` still uses `GeminiLiveHelper` (not wired to `agy`); inform users or implement an audio transcription provider if re-enabling audio mode.
5. **`agy-runner` OS isolation:** Runs under `ubuntu` on `saser` (same user as `OpenWA`); moving it to a dedicated unprivileged OS user would isolate it further.
