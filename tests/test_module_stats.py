"""
Session 72: per-module score of a user (Progress, 2027 universe).

Run:  python -m pytest tests -q      (throwaway SQLite, never production)
"""

import os
import sqlite3
import uuid

os.environ["WIB_FORCE_SQLITE"] = "1"


def test_module_stats(tmp_path, monkeypatch):
    path = tmp_path / "wib_ms.db"
    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.database import Database
    d = Database()
    conn = sqlite3.connect(path)
    q = {}
    for name, lm, universe in (("a", 1, "2027"), ("b", 2, "2027"), ("h", 2, "2027_hidden"), ("c", 3, "classic")):
        q[name] = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,source,universe,module_no) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (q[name], "Fixed Income", "medium", "q", "a", "b", "c", "A", "Kaplan", universe, lm))
    conn.commit()
    conn.close()
    for name, ok, universe in (("a", 1, "2027"), ("a", 0, "2027"), ("b", 1, "2027"),
                               ("h", 0, "2027"), ("c", 1, "classic")):
        d.save_attempt("u1", q[name], "A", bool(ok), 10, "quiz", universe=universe)
    d.save_attempt("u2", q["a"], "A", True, 10, "quiz", universe="2027")
    st = d.get_module_stats("u1", universe="2027")
    assert st == {("Fixed Income", 1): {"attempted": 2, "correct": 1},
                  ("Fixed Income", 2): {"attempted": 2, "correct": 1}}
