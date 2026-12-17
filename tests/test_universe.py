"""
Universe isolation and non-regression tests (phase 1).

Run:  python -m pytest tests -q
Uses a throwaway SQLite database (WIB_FORCE_SQLITE=1), never production.
"""

import os
import shutil
import sqlite3
import uuid

import pytest

os.environ["WIB_FORCE_SQLITE"] = "1"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ── Config ────────────────────────────────────────────────────────────────────

def test_config_is_valid():
    from src.universe import validate_config
    assert validate_config() == []


def test_classic_config_matches_pre_universe_values():
    """classic must reproduce exactly what the pages hard-coded before universes."""
    from src.universe import UNIVERSES, weight_label
    c = UNIVERSES["classic"]
    assert c["topics"] == [
        "Ethics & Professional Standards", "Quantitative Methods", "Economics",
        "Financial Statement Analysis", "Corporate Issuers", "Equity Investments",
        "Fixed Income", "Derivatives", "Alternative Investments", "Portfolio Management",
    ]
    # src/progress.py readiness weights (before)
    assert c["weights"] == {
        "Ethics & Professional Standards": 0.15, "Quantitative Methods": 0.10,
        "Economics": 0.10, "Financial Statement Analysis": 0.13, "Corporate Issuers": 0.09,
        "Equity Investments": 0.11, "Fixed Income": 0.11, "Derivatives": 0.06,
        "Alternative Investments": 0.06, "Portfolio Management": 0.09,
    }
    # streamlit_app.py / 4_Progress.py weight labels (before)
    before = {
        "Ethics & Professional Standards": "15–20%", "Quantitative Methods": "6–9%",
        "Economics": "6–9%", "Financial Statement Analysis": "11–14%",
        "Corporate Issuers": "6–9%", "Equity Investments": "11–14%",
        "Fixed Income": "11–14%", "Derivatives": "5–8%",
        "Alternative Investments": "7–10%", "Portfolio Management": "8–12%",
    }
    assert {t: weight_label(t, "classic") for t in c["topics"]} == before
    # 5_Exam_Simulator.py counts (before)
    assert c["exam_counts_180"] == {
        "Ethics & Professional Standards": 27, "Quantitative Methods": 14, "Economics": 14,
        "Financial Statement Analysis": 21, "Corporate Issuers": 14, "Equity Investments": 21,
        "Fixed Income": 21, "Derivatives": 12, "Alternative Investments": 15,
        "Portfolio Management": 21,
    }
    assert c["exam_counts_45"] == {
        "Ethics & Professional Standards": 8, "Quantitative Methods": 4, "Economics": 4,
        "Financial Statement Analysis": 5, "Corporate Issuers": 3, "Equity Investments": 5,
        "Fixed Income": 5, "Derivatives": 3, "Alternative Investments": 4,
        "Portfolio Management": 4,
    }
    assert c["public"] is True


def test_2027_config_official_values():
    from src.universe import UNIVERSES
    u = UNIVERSES["2027"]
    assert u["weight_ranges"] == {
        "Ethical and Professional Standards": (10, 15), "Quantitative Methods": (11, 14),
        "Economics": (6, 9), "Financial Statement Analysis": (11, 14),
        "Corporate Finance": (6, 9), "Equities": (11, 14), "Fixed Income": (11, 14),
        "Derivatives": (6, 9), "Alternative Investments": (6, 9),
        "Portfolio Construction": (8, 12),
    }
    assert u["public"] is True  # opened to every user on 2026-12-15


def test_availability():
    from src.universe import available_universes
    assert available_universes("someone") == ["classic", "2027"]
    assert available_universes("samto") == ["classic", "2027"]


# ── Database isolation (SQLite) ───────────────────────────────────────────────

@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = tmp_path / "wib_test.db"
    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.database import Database
    d = Database()
    # one 2027 question per topic so the 2027 universe has content
    from src.universe import topics
    conn = sqlite3.connect(path)
    for t in topics("2027"):
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,universe) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), t, "medium", f"2027 question {t}", "a", "b", "c", "A", "2027"),
        )
    conn.commit()
    conn.close()
    return d


def test_questions_are_scoped(db):
    n_classic = db.count_questions("classic")
    assert n_classic > 0
    assert db.count_questions("2027") == 10
    qs = db.get_questions(universe="2027")
    assert qs and all(q["universe"] == "2027" for q in qs)
    qs = db.get_questions(universe="classic", n=50)
    assert qs and all(q["universe"] == "classic" for q in qs)
    # topic of the other universe returns nothing
    assert db.get_questions(topic="Equities", universe="classic") == []
    assert db.get_questions(topic="Equity Investments", universe="2027") == []
    # by-ids never crosses universes
    q27 = db.get_questions(universe="2027")[0]
    assert db.get_questions_by_ids([q27["id"]], universe="classic") == []
    assert len(db.get_questions_by_ids([q27["id"]], universe="2027")) == 1


