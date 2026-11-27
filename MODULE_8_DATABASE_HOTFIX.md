# Module 8 database credential hotfix

Extract into the existing StockSense project root. Keep `.env.release`, database volume, backups and existing accounts unchanged. The raw database password must match the existing database credential. Do not URL-encode it. If it contains dotenv syntax such as `$` or `#`, use single quotes around the value in `.env.release` (escape embedded single quotes using `\'` according to Compose dotenv rules). The same raw value is supplied to PostgreSQL and SQLAlchemy; SQLAlchemy constructs an encoded URL.

From PowerShell at project root:

```powershell
docker compose --env-file .env.release -f compose.release.yml config --quiet
docker compose --env-file .env.release -f compose.release.yml up --build -d
docker compose --env-file .env.release -f compose.release.yml ps -a
docker compose --env-file .env.release -f compose.release.yml logs --no-color migrate
```

Expected: migrate Exited (0), API and web healthy, worker running. Check `Invoke-RestMethod http://127.0.0.1:8080/api/v1/health/ready`. No schema change. Never use `down -v`. If authentication fails, check the raw password against the existing database credentials privately.

Regression tests: from backend, run `.\.venv\Scripts\python.exe -m pytest -q`. Five new tests cover special-character password round trips and development URL preservation.
