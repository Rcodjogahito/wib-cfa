"""
Session 72: a 2027 quiz can be narrowed to one learning module of a topic.

Run:  python -m pytest tests -q      (throwaway SQLite, never production)
"""

import os
import sqlite3
import uuid

os.environ["WIB_FORCE_SQLITE"] = "1"


def test_module_filter(tmp_path, monkeypatch):
    path = tmp_path / "wib_lm.db"
    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.database import Database
    d = Database()
    conn = sqlite3.connect(path)
    ids = {1: [], 2: []}
    for lm in (1, 1, 1, 2, 2):
        qid = str(uuid.uuid4())
        ids[lm].append(qid)
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,source,universe,module_no) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (qid, "Fixed Income", "medium", "q", "a", "b", "c", "A", "Kaplan", "2027", lm))
    conn.commit()
    conn.close()
    got = {q["id"] for q in d.get_questions(topic="Fixed Income", n=100, universe="2027", module_no=2)}
    assert got == set(ids[2])
    every = {q["id"] for q in d.get_questions(topic="Fixed Income", n=100, universe="2027")}
    assert every == set(ids[1] + ids[2])
