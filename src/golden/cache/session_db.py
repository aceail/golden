"""SQLite-backed session and feedback store.

Schema: ops/schema_sessions.sql
Retention policy: ops/data_retention.md
All text written here MUST be PII-scrubbed via golden.guardrails.pii_pipeline.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

_DEFAULT_DB_PATH = Path(__file__).parents[3] / "db" / "sessions.db"
_SCHEMA_PATH = Path(__file__).parents[3] / "ops" / "schema_sessions.sql"


def _ensure_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = _SCHEMA_PATH.read_text(encoding="utf-8")
    with sqlite3.connect(path) as conn:
        conn.executescript(schema)


@contextmanager
def _connect(path: Path) -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class SessionDB:
    """Thin wrapper around the session/feedback SQLite store.

    Args:
        db_path: Path to the SQLite file. Defaults to db/sessions.db.
    """

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._path = Path(db_path) if db_path else _DEFAULT_DB_PATH
        _ensure_db(self._path)

    # ------------------------------------------------------------------
    # session_log
    # ------------------------------------------------------------------

    def insert_turn(
        self,
        *,
        session_id: str,
        query_text: str,
        answer_text: str | None = None,
        patient_id: str | None = None,
        intent_type: str | None = None,
        agents_used: list[str] | None = None,
        route_conf: float | None = None,
        latency_ms: int | None = None,
        prompt_ver: str | None = None,
        cache_hit: bool = False,
        trace_id: str | None = None,
    ) -> int:
        """Insert a conversation turn and return the new row id."""
        sql = """
        INSERT INTO session_log
            (session_id, trace_id, patient_id, intent_type,
             query_text, answer_text, agents_used,
             route_conf, latency_ms, prompt_ver, cache_hit)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """
        params = (
            session_id,
            trace_id,
            patient_id,
            intent_type,
            query_text,
            answer_text,
            json.dumps(agents_used) if agents_used is not None else None,
            route_conf,
            latency_ms,
            prompt_ver,
            int(cache_hit),
        )
        with _connect(self._path) as conn:
            cur = conn.execute(sql, params)
            row_id: int = cur.lastrowid  # type: ignore[assignment]
        logger.debug("session_log insert id=%d session=%s", row_id, session_id)
        return row_id

    def get_session_turns(self, session_id: str) -> list[dict]:
        sql = "SELECT * FROM session_log WHERE session_id = ? ORDER BY id"
        with _connect(self._path) as conn:
            rows = conn.execute(sql, (session_id,)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # feedback
    # ------------------------------------------------------------------

    def insert_feedback(
        self,
        *,
        session_id: str,
        rating: int,
        turn_id: int | None = None,
        comment: str | None = None,
    ) -> int:
        """Record explicit user feedback.

        Args:
            session_id: Session this feedback belongs to.
            rating: 1 (thumbs up) or -1 (thumbs down).
            turn_id: Optional FK to session_log.id.
            comment: PII-scrubbed free-text comment.
        """
        if rating not in (1, -1):
            raise ValueError(f"rating must be 1 or -1, got {rating!r}")

        sql = """
        INSERT INTO feedback (session_id, turn_id, rating, comment)
        VALUES (?, ?, ?, ?)
        """
        with _connect(self._path) as conn:
            cur = conn.execute(sql, (session_id, turn_id, rating, comment))
            row_id: int = cur.lastrowid  # type: ignore[assignment]
        logger.debug("feedback insert id=%d session=%s rating=%d", row_id, session_id, rating)
        return row_id

    # ------------------------------------------------------------------
    # retention helpers (called by ops/run_retention.py)
    # ------------------------------------------------------------------

    def purge_old_turns(self, days: int = 30) -> int:
        """Delete session_log rows older than *days*. Returns deleted count."""
        sql = "DELETE FROM session_log WHERE created_at < datetime('now', ?)"
        with _connect(self._path) as conn:
            cur = conn.execute(sql, (f"-{days} days",))
            count: int = cur.rowcount
        logger.info("purge_old_turns: deleted %d rows (days=%d)", count, days)
        return count

    def purge_old_feedback(self, days: int = 90) -> int:
        """Aggregate then delete feedback rows older than *days*."""
        aggregate_sql = """
        INSERT INTO feedback_aggregate (date_bucket, thumbs_up, thumbs_down, avg_rating)
        SELECT
            date(created_at),
            SUM(CASE WHEN rating > 0 THEN 1 ELSE 0 END),
            SUM(CASE WHEN rating < 0 THEN 1 ELSE 0 END),
            AVG(rating)
        FROM feedback
        WHERE created_at < datetime('now', ?)
        GROUP BY date(created_at)
        ON CONFLICT(date_bucket) DO UPDATE SET
            thumbs_up   = excluded.thumbs_up,
            thumbs_down = excluded.thumbs_down,
            avg_rating  = excluded.avg_rating
        """
        delete_sql = "DELETE FROM feedback WHERE created_at < datetime('now', ?)"
        arg = (f"-{days} days",)
        with _connect(self._path) as conn:
            conn.execute(aggregate_sql, arg)
            cur = conn.execute(delete_sql, arg)
            count: int = cur.rowcount
        logger.info("purge_old_feedback: aggregated+deleted %d rows (days=%d)", count, days)
        return count

    def purge_patient(self, patient_id: str) -> int:
        """Force-delete all session_log rows for a patient (PIPA §35 request)."""
        sql = "DELETE FROM session_log WHERE patient_id = ?"
        with _connect(self._path) as conn:
            cur = conn.execute(sql, (patient_id,))
            count: int = cur.rowcount
        logger.info("purge_patient: deleted %d rows for patient_id=%s", count, patient_id)
        return count

    def vacuum(self) -> None:
        with sqlite3.connect(self._path) as conn:
            conn.execute("VACUUM")
