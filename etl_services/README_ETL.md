# ETL (Energy Usage) — Starter

This ETL ingests venue monthly CSVs, computes **daily** and **weekly** aggregates, and stores them in PostgreSQL.

## Quick start

1. Create a Postgres database (e.g., Docker):

   ```bash
   docker run --name energy-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_USER=postgres -e POSTGRES_DB=energy_db -p 5432:5432 -d postgres:16
   ```

2. Copy `.env.example` to `.env` and set `DATABASE_URL` if needed.

3. Install dependencies and run the ETL:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt

   # Run the ETL on a CSV file
   python -m etl.main /path/to/Example_Data.csv
   ```

This will create tables `raw_energy_usage`, `energy_agg_daily`, and `energy_agg_weekly`, insert raw data (optional) and upsert aggregates.

## Design notes

- **Cost aggregation**: We compute `row_cost = kWh * cost/kWh(£)` at the row level and then **sum** for daily/weekly totals. This handles variable tariffs.
- **Weeks**: ISO weeks with **Monday as week_start** and week_end = week_start + 6 days.
- **Idempotency**: We use `ON CONFLICT` upserts keyed by `(venue_id, usage_date)` and `(venue_id, week_start)`.
- **Staging**: The `raw_energy_usage` table is optional for audits and replay.

## Running the associated services 

```bash
docker compose up -d --build
```

## Testing the ETL Process worked

```bash
docker logs r3-etl-once --tail=200

docker exec -it r3-postgres psql -U postgres -d energy_db -c "\d energy_agg_daily"
docker exec -it r3-postgres psql -U postgres -d energy_db -c "SELECT COUNT(*) FROM energy_agg_daily;"
docker exec -it r3-postgres psql -U postgres -d energy_db -c "SELECT venue_id, MIN(usage_date), MAX(usage_date), SUM(total_kwh) FROM energy_agg_daily GROUP BY venue_id;"
docker exec -it r3-postgres psql -U postgres -d energy_db -c "SELECT COUNT(*) FROM energy_agg_weekly;"
```


## Running tests

# Option A — Run tests locally (venv)

```bash
cd round_3_task
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt pytest

# Make the package importable by adding etl_services to PYTHONPATH
PYTHONPATH=./etl_services pytest -q etl_services/tests
```

# Option B - Run tests using your Docker image

```bash
cd round_3_task
# Build the ETL image (if not already built)
docker compose build etl-once

# Run pytest inside that image, mounting your code & tests read-only
docker compose run --rm \
  -e PYTHONPATH=/app \
  -v $(pwd)/etl_services/energy_cost_aggregations:/app/energy_cost_aggregations:ro \
  -v $(pwd)/etl_services/tests:/app/tests:ro \
  etl-once bash -lc "pip install -q pytest && pytest -q /app/tests"
```
