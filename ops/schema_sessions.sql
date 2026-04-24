-- Session and feedback DB schema
-- Engine: SQLite (prod: PostgreSQL-compatible standard SQL)
-- Retention: session_log 30d, feedback 90d (see ops/data_retention.md)
-- PII: all text fields must be scrubbed via pii_pipeline before INSERT

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------------
-- session_log: one row per chatbot conversation turn
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS session_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT    NOT NULL,          -- UUID, ties turns together
    trace_id      TEXT,                      -- Langfuse trace id (same value)
    patient_id    TEXT,                      -- resolved patient id (nullable)
    intent_type   TEXT,                      -- QueryRouterAgent classification
    query_text    TEXT    NOT NULL,          -- PII-scrubbed user query
    answer_text   TEXT,                      -- PII-scrubbed final answer
    agents_used   TEXT,                      -- JSON array of agent names
    route_conf    REAL,                      -- routing confidence [0,1]
    latency_ms    INTEGER,                   -- wall-clock ms for full pipeline
    prompt_ver    TEXT,                      -- prompt registry version tag
    cache_hit     INTEGER NOT NULL DEFAULT 0, -- 1 if semantic cache served
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_session_log_session_id  ON session_log(session_id);
CREATE INDEX IF NOT EXISTS idx_session_log_created_at  ON session_log(created_at);
CREATE INDEX IF NOT EXISTS idx_session_log_patient_id  ON session_log(patient_id);

-- ---------------------------------------------------------------------------
-- feedback: explicit user signals (thumbs up/down + optional comment)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS feedback (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT    NOT NULL,
    turn_id       INTEGER REFERENCES session_log(id) ON DELETE SET NULL,
    rating        INTEGER NOT NULL CHECK (rating IN (-1, 1)), -- -1=down, 1=up
    comment       TEXT,                      -- optional free-text, PII-scrubbed
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_feedback_session_id ON feedback(session_id);
CREATE INDEX IF NOT EXISTS idx_feedback_created_at ON feedback(created_at);

-- ---------------------------------------------------------------------------
-- feedback_aggregate: anonymised daily rollup (kept after raw rows deleted)
-- see data_retention.md §2.1 for the INSERT … ON CONFLICT logic
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS feedback_aggregate (
    date_bucket   TEXT    PRIMARY KEY,       -- YYYY-MM-DD
    thumbs_up     INTEGER NOT NULL DEFAULT 0,
    thumbs_down   INTEGER NOT NULL DEFAULT 0,
    avg_rating    REAL
);
