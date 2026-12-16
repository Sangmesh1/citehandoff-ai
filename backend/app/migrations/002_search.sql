PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

-- rowid is the immutable passages.id. Publication maintains both indexes together.
CREATE VIRTUAL TABLE IF NOT EXISTS passage_fts USING fts5(section, body);

CREATE TABLE IF NOT EXISTS passage_vectors (
    passage_id INTEGER PRIMARY KEY REFERENCES passages(id) ON DELETE CASCADE,
    model TEXT NOT NULL,
    dimensions INTEGER NOT NULL CHECK (dimensions > 0),
    embedding BLOB NOT NULL CHECK (length(embedding) = 4 * dimensions)
);

-- Queries also check expiry against the same clock before taking either top ten.
CREATE VIEW IF NOT EXISTS approved_passages AS
    SELECT p.id, p.version_id, p.section, p.body, v.expires_at
    FROM passages p JOIN source_versions v ON p.version_id = v.id
    WHERE v.state = 'published' AND v.approved_by IS NOT NULL AND v.published_at IS NOT NULL;

PRAGMA user_version = 2;
COMMIT;
