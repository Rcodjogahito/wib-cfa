"""
Phase 4: study notes, formula sheet and module flashcards of the 2027 universe (SQLite, AppTest).
Synthetic content only (the repository is public: no curriculum text here).
"""

import json
import os
import sqlite3
import uuid

import pytest

os.environ["WIB_FORCE_SQLITE"] = "1"

from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOPIC = "Quantitative Methods"


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "wib_study.db"
    os.environ["WIB_SQLITE_PATH"] = str(path)
    import src.auth
    src.auth._cookie_component = lambda: None
    from src.database import Database
    db = Database()
    conn = sqlite3.connect(path)
    rows = [
        ("module:V01_LM01", 1, "module", 0, "Synthetic Module One", "",
         {"sections": [{"title": "2. Section A", "los": ["compute the synthetic ratio"]}]}),
        ("module:V01_LM02", 2, "module", 0, "Synthetic Module Two", "", {"sections": []}),
        ("note:V01_LM01", 1, "note", 0, "Synthetic Module One",
         "## 2. Section A\n**LOS:** compute the synthetic ratio\n\n- **Zeta ratio** compares A with B.\n\n"
         "⟪Z=\\frac{A}{B}⟫", {}),
        ("formula:V01_LM01:001", 1, "formula", 1, "Zeta ratio", "⟪Z=\\frac{A}{B}⟫",
         {"where": ["A = first amount", "B = second amount"], "section": "2. Section A"}),
    ]
    for rid, lm, kind, pos, title, body, meta in rows:
        conn.execute("INSERT INTO study_items (id,universe,topic,lm,kind,position,title,body_md,meta) "
                     "VALUES (?,?,?,?,?,?,?,?,?)", (rid, "2027", TOPIC, lm, kind, pos, title, body, json.dumps(meta)))
    cards = [
        ("Zeta term", "A synthetic definition with ⟦x_{1}⟧.", 1, {"kind": "glossary"}),
        ("Zeta ratio", "⟪Z=\\frac{A}{B}⟫\n\n- A = first amount", 1, {"kind": "formula"}),
        ("Omega term", "Another synthetic definition.", 2, {"kind": "glossary"}),
    ]
    for concept, definition, lm, meta in cards:
        conn.execute("INSERT INTO flashcards (id,topic,concept_en,definition_en,universe,lm,meta) "
                     "VALUES (?,?,?,?,?,?,?)", (str(uuid.uuid4()), TOPIC, concept, definition, "2027", lm,
                                                json.dumps(meta)))
    conn.commit()
    conn.close()
    admin = db.get_or_create_user("samto", "Sam")
    return db, admin


def _run(path, user, **state):
    at = AppTest.from_file(os.path.join(ROOT, "streamlit_app.py"), default_timeout=60)
    at.switch_page(path)
    at.session_state["user_id"] = user["id"]
    at.session_state["user_email"] = user["email"]
    at.session_state["user_first_name"] = user["first_name"]
    at.session_state["user_username"] = user["first_name"]
    at.session_state["_browser_uid"] = user["id"]
    at.session_state["universe"] = "2027"
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _text(at):
    parts = [m.value for m in at.markdown] + [i.value for i in at.info] + [c.value for c in at.caption]
    return "\n".join(str(p) for p in parts)


def test_db_accessors(env):
    db, _ = env
    assert [m["lm"] for m in db.get_study_items(TOPIC, "module", universe="2027")] == [1, 2]
    f = db.get_study_items(TOPIC, "formula", lm=1, universe="2027")
    assert f[0]["meta"]["where"] == ["A = first amount", "B = second amount"]
    assert len(db.get_flashcards(topic=TOPIC, universe="2027", lm=1)) == 2
    assert len(db.get_flashcards(topic=TOPIC, universe="2027")) == 3
    assert db.get_study_items(TOPIC, "note", universe="classic") == []


def test_study_module_with_note(env):
    _, admin = env
    at = _run("pages/1_Study.py", admin, study_topic=TOPIC)
    txt = _text(at)
    assert "Zeta ratio" in txt and "$$" in txt          # note rendered with KaTeX display math
    assert "Zeta term" in txt                            # key terms tab
    assert "compute the synthetic ratio" in txt          # LOS tab


def test_study_module_without_note(env):
    _, admin = env
    at = _run("pages/1_Study.py", admin, study_topic=TOPIC, **{f"study_lm_{TOPIC}": 2})
    assert "being written and verified" in _text(at)


def test_study_formula_sheet(env):
    _, admin = env
    at = _run("pages/1_Study.py", admin, study_topic=TOPIC, **{f"study_lm_{TOPIC}": "sheet"})
    txt = _text(at)
    assert "formula sheet" in txt and "Zeta ratio" in txt


@pytest.mark.parametrize("mode", ["Free review", "Leitner mode (adaptive)"])
def test_flashcards_module_filter_and_reveal(env, mode):
    _, admin = env
    at = _run("pages/3_Flashcards.py", admin, fc_topic=TOPIC, fc_mode=mode, fc_lm=1,
              fc_kind="Formulas")
    assert len(at.session_state["fc_cards"]) == 1
    at.button[[b.label for b in at.button].index("Reveal")].click().run()
    assert not at.exception
    assert "$$" in _text(at)
    # a flipped formula (KaTeX) card can be rated (session 72: buttons were missing)
    labels = [b.label for b in at.button]
    assert {"I knew it ✓", "Study more", "Skip →"} <= set(labels), labels
    at.button[labels.index("I knew it ✓")].click().run()
    assert not at.exception
    assert at.session_state["fc_knew"] == 1 and at.session_state["fc_idx"] == 1


def test_progress_module_mastery_and_quiz_link(env):
    """Session 72: Progress (2027) shows the score per module; a weak module's
    Quiz button opens the quiz on that module."""
    db, admin = env
    path = os.environ["WIB_SQLITE_PATH"]
    conn = sqlite3.connect(path)
    qids = {1: [], 2: []}
    for lm in (1,) * 6 + (2,) * 2:
        qid = str(uuid.uuid4())
        qids[lm].append(qid)
        conn.execute(
            "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
            "correct_answer,source,universe,module_no) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (qid, TOPIC, "medium", f"Synthetic question LM{lm}", "a", "b", "c", "A", "Kaplan", "2027", lm))
    conn.commit()
    conn.close()
    for i, qid in enumerate(qids[1]):                  # LM1: 2/6 correct -> weak
        db.save_attempt(admin["id"], qid, "A", i < 2, 10, "quiz", universe="2027")
    for qid in qids[2]:                                # LM2: 2/2 correct
        db.save_attempt(admin["id"], qid, "A", True, 10, "quiz", universe="2027")

    at = _run("pages/4_Progress.py", admin, progress_module_topic=TOPIC)
    txt = _text(at)
    assert "Mastery by learning module" in txt
    assert "Weakest modules" in txt and "LM1 Synthetic Module One" in txt and "**33%** (2/6)" in txt
    df = at.dataframe[0].value
    assert list(df["Module"]) == ["LM1 · Synthetic Module One", "LM2 · Synthetic Module Two"]
    assert list(df["Answered"]) == [6, 2] and list(df["Score"]) == [33, 100]

    at.button(key=f"weak_quiz_{TOPIC}_1").click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert at.selectbox(key=f"quiz_lm_{TOPIC}").value == 1
