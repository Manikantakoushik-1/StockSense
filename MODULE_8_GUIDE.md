# StockSense 1.0 — Module 8: Deployment and release verification

This release is based on the uploaded StockSense source, the stabilization patch, and the accepted Module 6 and 7 patches. It adds a separate containerized release mode. The existing development mode (`docker-compose.yml`, local Python and Vite) remains usable. No new database migration is required; the expected Alembic head remains `0003_platform_security`.

## A. Upgrade your existing Windows project (recommended)

Run every Compose command from the SAME original `StockSense_Phase1_Module1` directory and use the same Compose project name as before. Do not run this release in a new directory and expect your old database to follow it. If you used a custom `-p` or `COMPOSE_PROJECT_NAME`, supply the same name to each command. Stop the development FastAPI, worker and Vite processes first.

### 1. Back up PostgreSQL and uploaded CSVs before changing the deployment

```powershell
docker compose up -d db
$stamp = Get-Date -Format yyyyMMdd-HHmmss
New-Item -ItemType Directory -Force .\backups | Out-Null
docker compose exec -T db pg_dump -U stocksense -d stocksense -Fc -f /tmp/stocksense-pre-release.dump
docker compose exec -T db pg_restore -l /tmp/stocksense-pre-release.dump
docker cp stocksense-db:/tmp/stocksense-pre-release.dump ".\backups\stocksense-$stamp.dump"
Get-Item ".\backups\stocksense-$stamp.dump"
if (Test-Path .\backend\storage) { Copy-Item -Recurse .\backend\storage ".\backups\storage-$stamp" }
docker inspect stocksense-db --format '{{range .Mounts}}{{println .Name .Destination}}{{end}}'
```

Check that the backup is nonempty and `pg_restore -l` succeeds; the latter checks the archive catalog, not a full restore. Preserve a private copy of your existing source and `backend/.env`. Record the mounted database volume name. These backups may contain confidential data; do not upload them publicly or commit them. A recovery drill should restore the archive into a separate disposable database before any public operation.

### 2. Merge the patch, not the full archive

Extract `StockSense_Module8_Patch.zip` into the existing project root. Ensure hidden files such as `.env.release.example`, `.gitignore`, `.github/workflows/ci.yml` and `.dockerignore` are extracted. Do not overwrite the actual `backend/.env` or delete `.venv`, `node_modules`, existing `backend/storage` or the database volume.

```powershell
Copy-Item .env.release.example .env.release
New-Item -ItemType Directory -Force .\backend\storage\uploads | Out-Null
```

If `.env.release` already exists, edit it instead of overwriting it. Set `STOCKSENSE_DB_PASSWORD` to the password that the **existing** PostgreSQL database already uses. The development Compose used `stocksense_dev` unless you changed it. Changing `POSTGRES_PASSWORD` on an initialized database does not change its actual database role password. This example uses URL-safe credentials (letters, digits, underscore, hyphen); percent-encoding support for arbitrary passwords is not included in this Compose template. If you previously changed the password to a value containing URL-reserved characters, configure an appropriately encoded database URL separately before starting.

Reuse your current JWT secret privately or generate a new one locally:

