PRAGMA foreign_keys = ON;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS staff (
    id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'operator')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS staff_sessions (
    token_hash TEXT PRIMARY KEY NOT NULL,
    staff_id TEXT NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS session_expiry ON staff_sessions(expires_at);

CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY NOT NULL,
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS source_versions (
    id TEXT PRIMARY KEY NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    revision INTEGER NOT NULL CHECK (revision > 0),
    kind TEXT NOT NULL CHECK (kind IN ('txt', 'markdown', 'pdf', 'faq')),
    content_hash TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'published', 'retired')),
    created_by TEXT NOT NULL REFERENCES staff(id),
    created_at TEXT NOT NULL,
    approved_by TEXT REFERENCES staff(id),
    published_at TEXT,
    expires_at TEXT,
    UNIQUE (source_id, revision),
    CHECK (state != 'published' OR (approved_by IS NOT NULL AND published_at IS NOT NULL))
);

CREATE UNIQUE INDEX IF NOT EXISTS one_published_version
    ON source_versions(source_id) WHERE state = 'published';
CREATE INDEX IF NOT EXISTS versions_created ON source_versions(created_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY,
    version_id TEXT NOT NULL REFERENCES source_versions(id),
    ordinal INTEGER NOT NULL CHECK (ordinal > 0),
    section TEXT NOT NULL,
    body TEXT NOT NULL,
    UNIQUE (version_id, ordinal)
);

PRAGMA user_version = 1;
COMMIT;
