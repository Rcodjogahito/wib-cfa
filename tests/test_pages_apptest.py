"""
End-to-end page runs with Streamlit AppTest, in both universes (SQLite only).

Run:  python -m pytest tests -q
"""

import os
import sqlite3
import uuid

import pytest

os.environ["WIB_FORCE_SQLITE"] = "1"

from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["pages/1_Study.py", "pages/2_Quiz.py", "pages/3_Flashcards.py",
         "pages/4_Progress.py", "pages/5_Exam_Simulator.py"]


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "wib_app.db"
    os.environ["WIB_SQLITE_PATH"] = str(path)
    # The browser cookie bridge (components v2) cannot mount outside a browser.
    import src.auth
    src.auth._cookie_component = lambda: None
    from src.database import Database
    db = Database()
    from src.universe import topics
    conn = sqlite3.connect(path)
    for t in topics("2027"):
        for i in range(20):
            conn.execute(
                "INSERT INTO questions (id,topic,difficulty,question_en,option_a,option_b,option_c,"
                "correct_answer,explanation_en,universe) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (str(uuid.uuid4()), t, "medium", f"[2027] {t} question {i}", "a", "b", "c", "A",
                 "because", "2027"),
            )
    conn.commit()
    conn.close()
    admin = db.get_or_create_user("samto", "Sam")
    other = db.get_or_create_user(f"user{uuid.uuid4().hex[:4]}ab", "Other")
    return db, admin, other


def _login(at, user):
    at.session_state["user_id"] = user["id"]
    at.session_state["user_email"] = user["email"]
    at.session_state["user_first_name"] = user["first_name"]
    at.session_state["user_username"] = user["first_name"]
    at.session_state["_browser_uid"] = user["id"]  # cookie already in sync
    return at


def _run(path, user, universe=None, **state):
    # Always start from the entrypoint (page links resolve against it), then switch.
    at = AppTest.from_file(os.path.join(ROOT, "streamlit_app.py"), default_timeout=60)
    if path != "streamlit_app.py":
        at.switch_page(path)
    _login(at, user)
    if universe:
        at.session_state["universe"] = universe
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _text(at):
    parts = [m.value for m in at.markdown] + [i.value for i in at.info] + \
            [w.value for w in at.warning] + [c.value for c in at.caption]
    return "\n".join(str(p) for p in parts)


def test_non_admin_sees_both_universes(env):
    """2027 is public since 2026-12-15: every user chooses between the two."""
    _, _, other = env
    at = _run("streamlit_app.py", other)
    keys = sorted(b.key for b in at.button if b.key and b.key.startswith("open_universe_"))
    assert keys == ["open_universe_2027", "open_universe_classic"]
    assert "ADMIN PREVIEW" not in _text(at)
    at.button(key="open_universe_2027").click().run()
    assert not at.exception
    assert at.session_state["universe"] == "2027"


def test_admin_sees_selector_with_both_universes(env):
    _, admin, _ = env
    at = _run("streamlit_app.py", admin)
    keys = sorted(b.key for b in at.button if b.key and b.key.startswith("open_universe_"))
    assert keys == ["open_universe_2027", "open_universe_classic"]
    assert "ADMIN PREVIEW" not in _text(at)  # both universes are public
    at.button(key="open_universe_2027").click().run()
    assert not at.exception
    assert at.session_state["universe"] == "2027"
    txt = _text(at)
    assert "Initial Diagnostic" in txt or "Welcome" in txt


@pytest.mark.parametrize("universe", ["classic", "2027"])
@pytest.mark.parametrize("page", PAGES)
def test_every_page_runs_in_both_universes(env, universe, page):
    _, admin, _ = env
    at = _run(page, admin, universe=universe)
    txt = _text(at)
    if universe == "2027":
        assert "Equity Investments" not in txt and "Corporate Issuers" not in txt, page
    else:
        assert "Corporate Finance" not in txt and "Portfolio Construction" not in txt, page


def test_quiz_topic_options_follow_universe(env):
    _, admin, _ = env
    at = _run("pages/2_Quiz.py", admin, universe="2027")
    opts = at.selectbox[0].options
    assert "Equities" in opts and "Corporate Finance" in opts and "Equity Investments" not in opts
    at = _run("pages/2_Quiz.py", admin, universe="classic")
    opts = at.selectbox[0].options
    assert "Equity Investments" in opts and "Equities" not in opts


def test_quiz_in_2027_only_serves_2027_questions(env):
    _, admin, _ = env
    at = _run("pages/2_Quiz.py", admin, universe="2027")
    start = [b for b in at.button if "Start quiz" in str(b.label)][0]
    start.click().run()
    assert not at.exception
    qs = at.session_state["quiz_questions"]
    assert qs and all(q["universe"] == "2027" for q in qs)


