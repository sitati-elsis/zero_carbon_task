# ETL container with cron capability
FROM python:3.12
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# System deps (cron for nightly runs)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    cron \
 && rm -rf /var/lib/apt/lists/*

# Install shared Python deps from the REPO ROOT
# (compose build context is the repo root)
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy ETL package (as shown in your screenshot)
# If your package name changes, adjust this path.
COPY etl_services/energy_cost_aggregations /app/energy_cost_aggregations

# Default command (compose overrides for one-off and cron)
CMD ["python", "-m", "energy_cost_aggregations.main", "/data/input.csv"]
