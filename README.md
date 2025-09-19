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

