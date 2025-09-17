-- Raw/staging table to keep the original ingested rows  (handy for audits)
CREATE TABLE IF NOT EXISTS raw_energy_usage (
    id BIGSERIAL PRIMARY KEY,
    venue_id TEXT NOT NULL,
    usage_date DATE NOT NULL,
    kwh NUMERIC(18,6) NOT NULL,
    cost_per_kwh NUMERIC(18,6) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Daily aggregates
CREATE TABLE IF NOT EXISTS energy_agg_daily (
    venue_id TEXT NOT NULL,
    usage_date DATE NOT NULL,
    total_kwh NUMERIC(18,6) NOT NULL,
    total_cost NUMERIC(18,6) NOT NULL,
    PRIMARY KEY (venue_id, usage_date)
);

-- Weekly aggregates (week starts on Monday by ISO standard)
CREATE TABLE IF NOT EXISTS energy_agg_weekly (
    venue_id TEXT NOT NULL,
    week_start DATE NOT NULL,
    week_end DATE NOT NULL,
    total_kwh NUMERIC(18,6) NOT NULL,
    total_cost NUMERIC(18,6) NOT NULL,
    PRIMARY KEY (venue_id, week_start)
);
