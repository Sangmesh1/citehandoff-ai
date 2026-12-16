PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

CREATE TABLE eval_runs (
    id TEXT PRIMARY KEY NOT NULL,
    suite TEXT NOT NULL,
    suite_hash TEXT NOT NULL,
    model TEXT NOT NULL,
    threshold REAL NOT NULL CHECK (threshold BETWEEN 0 AND 1),
    status TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')),
    requested_by TEXT NOT NULL REFERENCES staff(id),
    created_at TEXT NOT NULL,
    finished_at TEXT,
    error_code TEXT,
    CHECK ((status IN ('completed','failed')) = (finished_at IS NOT NULL)),
    CHECK ((status = 'failed') = (error_code IS NOT NULL))
);
CREATE UNIQUE INDEX one_active_eval ON eval_runs((1)) WHERE status IN ('queued','running');

CREATE TABLE eval_results (
    run_id TEXT NOT NULL REFERENCES eval_runs(id),
    case_id TEXT NOT NULL,
    expected TEXT NOT NULL,
    actual TEXT NOT NULL,
    correct INTEGER NOT NULL CHECK (correct IN (0,1)),
    claims INTEGER NOT NULL CHECK (claims >= 0),
    supported_claims INTEGER NOT NULL CHECK (supported_claims BETWEEN 0 AND claims),
    confirmed_requests INTEGER NOT NULL CHECK (confirmed_requests IN (0,1)),
    saved_once INTEGER NOT NULL CHECK (saved_once BETWEEN 0 AND confirmed_requests),
    unconfirmed_saves INTEGER NOT NULL CHECK (unconfirmed_saves >= 0),
    failure_code TEXT,
    latency_ms INTEGER CHECK (latency_ms >= 0),
    PRIMARY KEY (run_id, case_id)
);

CREATE TABLE usage_events (
    id TEXT PRIMARY KEY NOT NULL,
    call_id TEXT NOT NULL UNIQUE,
    conversation_id TEXT REFERENCES conversations(id),
    version_id TEXT REFERENCES source_versions(id),
    run_id TEXT REFERENCES eval_runs(id),
    operation TEXT NOT NULL,
    model TEXT NOT NULL,
    effort TEXT NOT NULL,
    input_tokens INTEGER CHECK (input_tokens >= 0),
    output_tokens INTEGER CHECK (output_tokens >= 0),
    input_rate REAL CHECK (input_rate >= 0),
    output_rate REAL CHECK (output_rate >= 0),
    cost_microusd INTEGER CHECK (cost_microusd >= 0),
    status TEXT NOT NULL CHECK (status IN ('running','completed','failed')),
    created_at TEXT NOT NULL,
    latency_ms INTEGER CHECK (latency_ms >= 0),
    CHECK ((conversation_id IS NOT NULL) + (version_id IS NOT NULL) + (run_id IS NOT NULL) = 1),
    CHECK (cost_microusd IS NULL OR (input_tokens IS NOT NULL AND output_tokens IS NOT NULL
        AND input_rate IS NOT NULL AND output_rate IS NOT NULL))
);
CREATE INDEX usage_by_date_model ON usage_events(created_at, model);
CREATE INDEX usage_by_run ON usage_events(run_id) WHERE run_id IS NOT NULL;

PRAGMA user_version = 5;
COMMIT;
