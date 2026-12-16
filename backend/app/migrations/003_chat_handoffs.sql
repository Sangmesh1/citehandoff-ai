PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS turns (
    id TEXT PRIMARY KEY NOT NULL,
    conversation_id TEXT NOT NULL REFERENCES conversations(id),
    request_id TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    question TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('answer', 'clarify', 'handoff')),
    reply TEXT NOT NULL,
    confidence REAL,
    created_at TEXT NOT NULL,
    UNIQUE (conversation_id, request_id)
);
CREATE INDEX IF NOT EXISTS turns_by_conversation ON turns(conversation_id, created_at);

CREATE TABLE IF NOT EXISTS retrieval_hits (
    turn_id TEXT NOT NULL REFERENCES turns(id),
    passage_id INTEGER NOT NULL REFERENCES passages(id),
    rank INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 5),
    score REAL NOT NULL,
    PRIMARY KEY (turn_id, passage_id),
    UNIQUE (turn_id, rank)
);

CREATE TABLE IF NOT EXISTS citations (
    turn_id TEXT NOT NULL,
    claim_no INTEGER NOT NULL CHECK (claim_no > 0),
    passage_id INTEGER NOT NULL,
    quote TEXT NOT NULL,
    PRIMARY KEY (turn_id, claim_no, passage_id),
    FOREIGN KEY (turn_id, passage_id) REFERENCES retrieval_hits(turn_id, passage_id)
);

CREATE TABLE IF NOT EXISTS handoffs (
    id TEXT PRIMARY KEY NOT NULL,
    turn_id TEXT NOT NULL UNIQUE REFERENCES turns(id),
    reason TEXT NOT NULL CHECK (reason IN ('requested','ambiguous','missing','stale','conflict',
                                         'low_confidence','citation_failed','dependency_failed')),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','resolved')),
    assignee_id TEXT REFERENCES staff(id),
    resolution TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT,
    CHECK ((status = 'open') = (assignee_id IS NULL)),
    CHECK ((status = 'resolved' AND resolved_at IS NOT NULL AND resolution IS NOT NULL
            AND length(trim(resolution)) > 0)
        OR (status != 'resolved' AND resolved_at IS NULL AND resolution IS NULL))
);
CREATE INDEX IF NOT EXISTS handoffs_by_status ON handoffs(status, created_at);

PRAGMA user_version = 3;
COMMIT;
