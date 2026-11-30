"""
Phase 3: question-source filter of the 2027 universe (official curriculum vs WIB bank).

Run:  python -m pytest tests -q      (throwaway SQLite, never production)
"""

import os
import sqlite3
import uuid

import pytest

os.environ["WIB_FORCE_SQLITE"] = "1"

OFFICIAL = "CFA Institute 2027 Curriculum"


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = tmp_path / "wib_sources.db"
    monkeypatch.setenv("WIB_SQLITE_PATH", str(path))
    from src.database import Database
    d = Database()
    conn = sqlite3.connect(path)
    rows = []
    for i in range(6):
        rows.append(("Equities", OFFICIAL, "2027"))
    for i in range(4):
        rows.append(("Equities", "Kaplan", "2027"))
    rows.append(("Equities", "UWorld", "2027"))
    rows.append(("Equity Investments", "Kaplan", "classic"))
    for topic, src, u in rows:
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,source,universe) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), topic, "medium", "q", "a", "b", "c", "A", src, u))
    conn.commit()
    conn.close()
    return d


def test_source_options_only_where_an_official_source_exists():
    from src.universe import source_options
    assert source_options("classic") == []
    assert [k for k, _ in source_options("2027")] == [None, "official", "wib"]


def test_is_official():
    from src.universe import is_official
    assert is_official({"source": OFFICIAL}, "2027")
    assert not is_official({"source": "Kaplan"}, "2027")
    assert not is_official({"source": OFFICIAL}, "classic")


def test_database_constant_matches_config():
    from src.database import OFFICIAL_SOURCE
    from src.universe import official_source
    assert OFFICIAL_SOURCE == official_source("2027") == OFFICIAL


def test_get_questions_source_groups(db):
    all_ = db.get_questions(topic="Equities", universe="2027")
    off = db.get_questions(topic="Equities", universe="2027", source_group="official")
    wib = db.get_questions(topic="Equities", universe="2027", source_group="wib")
    assert len(all_) == 11
    assert len(off) == 6 and all(q["source"] == OFFICIAL for q in off)
    assert len(wib) == 5 and all(q["source"] != OFFICIAL for q in wib)
    assert {q["id"] for q in off} | {q["id"] for q in wib} == {q["id"] for q in all_}


def test_source_filter_never_crosses_universes(db):
    wib = db.get_questions(universe="2027", source_group="wib")
    assert all(q["universe"] == "2027" for q in wib)
    classic = db.get_questions(universe="classic")
    assert classic and all(q["universe"] == "classic" for q in classic)
    assert all(q["source"] != OFFICIAL for q in classic)
