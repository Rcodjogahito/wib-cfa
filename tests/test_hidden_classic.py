"""
Session 71: defective classic questions moved to universe 'classic_hidden' are
never drawn, but a session already started still restores them.

Run:  python -m pytest tests -q      (throwaway SQLite, never production)
"""

import os
import sqlite3
import uuid

import pytest

os.environ["WIB_FORCE_SQLITE"] = "1"


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = tmp_path / "wib_hidden.db"
    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.database import Database
    d = Database()
    conn = sqlite3.connect(path)
    ids = {"visible": [str(uuid.uuid4()) for _ in range(3)], "hidden": [str(uuid.uuid4())]}
    for kind, universe in (("visible", "classic"), ("hidden", "classic_hidden")):
        for qid in ids[kind]:
            conn.execute(
                "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
                "correct_answer,source,universe) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (qid, "Fixed Income", "medium", "q", "a", "b", "c", "A", "Kaplan", universe))
    conn.commit()
    conn.close()
    return d, ids


def test_hidden_never_drawn(db):
    d, ids = db
    drawn = {q["id"] for q in d.get_questions(topic="Fixed Income", n=10000, universe="classic")}
    assert set(ids["visible"]) <= drawn
    assert not set(ids["hidden"]) & drawn
    drawn_all = {q["id"] for q in d.get_questions(n=10000, universe="classic")}
    assert not set(ids["hidden"]) & drawn_all


def test_lookup_by_id_excludes_hidden_by_default(db):
    d, ids = db
    all_ids = ids["visible"] + ids["hidden"]
    assert [q["id"] for q in d.get_questions_by_ids(all_ids, universe="classic")] == ids["visible"]


def test_restore_keeps_hidden_questions_of_a_started_session(db):
    d, ids = db
    all_ids = ids["hidden"] + ids["visible"]
    got = d.get_questions_by_ids(all_ids, universe="classic", include_hidden=True)
    assert [q["id"] for q in got] == all_ids


def test_hidden_never_leaks_into_2027(db):
    d, ids = db
    assert d.get_questions_by_ids(ids["hidden"], universe="2027", include_hidden=True) == []


def test_2027_hidden_same_rule(db, tmp_path):
    """Session 72: '2027_hidden' follows the classic rule inside the 2027 universe."""
    import sqlite3 as _sq
    d, _ = db
    path = os.environ["WIB_SQLITE_PATH"]
    vis, hid = str(uuid.uuid4()), str(uuid.uuid4())
    conn = _sq.connect(path)
    for qid, universe in ((vis, "2027"), (hid, "2027_hidden")):
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,source,universe) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (qid, "Fixed Income", "medium", "q", "a", "b", "c", "A", "Kaplan", universe))
    conn.commit()
    conn.close()
    drawn = {q["id"] for q in d.get_questions(n=10000, universe="2027")}
    assert vis in drawn and hid not in drawn
    assert [q["id"] for q in d.get_questions_by_ids([hid, vis], universe="2027")] == [vis]
    assert [q["id"] for q in d.get_questions_by_ids([hid, vis], universe="2027", include_hidden=True)] == [hid, vis]
    assert d.get_questions_by_ids([hid], universe="classic", include_hidden=True) == []