```powershell
.\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste that value into `JWT_SECRET` in `.env.release`. Do not paste it into chat or commit it. Using a different JWT secret invalidates existing tokens; passwords/accounts remain unchanged. `STOCKSENSE_HTTP_PORT=8080` is the release web port. This port binds only to loopback.

### 3. Build and launch the release

Stop the development database/cache containers without deleting their volume, then start the release using the same project name:

```powershell
docker compose stop
docker compose --env-file .env.release -f compose.release.yml config --quiet
docker compose --env-file .env.release -f compose.release.yml up --build -d
docker compose --env-file .env.release -f compose.release.yml ps -a
```

The first build needs Internet access to pull base images and install locked frontend dependencies and Python packages. A clean Linux image builds the frontend with `npm ci --include=optional`; Windows `node_modules` is excluded. The Compose migration service runs `alembic upgrade head` once before the API and worker start. `migrate` showing `Exited (0)` is expected. PostgreSQL and Redis are internal only; they no longer expose 5433/6380 in release mode. API port 8000 is also internal. Do not launch the local development processes against this release stack.

Check the volume again with the same `docker inspect` command and ensure its name matches the backup step. If it does not, stop the release without `-v` and correct the project name before proceeding. An empty login screen or missing existing account may indicate a different database volume.

```powershell
docker compose --env-file .env.release -f compose.release.yml exec api python -m alembic current
docker compose --env-file .env.release -f compose.release.yml exec redis redis-cli ping
Invoke-RestMethod http://127.0.0.1:8080/api/v1/health/ready
```

Expected: `0003_platform_security (head)`, `PONG`, and JSON with `status: ready` and `database: connected`. `http://127.0.0.1:8080/healthz` checks Nginx only. Open `http://127.0.0.1:8080` and use your existing Module 7 administrator account. You should see the same datasets. Do not recreate or claim accounts if they already exist. The release disables `/docs`, `/redoc` and `/openapi.json`; these remain available in development mode.

### 4. Run the automated release smoke test

From the original project root:

```powershell
.\backend\.venv\Scripts\python.exe scripts\smoke_release.py --bench-requests 20
```

Enter your StockSense username and password in the terminal. The password is prompted without echo. The script imports a uniquely named synthetic 450-row dataset, verifies all six business modules, records a test receipt and policy update, waits for a real worker forecast, tests logout, and deletes only its disposable dataset. No existing dataset is modified. If a run is interrupted, use Data Management to delete the leftover `smoke-...` dataset yourself. The optional latency sample performs 20 sequential analytics requests; this is not a production load test. Do not report those results as a service-level guarantee.

You may check Redis after the smoke test:

```powershell
docker compose --env-file .env.release -f compose.release.yml exec redis redis-cli --scan --pattern 'stocksense:forecast:*'
```

At least one cache key should exist until TTL expiry (unless evicted). The cache is disposable, not a backup.

### 5. Browser and persistence acceptance

Log in, upload `sample_business_insights.csv` if it is not already in your account, and open Data management, Sales analytics, Demand forecasting, Inventory, Product growth and Business insights. Export a Business Insights CSV. Create a separate member account only if desired, and verify it cannot see the admin's datasets. Sign out, confirm login is required, and sign back in. Restart the stack with `docker compose --env-file .env.release -f compose.release.yml restart api worker web`, verify readiness, sign in again, and confirm existing records persist.

An automated Chromium test is provided as `scripts/browser_release.py` and configured in CI. It is intended for a disposable demo/test account and needs Playwright installed separately. For a local run, supply `STOCKSENSE_SMOKE_USERNAME` and `STOCKSENSE_SMOKE_PASSWORD` as temporary environment variables; use `python -m playwright install chromium`. Clear the variables afterward. The script uploads and deletes its own unique dataset and never intentionally deletes existing data.

## B. Fresh installation for GitHub readers

Use the full clean source archive (or your Git repository), Docker Desktop and Docker Compose v2. Do not run simultaneously with an existing installation using the same fixed `stocksense-db` container name. Copy `.env.release.example` to `.env.release` and generate unique, URL-safe credentials for `STOCKSENSE_DB_PASSWORD` and `JWT_SECRET` (for example, `python -c "import secrets; print(secrets.token_hex(32))"` twice). Create `backend/storage/uploads`. On native Linux, set `STOCKSENSE_UID` and `STOCKSENSE_GID` to the directory owner's numeric `id -u` and `id -g`; ensure it is writable by that user. Do not make data directories world-writable. Run the build/start commands above. Create the initial administrator interactively:

```powershell
docker compose --env-file .env.release -f compose.release.yml exec api python -m app.manage create-admin admin
```

Choose a unique password of at least 12 characters. Legacy assignment is only necessary for an older migrated database with unassigned rows, not a fresh database. See `MODULE_7_GUIDE.md` for the explicit claim operation.

## C. Operations and troubleshooting

