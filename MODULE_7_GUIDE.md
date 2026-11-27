# StockSense — Module 7: Production Engineering

This is an incremental patch for the accepted Module 6 project, based on the uploaded source and the preceding stabilization/Module 6 patches. It adds authentication, owner-scoped APIs, administrator-managed accounts, durable background demand forecasting, Redis caching and defensive API error handling. It is a secure local-development baseline, not a production security certification.

## 1. Back up before upgrading

Stop FastAPI, the frontend and any existing worker with Ctrl+C. Keep PostgreSQL running. From the **existing project root**:

```powershell
docker compose up -d db
docker compose exec -T db pg_dump -U stocksense -d stocksense -Fc -f /tmp/stocksense-pre-module7.dump
docker compose exec -T db pg_restore -l /tmp/stocksense-pre-module7.dump
docker cp stocksense-db:/tmp/stocksense-pre-module7.dump .\stocksense-pre-module7.dump
```

Check each command succeeds and the local backup is nonempty. Preserve your current source, `backend/.env` and raw upload storage in a private backup too. Do not run `docker compose down -v`. The migration preserves historical sales and inventory but deliberately changes dataset ownership and hash uniqueness; automatic downgrade is blocked because it could expose or conflict with newly created private datasets. Restore the pre-upgrade database/source backup if rollback is necessary.

## 2. Apply the patch and install dependencies

Extract the ZIP into the existing project root, merging source files. It contains no `.env`, virtual environment, `node_modules`, raw uploads, or database volume.

```powershell
docker compose up -d db redis
docker compose ps
docker compose exec redis redis-cli ping
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Redis listens on Windows `127.0.0.1:6380` (container port 6379); PostgreSQL stays on `127.0.0.1:5433`. Redis is disposable cache storage, not the source of truth. If Redis is unavailable, forecasting still works with database/model computation. Do not expose either service publicly.

Open your existing `backend/.env` and retain its current database URL and settings. Generate a **unique random** JWT secret locally:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Add/update these lines, replacing the placeholder with that generated value, without duplicating keys:

```dotenv
JWT_SECRET=PASTE_YOUR_GENERATED_VALUE_HERE
JWT_TTL_MINUTES=480
REDIS_URL=redis://127.0.0.1:6380/0
FORECAST_CACHE_TTL_SECONDS=3600
FORECAST_JOB_LIMIT=8
FORECAST_MODEL_JOBS=2
```

Never share the secret or your `.env` file. Keep your existing PostgreSQL credentials and port. The application fails closed if a signing secret of at least 32 bytes is not configured. The example placeholder is not a real secret; do not use it.

## 3. Migrate and create an account

From `backend`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.manage create-admin admin
.\.venv\Scripts\python.exe -m app.manage claim-legacy admin --confirm
.\.venv\Scripts\python.exe -m pytest -q
```

Expected revision: `0003_platform_security (head)`. Choose your own password (12–128 characters); the CLI prompts twice without including the password in the command line. You can choose a different username, but use the same name in the claim command. The claim command assigns **all unowned legacy datasets** to that administrator. Run it before signing in and uploading any files; it should only be used when the legacy data belongs to that account. Legacy datasets remain intact but invisible until claimed. Do not repeat `create-admin` for an existing user; use `python -m app.manage reset-password admin` to reset a password locally and revoke earlier sessions. New member accounts can be created from Settings by an administrator. Admins do not bypass dataset ownership.

Expected test count: 56. Existing module tests use a dependency-injected test principal; the new security tests exercise actual login, signed JWT validation, account boundaries and revocation.

## 4. Run the application (four terminals)

**Database/cache** (project root):

```powershell
docker compose up -d db redis
```