def test_exam_counts_follow_universe(env):
    _, admin, _ = env
    at = _run("pages/5_Exam_Simulator.py", admin, universe="2027")
    txt = _text(at)
    assert "| Equities | 11–14% | 22 (12.2%) | 6 (13.3%) |" in txt
    at = _run("pages/5_Exam_Simulator.py", admin, universe="classic")
    txt = _text(at)
    assert "| Equity Investments | 11–14% | 21 (11.7%) | 5 (11.1%) |" in txt
    assert "| Ethics & Professional Standards | 15–20% | 27 (15.0%) | 8 (17.8%) |" in txt


def test_inner_page_restores_last_universe_after_restart(env):
    db, admin, _ = env
    db.touch_universe(admin["id"], "2027")
    at = _run("pages/4_Progress.py", admin)  # no universe in session (server restart)
    assert at.session_state["universe"] == "2027"


def test_switch_clears_universe_scoped_state(env):
    _, admin, _ = env
    at = _run("pages/4_Progress.py", admin, universe="classic",
              quiz_active=True, quiz_questions=[{"id": "x"}])
    at.button(key="nav_switch_universe").click().run()
    assert "quiz_questions" not in at.session_state
    assert "universe" not in at.session_state
    assert at.session_state["user_id"] == admin["id"]


def test_choice_survives_an_interrupted_rerun(env):
    """Production bug (2026-11-29): on Streamlit Cloud a rerun requested by the
    cookie bridge could interrupt the click rerun, losing `if st.button(...)`.
    The card buttons now store the choice in an on_click callback; Home must
    apply it on the next run even though the button itself reads False."""
    _, admin, _ = env
    at = _run("streamlit_app.py", admin, _universe_choice="2027")
    assert at.session_state["universe"] == "2027"
    assert "_universe_choice" not in at.session_state


def test_switch_request_survives_on_inner_page(env):
    _, admin, _ = env
    at = _run("pages/2_Quiz.py", admin, _universe_picker=True)
    assert "universe" not in at.session_state  # sent to the selector, not auto-restored
    keys = [b.key for b in at.button if b.key and b.key.startswith("open_universe_")]
    assert sorted(keys) == ["open_universe_2027", "open_universe_classic"]


def test_diagnostic_results_focus_areas_bold_html(env):
    """The 'Recommended focus areas' box is HTML: topic names in <b>, never raw **."""
    db, _, _ = env
    fresh = db.get_or_create_user(f"diag{uuid.uuid4().hex[:4]}cd", "Diag")
    from src.universe import topics
    qs = []
    for t in topics("2027"):
        qs += [q for q in db.get_questions(topic=t, n=3, universe="2027")]
    answers = [{"question_id": q["id"], "topic": q["topic"], "selected": "B", "correct": False} for q in qs]
    at = _run("streamlit_app.py", fresh, universe="2027", diag_questions=qs, diag_answers=answers,
              diag_answered_set=set(range(len(qs))), diag_idx=len(qs), diag_start=0.0)
    box = [m.value for m in at.markdown if "Recommended focus areas" in str(m.value)]
    assert box, "focus box not rendered"
    assert "<b>" in box[0] and "**" not in box[0]


@pytest.mark.parametrize("universe", ["classic", "2027"])
def test_home_dashboard_after_diagnostic(env, universe):
    """The dashboard (shown once the diagnostic is done) runs to the end.
    Session 72: a local list named `topics` shadowed topics() and crashed it."""
    db, _, _ = env
    done = db.get_or_create_user(f"dash{uuid.uuid4().hex[:4]}ef", "Dash")
    from src.universe import topics
    for t in topics(universe):
        db.update_progress(done["id"], t, 1, 3, universe=universe)
    db.set_diagnostic_result(done["id"], 33.3, universe=universe)
    at = _run("streamlit_app.py", done, universe=universe,
              diagnostic_done=True, diagnostic_score=33.3)
    txt = _text(at)
    assert "Detailed progress" in txt and "30-day program" in txt


@pytest.mark.parametrize("universe", ["classic", "2027"])
def test_exam_results_screen(env, universe):
    """The results screen of a submitted mock runs to the end (topic cards
    included; session 72: a half-done rename crashed it)."""
    db, admin, _ = env
    from src.universe import topics
    qs = []
    for t in topics(universe):
        qs += db.get_questions(topic=t, n=1, universe=universe)
    cfg = {"n": len(qs), "sessions": 1, "session_duration_sec": 600,
           "session_type": "mock_partial", "topic_counts": {}}
    at = _run("pages/5_Exam_Simulator.py", admin, universe=universe,
              exam_active=True, exam_submitted=True, exam_questions=qs,
              exam_answers={0: "A", 1: "B"}, exam_config=cfg, exam_name="Mock test",
              exam_idx=0, exam_flagged=set(), exam_phase=1, exam_start=0.0,
              exam_session1_start=0.0, exam_session2_start=None, exam_saved=False)
    txt = _text(at)
    assert "Results by topic" in txt
