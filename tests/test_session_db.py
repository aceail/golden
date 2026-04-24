"""Tests for session/feedback DB — Task #6."""

from __future__ import annotations

import pytest

from golden.cache.session_db import SessionDB


@pytest.fixture
def db(tmp_path):
    return SessionDB(db_path=tmp_path / "test_sessions.db")


class TestSessionLog:
    def test_insert_and_retrieve(self, db):
        row_id = db.insert_turn(
            session_id="sess-001",
            query_text="NIHSS 점수가 몇 점인가요?",
            answer_text="8점입니다.",
            patient_id="CN-001",
            intent_type="detail_search",
            agents_used=["DetailSearchAgent"],
            route_conf=0.95,
            latency_ms=312,
            cache_hit=False,
        )
        assert row_id > 0
        turns = db.get_session_turns("sess-001")
        assert len(turns) == 1
        assert turns[0]["query_text"] == "NIHSS 점수가 몇 점인가요?"
        assert turns[0]["patient_id"] == "CN-001"
        assert turns[0]["cache_hit"] == 0

    def test_multiple_turns_ordered(self, db):
        for i in range(3):
            db.insert_turn(session_id="sess-002", query_text=f"q{i}")
        turns = db.get_session_turns("sess-002")
        assert [t["query_text"] for t in turns] == ["q0", "q1", "q2"]

    def test_empty_session(self, db):
        assert db.get_session_turns("nonexistent") == []


class TestFeedback:
    def test_thumbs_up(self, db):
        row_id = db.insert_feedback(session_id="sess-003", rating=1)
        assert row_id > 0

    def test_thumbs_down(self, db):
        row_id = db.insert_feedback(session_id="sess-003", rating=-1, comment="답변이 틀렸어요")
        assert row_id > 0

    def test_invalid_rating_raises(self, db):
        with pytest.raises(ValueError, match="rating"):
            db.insert_feedback(session_id="sess-003", rating=0)

    def test_feedback_with_turn_id(self, db):
        turn_id = db.insert_turn(session_id="sess-004", query_text="q")
        fb_id = db.insert_feedback(session_id="sess-004", rating=1, turn_id=turn_id)
        assert fb_id > 0


class TestRetention:
    def test_purge_old_turns(self, db, tmp_path):
        import sqlite3

        db_path = tmp_path / "test_sessions.db"
        conn = sqlite3.connect(db_path)
        # Insert old row directly (40 days ago)
        conn.execute(
            "INSERT INTO session_log (session_id, query_text, created_at) "
            "VALUES (?,?,datetime('now','-40 days'))",
            ("old-sess", "old query"),
        )
        conn.commit()
        conn.close()
        old_db = SessionDB(db_path=db_path)
        deleted = old_db.purge_old_turns(days=30)
        assert deleted == 1

    def test_purge_old_feedback(self, db, tmp_path):
        import sqlite3

        db_path = tmp_path / "test_sessions.db"
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO feedback (session_id, rating, created_at) VALUES (?,?,datetime('now','-100 days'))",
            ("old-sess", 1),
        )
        conn.commit()
        conn.close()
        old_db = SessionDB(db_path=db_path)
        deleted = old_db.purge_old_feedback(days=90)
        assert deleted == 1

    def test_purge_patient(self, db):
        db.insert_turn(session_id="s1", query_text="q1", patient_id="CN-DEL")
        db.insert_turn(session_id="s2", query_text="q2", patient_id="CN-DEL")
        db.insert_turn(session_id="s3", query_text="q3", patient_id="CN-KEEP")
        deleted = db.purge_patient("CN-DEL")
        assert deleted == 2
        assert db.get_session_turns("s3") != []
