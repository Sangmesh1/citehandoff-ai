PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

-- A chat suggestion can reopen the review form on replay. It grants no consent.
ALTER TABLE turns ADD COLUMN proposed_tool TEXT
    CHECK (proposed_tool IS NULL OR (outcome = 'clarify' AND proposed_tool = 'prepare_lead'));

CREATE TABLE leads (
    id TEXT PRIMARY KEY NOT NULL,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    idempotency_key TEXT NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
    payload_hash TEXT NOT NULL CHECK (length(payload_hash) = 64),
    contact_method TEXT NOT NULL CHECK (contact_method IN ('email', 'phone')),
    contact_value TEXT NOT NULL CHECK (length(trim(contact_value)) > 0),
    request_text TEXT NOT NULL CHECK (length(trim(request_text)) BETWEEN 1 AND 2000),
    confirmed_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    off_hours INTEGER NOT NULL CHECK (off_hours IN (0, 1)),
    UNIQUE (conversation_id, idempotency_key)
);
CREATE INDEX leads_by_hours ON leads(off_hours);

PRAGMA user_version = 4;
COMMIT;
