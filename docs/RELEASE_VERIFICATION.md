# Release preparation verification

| Check | Observed result |
|---|---|
| Module 1–7 regression suite plus four new tests | 60 passed in 9.32 s (isolated SQLite) |
| TypeScript build-mode compiler | Exit 0 |
| Nginx config | Syntax check successful (local upstream substituted for Docker DNS) |
| Live local proxy/API/worker smoke | Passed with real HTTP and Random Forest; SQLite, Redis disabled, static fixture rather than built SPA |
| Production API documentation routes | Direct API `/docs`, `/redoc`, `/openapi.json` returned 404 |
| HTTP latency sample | 20 sequential overview requests; p50 5.5 ms, p95 9.1 ms, max 26.0 ms in the temporary local test environment |
| Larger synthetic input | 16,730 accepted, 0 rejected; 8,702 baskets, 12 SKUs, 180 dates |
| Compose and GitHub Actions definitions | YAML parsed; service/network/volume and dependency invariants inspected |
| Final Docker image builds and Compose startup | Pending target/CI; Docker daemon not available during preparation |
| Live PostgreSQL, Redis and Chromium | Pending target/CI; no claim of full release acceptance |

The latency sample is not a capacity test, real retail benchmark, or an SLA. The browser test and CI workflow were authored but were not run on a GitHub runner. User-reported Module 7 acceptance was used as the baseline. No public hosting account or domain was configured.

## Final local Docker verification (after both hotfixes)

| Check | Observed result |
|---|---|
| Final isolated backend regression suite | 65 passed in 15.63 s (Linux; prior run) |
| Windows pytest before storage fix | 64 passed, 1 failed (legacy POSIX path handling) |
| Windows pytest after storage fix | Final result not supplied |
| Windows Docker build and startup | Both images built; database and API healthy; migration completed; worker started |
| PostgreSQL authentication and readiness | SELECT 1 successful; API readiness reported connected |
| Redis service | Started; previous status healthy |
| Final deployed HTTP smoke test | All reported checks passed, including actual background forecast and logout revocation |
| Local deployed latency (20 sequential requests) | p50 38.3 ms; p95 50.7 ms; max 54.5 ms |
| GitHub CI, Chromium, concurrent load and backup restore | Not independently verified |

The final Docker and smoke results are based on the operator-provided terminal output. No private logs or credentials are included in the repository. The earlier SQLite benchmark above is historical and should not be compared as a speedup.