**API** (`backend`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
```

**Worker** (`backend`, separate terminal):

```powershell
.\.venv\Scripts\python.exe -m app.worker
```

**Frontend** (`frontend`):

```powershell
npm run build
npm run dev
```

Open `http://localhost:5173`, sign in, and verify that your existing datasets appear. The browser keeps the bearer token in memory only; a full page reload requires sign-in again. Logout revokes the server-side session when the server is reachable, and always clears local credentials. Readiness at `http://127.0.0.1:8000/api/v1/health/ready` checks the database, new schema and signing-secret configuration, not worker availability or optional Redis health.

## 5. How the platform works

- Passwords are stored as Argon2id hashes. Login validates credentials and signs a short-lived HS256 JWT with issuer, audience, expiry, user ID and session ID. The server verifies the token and database session on every protected request. Log out deletes the session. The local reset-password command revokes all sessions for that user.
- There is no public registration. Administrator accounts can create members. Every dataset read/write endpoint verifies owner access, including analytics, inventory policies/movements, marketing, forecasts and insights. Other accounts receive 404 for inaccessible dataset IDs. Duplicate CSV detection is unique per `(owner_id, content_sha256)`, not global.
- The Demand forecasting UI submits a job and polls its status. A separate worker claims the next job using PostgreSQL `FOR UPDATE SKIP LOCKED`, records a lease, trains the existing Random Forest or uses its cached result, and persists the outcome in PostgreSQL. Duplicate active jobs are reused and each user can queue at most eight active jobs by default. Abandoned leases can be reclaimed after 15 minutes, up to three attempts; completed/failed jobs are cleaned after 24 hours by the running worker. Changing the UI filters stops polling, not the submitted job. Polling stops after three minutes; Refresh reuses an active matching job or submits a new one.
- Redis stores validated forecast results for an hour by default; keys include owner, dataset ID, file hash, product, horizon, cache schema version and sklearn version. Sales imports are immutable, and inventory changes do not alter historical-demand forecasts. Deleted datasets cannot be queried; their old cache entries expire naturally. Business insights remain synchronous and are not cached, because their inventory inputs are mutable. The legacy synchronous forecast endpoint is retained for compatibility and uses the same cache. Redis failures degrade to computation rather than breaking forecasting.
- The API logs request ID, method, route template, status and duration. Internal database errors return 503; unexpected errors return a sanitized 500; validation errors omit submitted input. `--no-access-log` disables Uvicorn's raw URL access logs. Authentication responses and analytical API responses use `Cache-Control: no-store`.

## 6. Endpoint reference

| Method | Endpoint | Access |
| --- | --- | --- |
| POST | `/api/v1/auth/login` | Public, rate-limited |
| GET | `/api/v1/auth/me` | Authenticated |
| POST | `/api/v1/auth/logout` | Authenticated |
| POST | `/api/v1/auth/users` | Administrator |
| POST | `/api/v1/datasets/{id}/forecast/jobs` | Dataset owner |
| GET | `/api/v1/datasets/{id}/forecast/jobs/{job_id}` | Dataset/job owner |
| GET | `/api/v1/datasets/{id}/forecast` | Dataset owner, cached synchronous compatibility |
| GET | `/api/v1/health/live`, `/api/v1/health/ready` | Public |

Swagger: `http://127.0.0.1:8000/docs`. Call login, copy its access token into the Authorize dialog (Bearer scheme) to test protected routes. Do not share the token.

## 7. Local acceptance

1. Confirm PostgreSQL and Redis are healthy; Redis ping returns PONG. Confirm migration head and readiness.
2. Verify 56 tests, frontend build, login and legacy data. Verify incorrect credentials fail. Check all six existing modules under the admin account.
3. Use Settings to create a member, sign out, and sign in as the member. The workspace should be empty. Upload the same demo CSV independently; verify the admin's data is unaffected. Check an admin-owned dataset ID via Swagger with the member token: expected 404. Member cannot create accounts (403).
4. As an owner, select the 90-day business insights sample and a forecast-eligible product (e.g., Webcam). Submit a 7-day forecast. Expect queued/running/completed (fast jobs may skip a visible intermediate state), and chart results. Repeat it and check `docker compose exec redis redis-cli DBSIZE` (should be nonzero after a successful cache write). Switch horizons and ensure results change correctly. If the worker is stopped, submissions remain queued and can resume after it restarts.
5. Test logout and old-token rejection using Swagger. Check that failed validation does not expose credentials. Verify inventory edits and insights still work.
6. Test optional Redis degradation: stop only Redis, run a forecast with a different horizon, and verify it completes via the worker. Restart Redis afterward. No database reset is needed.

## 8. Verification scope and production limitations

- 56 backend tests passed with SQLite test databases and foreign keys enabled. Real signed JWTs, API isolation, role checks, session revocation, upload deduplication, background job claim/lease/retry, real ML, fake-Redis cache hit and outage fallback, and dataset deletion cascade were exercised. PostgreSQL-specific SQL for the migration was generated successfully; live migration/row-lock concurrency, actual Redis and Windows browser testing are still local acceptance steps.
- Python compilation and full TypeScript type checking passed. Vite production bundling in the Linux test environment was blocked by the Windows-only native Rolldown dependencies in the uploaded archive. Run `npm run build` locally.
- One worker is the recommended local configuration. Leases recover crashed jobs, but no heartbeat, hard model execution timeout, job cancellation, distributed rate limiting, or global queue limit has been added. The in-process login throttle is only a baseline; configure trusted proxy/edge rate limits before public deployment. The synchronous compatibility endpoint and insights can still consume API resources. No load testing has been done.
- The browser session is memory-only, without refresh tokens, MFA or self-service password changes. Local account reset is available. Public deployment requires HTTPS, secure secret injection, production credentials, restricted network access, monitoring, backups, retention policies and hardened infrastructure. Redis is not authenticated in this local loopback-only Compose configuration. These are part of Module 8/deployment hardening.
