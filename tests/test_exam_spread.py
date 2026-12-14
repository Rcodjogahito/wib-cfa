"""
Session 72: mock exam questions are spread across a topic's learning modules,
wrong answers first inside a module, and respect the source filter.

Run:  python -m pytest tests -q      (throwaway SQLite, never production)
"""

import os
import sqlite3
import uuid

os.environ["WIB_FORCE_SQLITE"] = "1"

from src.adaptive import _spread_by_module  # noqa: E402


def _q(lm):
    return {"id": str(uuid.uuid4()), "module_no": lm}


def test_spread_covers_every_module_before_repeating():
    pool = [_q(1) for _ in range(20)] + [_q(2) for _ in range(2)] + [_q(3) for _ in range(2)]
    got = _spread_by_module([], pool, 6)
    assert len(got) == 6
    assert sorted(q["module_no"] for q in got) == [1, 1, 2, 2, 3, 3]


def test_wrong_first_inside_module():
    wrong = [_q(1)]
    others = [_q(1) for _ in range(5)]
    got = _spread_by_module(wrong, others, 1)
    assert got[0]["id"] == wrong[0]["id"]


def test_short_pool_returns_all():
    pool = [_q(None) for _ in range(3)]
    assert len(_spread_by_module([], pool, 10)) == 3


def test_exam_source_filter(tmp_path, monkeypatch):
    path = tmp_path / "wib_exam.db"
    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.adaptive import get_exam_questions
    from src.database import OFFICIAL_SOURCE, Database
    d = Database()
    conn = sqlite3.connect(path)
    for i in range(40):
        src = OFFICIAL_SOURCE if i % 2 else "Kaplan"
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,source,universe,module_no) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), "Fixed Income", "medium", "q", "a", "b", "c", "A", src, "2027", (i // 2) % 4 + 1))
    conn.commit()
    conn.close()
    monkeypatch.setattr("src.database._u", lambda u=None: u or "2027")
    got = get_exam_questions("nobody", {"Fixed Income": 8}, db=d, source_group="official")
    assert len(got) == 8
    assert {q["source"] for q in got} == {OFFICIAL_SOURCE}
    assert sorted(q["module_no"] for q in got) == [1, 1, 2, 2, 3, 3, 4, 4]
