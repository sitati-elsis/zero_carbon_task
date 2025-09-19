# Energy Usage ETL + API + Web

A small, containerized system that ingests energy‑usage CSVs, aggregates **daily** and **weekly** usage & cost per venue, serves it via a **FastAPI** REST API with mocked roles, and displays it in a minimal **web UI**. A nightly ETL job (cron @ 01:00) keeps data fresh.

---

## Architecture

```
CSV (data/input.csv)
        |
        v
[ ETL container ] --creates/updates-->  Postgres
        ^                                    |
        | (admin upload via API)             v
[ Web UI ]  <------- REST JSON ---------  [ FastAPI ]
  (mock login)                              /usage/*, /admin/upload_csv
```

- **ETL** loads raw CSV, writes daily & weekly aggregates to Postgres, and (optionally) stores raw rows.
- **FastAPI** exposes JSON endpoints for aggregated usage. Manager can upload a CSV to refresh data.
- **Web UI** is a tiny static app that calls the API and shows aggregates (daily/weekly toggle).

---

## Prerequisite
* docker
  - This is the software platform that runs and manages containers.
  - Download and install [instructions can be found here](https://docs.docker.com/engine/install/).

* docker-compose
  - This is a tool that runs on docker.
  - It is used for defining and running a multi-container Docker application.
  - Download and install [instructions can be found here](https://docs.docker.com/compose/install/)

---

## Quick start

1. Clone the repo:

   ```bash
   git clone git@github.com:sitati-elsis/zero_carbon_task.git
   cd zero_carbon_task/
   ```

2. Put your CSV at **`data/input.csv`** (see [Data & CSV format](#data--csv-format)).

3. Boot everything:

   ```bash
   docker compose up -d --build
   ```

4. Open:
   - API docs (Swagger): **http://localhost:8000/docs**
   - Web UI: **http://localhost:5173**

5. Tear down (containers + volumes):

   ```bash
   docker compose down -v
   ```

---

## Services & ports

| Service      | Container     | Port (host→container) | Purpose                                  |
|--------------|---------------|------------------------|------------------------------------------|
| Postgres     | `r3-postgres` | 5432 → 5432           | Database                                 |
| API          | `r3-api`      | 8000 → 8000           | FastAPI (Swagger at `/docs`)             |
| Web          | `r3-web`      | 5173 → 5173           | Static web server                        |
| ETL (once)   | `r3-etl-once` | n/a                   | Runs at compose up to load/aggregate     |
| ETL (cron)   | `r3-etl-cron` | n/a                   | Nightly @ 01:00 (container-local time)   |

> The ETL containers do not expose ports; they run jobs and exit (or run cron in foreground).

---


## Environment variables

You can set these via your shell or a `.env` file in project root (Compose will read it).

- **DATABASE_URL** (optional at compose level; default is baked into compose):

  ```
  postgresql+psycopg://postgres:postgres@postgres:5432/energy_db
  ```

- **WEB PORT** (optional; defaults to 5173):

  ```
  PORT=5173
  ```

---

## Data & CSV format

The ETL expects the following columns (header **case-sensitive**):

| Column          | Type         | Notes                          |
|-----------------|--------------|--------------------------------|
| `venue_id`      | string       | e.g., `Venue_A`, `Venue_B`     |
| `datetime`      | ISO datetime | e.g., `2024-01-01T03:00:00`    |
| `kWh`           | number       | usage                          |
| `cost/kWh (£)`  | number       | unit cost                      |

Derived by ETL:
- `row_cost = kWh * cost/kWh (£)`

Aggregations written:
- **Daily**: `energy_agg_daily(venue_id, usage_date, total_kwh, total_cost)`
- **Weekly**: `energy_agg_weekly(venue_id, week_start, week_end, total_kwh, total_cost)`
  - Weeks start **Monday**, end **Sunday**.

---

## API

### Mocked authorization

Send a header `X-Mock-User` with one of:

- `A` → can see only `Venue_A`
- `B` → can see only `Venue_B`
- `Manager` → can see both venues **and** can upload CSVs

### Endpoints

- `GET /healthz` → `{"status":"ok","service":"Round 3 API"}`
- `GET /whoami` → shows the mock principal and allowed venues
- `GET /usage/{venue_id}`<br/>
  Query params:
  - `granularity`: `daily` (default) or `weekly`
  - `start`, `end`: inclusive dates `YYYY-MM-DD` (optional)
  - `limit` (default 500), `offset` (default 0)
  - `venue_id` can be a specific venue (e.g., `Venue_A`) **or** the literal `all` to fetch across all venues you’re allowed to see.
- `POST /admin/upload_csv`<br/>
  Multipart form field `file` with a CSV; **Manager only**. Re-runs ETL in-process and upserts aggregates.

### Postman / curl examples

- Daily, user A:

  ```bash
  curl -s 'http://localhost:8000/usage/Venue_A?granularity=daily&start=2024-01-01&end=2024-01-31' \
    -H 'X-Mock-User: A' | jq .
  ```

- Weekly, manager across all venues:

  ```bash
  curl -s 'http://localhost:8000/usage/all?granularity=weekly&start=2024-01-01&end=2024-02-01' \
    -H 'X-Mock-User: Manager' | jq .
  ```

- Upload CSV (manager):

  ```bash
  curl -s -X POST 'http://localhost:8000/admin/upload_csv' \
    -H 'X-Mock-User: Manager' \
    -F 'file=@data/input.csv' | jq .
  ```

Swagger UI is available at: **http://localhost:8000/docs**

---

## Web UI

- Runs at **http://localhost:5173**.
- Simple “log in” selector (A, B, Manager) sets the `X-Mock-User` header in requests.
- Venue selector (`Venue_A`, `Venue_B`, or `All` for Manager).
- **Granularity toggle: Daily / Weekly.**
- Date range pickers (optional).
- CSV upload (visible for Manager): posts to `/admin/upload_csv`.

> The UI points to the API at `http://localhost:8000` (same Docker network). When accessing from your browser, it uses the host port mapping.

---

## ETL

### Nightly schedule

The `etl-cron` service runs `cron` in the foreground and executes:

```
0 1 * * * python -m energy_cost_aggregations.main /data/input.csv >> /var/log/cron.log 2>&1
```

—that is, nightly at **01:00** container-local time.

### Run ETL once on demand

These are handy during development:

- Re-run the “once” job with a custom CSV path:

  ```bash
  docker compose run --rm \
    -e DATABASE_URL=postgresql+psycopg://postgres:postgres@postgres:5432/energy_db \
    -v $(pwd)/data/input.csv:/data/input.csv:ro \
    etl-once python -m energy_cost_aggregations.main /data/input.csv
  ```

- Skip raw row inserts (keep DB smaller):

  ```bash
  docker compose run --rm etl-once \
    python -m energy_cost_aggregations.main /data/input.csv --no-raw
  ```

---

## Testing

### ETL unit tests

```bash
# Build ETL image and run tests inside it
docker compose build etl-once
docker compose run --rm \
  -e PYTHONPATH=/app \
  -v $(pwd)/etl_services/energy_cost_aggregations:/app/energy_cost_aggregations:ro \
  -v $(pwd)/etl_services/tests:/app/tests:ro \
  etl-once bash -lc "pytest -q /app/tests"
```

### API tests (SQLite, no DB container needed)

```bash
docker compose build api
docker compose run --rm \
  api bash -lc "pytest -q /app/api/tests"
```

---


## Assumptions

- Only two venues are present in the sample data: `Venue_A`, `Venue_B`. The system supports more; extend the mock role map as needed.
- Weekly aggregation is **Monday–Sunday**.
- CSV datetimes are timezone‑naive and treated as local date for grouping.
- `cost/kWh (£)` and `kWh` are numeric and non‑negative in valid data.

---

## Mapping to Microsoft Entra ID (production)

Replace the `X-Mock-User` header with **JWT validation**:

1. **Register the API** in Entra ID (App Registration).
2. **Expose an API** → define **App Roles**:
   - `Manager`
   - `Venue_A_Reader`
   - `Venue_B_Reader`
   - (Add one role per venue or switch to a claims‑based data filter stored in DB)
3. **Assign roles** to users / groups.
4. **Validate tokens** in FastAPI:
   - Expect `Authorization: Bearer <token>`.
   - Verify **issuer**: `https://login.microsoftonline.com/{tenant}/v2.0`.
   - Verify **audience**: your Application ID URI / client ID.
   - Read **`roles`** claim → derive `allowed_venues` (map `*_Reader` roles).
   - Libraries: `python-jose` or `authlib`. Cache **JWKS**; enforce `exp`/`nbf`.
5. **CORS**: restrict to your front‑end origin(s) and HTTPS in prod.

> Alternative: use groups or custom claims → dynamic venue lists fetched from your DB.

---


## Productionization on Azure

This repo is intentionally simple for a take‑home. Below is a pragmatic path to production on **Azure** that preserves the core model (CSV → aggregates → API → UI) while hardening security, reliability, and operations.

### High‑level target architecture

```
Browser (MSAL.js) ──► Web App (Static Web Apps / Frontend)
      │                      │
      │  Bearer token        ▼
      └──────────────► API (Container Apps / AKS, FastAPI)
                             │
     Signed SAS URL (GET)    │  App Insights + Logging
              ▲              │
              │              ▼
        Blob Storage  ◄── ADF trigger (on new blob or 01:00)
              │                     │
              │           (Custom Activity / Data Flow / Databricks)
              ▼                     ▼
          Landing / Raw  ─────►  Aggregates in Azure SQL DB
                                (daily/weekly)
```

### Storage (Azure Blob)
- Create a **Storage Account** with containers:
  - `landing/` – user uploads go here (SAS upload, immutable).
  - `raw/` – archived copies (lifecycle policy to cool/archive tiers).
  - `processed/` – optional, e.g., Parquet/Delta for data science.
- **Upload flow**: the API issues **time‑limited SAS** (or user delegation SAS) for `PUT` to `landing/filename.csv`. The browser uploads **directly to Blob** (no API data path), then calls `/admin/notify_upload` **or** relies on Blob event → ADF trigger.
- **Security**: use **private endpoints** + VNet integration for API/ADF; disable public Blob if feasible. Store secrets in **Key Vault**.

### Orchestration (Azure Data Factory)
Two solid patterns—pick one:

1) **Custom Activity (containerized Python)**  
   - Push the existing ETL image to **Azure Container Registry (ACR)**.  
   - ADF pipeline steps:
     1. **Get Metadata** (new blob in `landing/`)
     2. **Custom Activity** → run your container with arguments `python -m energy_cost_aggregations.main <blob SAS URL> --no-raw`
        - Mount a temp volume; your code streams blob → DataFrame.
        - Pass connection via **Key Vault linked service**.
     3. **Copy/Archive** blob from `landing/` → `raw/yyy/mm/dd/file.csv`
   - Schedule: **01:00** (UTC) via ADF trigger; also **Event trigger** on new blob.

2) **Mapping Data Flow** (low‑code)  
   - Copy `landing/*.csv` → **staging table** (`raw_energy_usage`).
   - Use a **Data Flow** to compute **daily/weekly** aggregates and **upsert** into target tables (`energy_agg_daily`, `energy_agg_weekly`).
   - Add a **Delete**/**Move** step to archive file.

> For more advanced pipelines, consider **Synapse Pipelines** or **Databricks** (if volume grows / need Spark).

### Database (Azure SQL Database)
- Use a single **Azure SQL DB** (General Purpose / Serverless).  
- Translate the existing Postgres schema to SQL Server (types: `DATE` → `date`, `REAL` → `float`/`decimal(18,4)`). Primary keys stay the same.
- Example **SQLAlchemy** connection string (managed identity):
  ```python
  # mssql + ODBC Driver 18 + Entra ID (workload identity / managed identity)
  DATABASE_URL = (
      "mssql+pyodbc://@your-sql-server.database.windows.net/energy_db"
      "?driver=ODBC+Driver+18+for+SQL+Server"
      "&authentication=ActiveDirectoryMsi"
  )
  ```
- For local dev, use **username/password** or **Azure AD interactive** authentication.
- Manage schema changes with **Alembic** migrations (generate, review, apply in CI/CD).

> If you prefer to stay on Postgres, use **Azure Database for PostgreSQL Flexible Server**; the current schema & code work as‑is with the `postgresql+psycopg` driver.

### Authentication & Authorization (Entra ID)
- **Front‑end** uses **MSAL.js** to sign in and acquire an **access token** for your API (audience = your App Registration).  
- **API** validates JWTs:
  - Verify **issuer** (`login.microsoftonline.com/{tenant}/v2.0`), **audience**, and **exp/nbf**.
  - Read `roles` claim (App Roles): `Manager`, `Venue_A_Reader`, `Venue_B_Reader` (or a dynamic mapping from DB/groups).
  - Cache JWKS and enforce token clock‑skew.
- **RBAC mapping**:
  - `Manager` → all venues + upload permission.
  - `*_Reader` → specific venue(s) only.
- Lock **CORS** to your production origin(s) and require **HTTPS** end‑to‑end.

### Deployments (Container Apps or AKS)
- **Azure Container Apps (ACA)** is a great fit for API & Web:
  - Simple revisions, HTTPS, autoscaling (KEDA), Dapr support.
  - Connect to ACR, enable **managed identity** for Key Vault and SQL DB.
- Alternatively, **AKS** for full Kubernetes control; add Ingress + cert‑manager + HPA.

### CI/CD (GitHub Actions)
- **Build & test** on every PR:
  - Run **unit tests** (ETL + API), including SQLite‑backed API tests.
  - Run linters/formatters (see *Quality* below).
- **Build & push** multi‑arch images to **ACR**:
- Use a separate workflow to **publish ADF** (ARM/Bicep) and run **Alembic** migrations before updating app images.

### Quality (linting, typing, formatting)
- Add to `requirements-dev.txt`:
  - **ruff** (lint), **black** (format), **mypy** (typing), **pytest** (tests).
- Configure **pre‑commit**:
  ```yaml
  # .pre-commit-config.yaml
  repos:
    - repo: https://github.com/astral-sh/ruff-pre-commit
      rev: v0.6.4
      hooks: [ {id: ruff} ]
    - repo: https://github.com/psf/black
      rev: 24.8.0
      hooks: [ {id: black} ]
    - repo: https://github.com/pre-commit/mirrors-mypy
      rev: v1.11.2
      hooks: [ {id: mypy, additional_dependencies: ["sqlalchemy-stubs"] } ]
  ```
- Enforce in CI (see workflow above).

### Observability & operations
- **Application Insights** for API & web (OpenTelemetry exporter or `opencensus-ext-azure`).  
- **Structured logging** (JSON) + log correlation (traceparent headers).
- **Azure Monitor** for ADF pipeline runs, alerts on failures/latency.
- **Dashboards**: ingestion lag, API P95 latency, DB DTU %, error rates.

### Security
- All secrets in **Key Vault** (API → Key Vault via managed identity).
- **Private endpoints** for SQL/Storage; restrict egress.  
- **Dependabot** for Python/NPM updates. SBOM (e.g., `syft`) and image scanning.
- Set strict **CORS** and **CSP** for the web app; HTTPS only.

### Scalability & resilience
- Container Apps autoscaling (KEDA) on CPU/RPS/queue length.
- ADF pipeline retries with exponential backoff; dead‑letter failed blobs to `errors/`.
- Database: **serverless** with auto‑pause or scale to Business Critical if needed.
- Idempotent upserts (already implemented); safe to re‑run ETL.

### Data governance
- Keep raw files in **`raw/`** with lifecycle/retention policies.
- Track **data provenance** (blob path, checksum, load timestamp) in audit tables.
- Use **Alembic** migrations for schema evolution; backfill pipelines for historical data.

---