def test_user_data_is_scoped(db):
    user = db.get_or_create_user(f"t{uuid.uuid4().hex[:6]}xx", "Tester")
    uid = user["id"]
    q_c = db.get_questions(universe="classic", n=1)[0]
    q_n = db.get_questions(universe="2027", n=1)[0]

    db.save_attempt(uid, q_c["id"], "B", False, 10, "quiz", universe="classic")
    db.save_attempt(uid, q_n["id"], "B", False, 10, "quiz", universe="2027")
    assert db.get_wrong_question_ids(uid, universe="classic") == [q_c["id"]]
    assert db.get_wrong_question_ids(uid, universe="2027") == [q_n["id"]]

    db.save_session(uid, "quiz", "All", 10, 7, 60, universe="classic")
    assert len(db.get_sessions(uid, universe="classic")) == 1
    assert db.get_sessions(uid, universe="2027") == []

    # same topic name in both universes -> two independent progress rows
    db.update_progress(uid, "Fixed Income", 3, 4, universe="classic")
    db.update_progress(uid, "Fixed Income", 1, 4, universe="2027")
    pc = db.get_progress(uid, universe="classic")
    pn = db.get_progress(uid, universe="2027")
    assert [(r["topic"], r["total_correct"]) for r in pc] == [("Fixed Income", 3)]
    assert [(r["topic"], r["total_correct"]) for r in pn] == [("Fixed Income", 1)]


def test_saved_states_are_scoped(db, monkeypatch):
    import src.database as dbmod
    user = db.get_or_create_user(f"s{uuid.uuid4().hex[:6]}xx", "Saver")
    uid = user["id"]
    qc = db.get_questions(universe="classic", n=3)
    qn = db.get_questions(universe="2027", n=3)

    monkeypatch.setattr(dbmod, "current_universe", lambda: "classic")
    db.save_quiz_progress(uid, 1, [q["id"] for q in qc], {"0": "A"}, 0.0, "All (Adaptive)", False)
    db.save_exam_date_pref(uid, "2026-11-20")
    db.save_leitner_ids(uid, ["c1"])
    db.save_diagnostic_progress(uid, 0, qc, [], 0.0)

    monkeypatch.setattr(dbmod, "current_universe", lambda: "2027")
    assert db.load_quiz_progress(uid) is None
    assert db.load_exam_date_pref(uid) is None
    assert db.load_leitner_ids(uid) == []
    assert db.load_diagnostic_progress(uid) is None
    db.save_quiz_progress(uid, 0, [q["id"] for q in qn], {}, 0.0, "Equities", False)
    db.save_exam_date_pref(uid, "2027-05-20")
    db.clear_diagnostic_progress(uid)  # must not erase the classic one

    monkeypatch.setattr(dbmod, "current_universe", lambda: "classic")
    saved = db.load_quiz_progress(uid)
    assert saved and [q["id"] for q in saved["quiz_questions"]] == [q["id"] for q in qc]
    assert db.load_exam_date_pref(uid) == "2026-11-20"
    assert db.load_leitner_ids(uid) == ["c1"]
    assert db.load_diagnostic_progress(uid) is not None

    monkeypatch.setattr(dbmod, "current_universe", lambda: "2027")
    assert db.load_exam_date_pref(uid) == "2027-05-20"
    assert db.load_quiz_progress(uid)["quiz_topic"] == "Equities"


def test_diagnostic_and_last_universe(db):
    user = db.get_or_create_user(f"d{uuid.uuid4().hex[:6]}xx", "Diag")
    uid = user["id"]
    assert db.get_diagnostic_status(uid, "classic") == (False, None)
    assert db.get_diagnostic_status(uid, "2027") == (False, None)
    db.set_diagnostic_result(uid, 55.0, universe="2027")
    assert db.get_diagnostic_status(uid, "2027") == (True, 55.0)
    assert db.get_diagnostic_status(uid, "classic") == (False, None)  # classic untouched
    db.set_diagnostic_result(uid, 70.0, universe="classic")
    assert db.get_diagnostic_status(uid, "classic") == (True, 70.0)
    assert db.get_user_by_id(uid)["diagnostic_score"] == 70.0  # classic still in users

    assert db.get_last_universe(uid) is None
    db.touch_universe(uid, "classic")
    db.touch_universe(uid, "2027")
    assert db.get_last_universe(uid) == "2027"
    db.touch_universe(uid, "classic")
    assert db.get_last_universe(uid) == "classic"


def test_migration_of_pre_universe_sqlite(tmp_path, monkeypatch):
    """The committed local DB predates universes: migration keeps every row, all 'classic'."""
    src = os.path.join(ROOT, "wib_cfa.db")
    if not os.path.exists(src):
        pytest.skip("no local wib_cfa.db")
    path = tmp_path / "old.db"
    shutil.copy(src, path)
    before = {}
    conn = sqlite3.connect(path)
    for t in ("questions", "flashcards", "user_attempts", "user_sessions", "user_progress"):
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({t})")]
        cols = [c for c in cols if c != "universe"]
        before[t] = (cols, sorted(conn.execute(f"SELECT {','.join(cols)} FROM {t}").fetchall()))
    conn.close()

    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.database import Database
    Database()
    Database()  # idempotent

    conn = sqlite3.connect(path)
    for t, (cols, rows) in before.items():
        after = sorted(conn.execute(f"SELECT {','.join(cols)} FROM {t}").fetchall())
        assert after == rows, t
        assert conn.execute(f"SELECT COUNT(*) FROM {t} WHERE universe<>'classic'").fetchone()[0] == 0
    ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='user_progress'").fetchone()[0]
    assert "UNIQUE(user_id, universe, topic)" in ddl
    conn.close()


def test_topics_without_questions(db, tmp_path):
    assert db.topics_without_questions("2027") == []
    path = os.environ["WIB_SQLITE_PATH"]
    conn = sqlite3.connect(path)
    conn.execute("DELETE FROM questions WHERE universe='2027' AND topic IN ('Equities','Derivatives')")
    conn.commit()
    conn.close()
    assert db.topics_without_questions("2027") == []  # cached for a few minutes
    db.clear_count_cache()
    assert db.topics_without_questions("2027") == ["Equities", "Derivatives"]
    assert db.topics_without_questions("classic") == []