| Symptom | Check |
|---|---|
| Docker daemon missing | Start Docker Desktop; verify `docker version` includes Server. |
| Build fails | Inspect first build error; check Internet and Docker disk space. Use a clean `npm ci` in the image, not Windows dependencies. |
| Migration fails | `docker compose --env-file .env.release -f compose.release.yml logs migrate db`; verify password and same volume. |
| API unhealthy | `docker compose --env-file .env.release -f compose.release.yml logs api`; readiness tests DB schema, signing secret and upload-directory writes. |
| Web not reachable | `docker compose --env-file .env.release -f compose.release.yml ps -a`; check API health and local port 8080. |
| Storage not writable | Verify the mount and permissions; on Linux align UID/GID with the actual storage owner. |
| Jobs stay queued | `docker compose --env-file .env.release -f compose.release.yml logs worker`; verify worker and DB connectivity. |
| Cache miss | `docker compose --env-file .env.release -f compose.release.yml exec redis redis-cli ping`; fallback to computation is supported. |
| Login rate limited | Wait before retrying; Nginx and the API both limit login attempts. |
| Browser after release update | Refresh and sign in; the frontend keeps credentials only in memory. |

Logs have bounded Docker rotation. FastAPI logs request IDs and durations; no separate Prometheus/Grafana stack is included. To stop the release, run `docker compose --env-file .env.release -f compose.release.yml down` **without `-v`**. To return to local development, run `docker compose up -d db redis` from the same directory, then the existing Module 7 Python/worker/Vite commands with `backend/.env`. Use the Module 8 code in development too (portable file references). No schema downgrade is needed. Do not run both configurations at once. Never run `down -v` on your working project; the CI workflow uses it solely to destroy a disposable CI volume.

## D. Deployment boundary and production hardening

This is a single-machine, production-style local release, not a publicly hosted SaaS. Only Nginx listens on loopback. HTTPS, DNS, certificate management, off-host backups and restore drills, external monitoring, resource quotas, vulnerability scanning, load/soak testing, dependency updates and infrastructure-specific network controls remain necessary before Internet exposure. Do not simply bind `0.0.0.0` or open firewall ports. If an external HTTPS proxy is introduced, explicitly configure trusted forwarding headers and rate-limit identity: the current Nginx config discards forwarded headers, and Uvicorn trusts only the private container network boundary as configured. Treat all containers on that private network as trusted; no direct API access is published. Review authentication/token expiry, Redis retention, and operational access. The Python requirements and Docker tags are bounded/minor-tagged, not digest/hash-pinned, so release builds are not perfectly reproducible. CI validates builds and integration; it does not deploy to a hosting account.

## E. Larger synthetic dataset

`sample_scale_retail.csv` contains 16,730 transaction lines, 8,702 baskets, 12 distinct products and 180 observed dates (1,413,995 bytes). All 16,730 rows passed CSV validation. It simulates weekly deliveries, changing demand weights, multi-item baskets, weekend variation and periodic discounts. It is synthetic, not an actual retail dataset. Use the 450-row business-insights file for the deterministic stockout/decline demo; the larger file is useful for inspecting behavior at a modestly larger scale. Generate a fresh deterministic copy with `python scripts/generate_demo_data.py --output generated_retail.csv`. No performance guarantee is inferred from its validation.

## F. Verification evidence

- 60/60 backend tests passed using isolated SQLite. Includes 4 new portable-storage/readiness regression tests.
- TypeScript compilation succeeded with the recovered source dependency tree.
- Compose/workflow YAML parsed and static service/dependency/network checks passed; `docker compose config` itself was not available in the build environment.
- Actual Nginx configuration syntax and local proxy/API/worker smoke passed with a temporary SQLite database, Redis disabled and a static HTML fixture instead of the compiled React bundle. Local proxy test substitutes localhost for Docker DNS. In that sample, 20 sequential analytics requests measured p50 5.5 ms, p95 9.1 ms, max 26.0 ms; these are test-environment timings, not production performance.
- The container runtime, live PostgreSQL migration, real Redis caching, full Linux Vite bundle and Chromium test have not been executed in the build environment. The included CI and local commands are the acceptance path. User-reported Module 7 acceptance is the baseline, not an independent live database audit.
