"""
WIB CFA — Main entry point.
Login → Diagnostic (first time) → Dashboard.
"""

import random
import time
import traceback as _tb

import plotly.graph_objects as go
import html as _html

import streamlit as st

st.set_page_config(
    page_title="WIB – CFA Level 1",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="auto",
)

try:
    from src.auth import get_current_user, require_auth
    from src.database import get_db
    from src.nav import render_sidebar, render_universe_selector
    from src.progress import compute_mastery_map, readiness_score, weak_topics
    from src.styles import inject_styles, metric_card, render_hero, render_page_header, render_ticker, render_question, render_explanation, option_label, style_options
    from src.universe import activate_universe, apply_pending_choice, available_universes, config as universe_config, is_official, short_topic, topics, weight_label
except Exception as _e:
    st.error(f"**Erreur d'import — {type(_e).__name__}:** `{_e}`")
    st.code(_tb.format_exc())
    st.stop()

inject_styles()


_authed = require_auth()  # before the sidebar, so a cookie-restored session shows the user menu

# ── Auth gate ─────────────────────────────────────────────────────────────────

if not _authed:
    render_sidebar()
    st.stop()

user = get_current_user()
db = get_db()

# ── Universe gate: choose a universe after login ──────────────────────────────

_allowed = available_universes()
apply_pending_choice()  # a card was clicked (callback) -> activate it now
if st.session_state.get("universe") not in _allowed:
    if len(_allowed) == 1:  # a single universe: nothing to choose
        activate_universe(_allowed[0])
if st.session_state.get("universe") not in _allowed:
    render_sidebar()
    render_universe_selector(db, user)
    st.stop()

render_sidebar()
user = get_current_user()  # diagnostic status now reflects the active universe

# Sync diagnostic completion from DB to session_state so returning users
# don't see the diagnostic again after a WebSocket reconnect
if user.get("diagnostic_done") and not st.session_state.get("diagnostic_done"):
    st.session_state["diagnostic_done"] = True
    if user.get("diagnostic_score") is not None:
        st.session_state["diagnostic_score"] = user["diagnostic_score"]


# ── Diagnostic test ───────────────────────────────────────────────────────────

def _reset_diagnostic():
    """Clear all diagnostic state from session and DB, then rerun."""
    db.clear_diagnostic_progress(user["id"])
    for k in ["diag_questions", "diag_idx", "diag_answers", "diag_start",
              "diag_reset_confirm", "diag_view_idx", "diag_answered_set", "diag_pending"]:
        st.session_state.pop(k, None)
    # Safety flag: skip DB restore even if clear_diagnostic_progress failed
    # (RLS may block deletes when using anon key without service key configured)
    st.session_state["diag_skip_restore"] = True
    st.rerun()


def _run_diagnostic():
    state = st.session_state

    if "diag_questions" not in state:
        # Skip restore if an explicit reset was just triggered
        skip = state.pop("diag_skip_restore", False)
        # Try to restore in-progress state from DB (survives server restarts)
        saved = None if skip else db.load_diagnostic_progress(user["id"])
        if saved and saved.get("diag_questions"):
            state["diag_questions"] = saved["diag_questions"]
            state["diag_idx"] = saved.get("diag_idx", 0)
            state["diag_answers"] = saved.get("diag_answers", [])
            state["diag_start"] = saved.get("diag_start", time.time())
        else:
            qs: list = []
            for topic in topics():
                pool = db.get_questions(topic=topic, n=3)
                qs.extend(pool[:3])
            random.shuffle(qs)
            state["diag_questions"] = qs
            state["diag_idx"] = 0
            state["diag_answers"] = []
            state["diag_start"] = time.time()
            db.save_diagnostic_progress(
                user["id"], 0, state["diag_questions"], [], state["diag_start"]
            )

    qs = state["diag_questions"]
    total = len(qs)

    # Free navigation state (session-only). On restore, rebuild it from the
    # answers themselves: questions may have been answered in any order.
    if "diag_answered_set" not in state:
        _done_ids = {a["question_id"] for a in state["diag_answers"]}
        state["diag_answered_set"] = {i for i, _q in enumerate(qs) if _q["id"] in _done_ids}
    if "diag_view_idx" not in state:
        # Start at first unanswered question
        answered_set = state["diag_answered_set"]
        first_unanswered = next((i for i in range(total) if i not in answered_set), total - 1)
        state["diag_view_idx"] = first_unanswered

    answered_set = state["diag_answered_set"]
    idx = state["diag_view_idx"]

    if len(answered_set) >= total:
        _finish_diagnostic(qs, state["diag_answers"])
        return

    q = qs[idx]
    is_answered = idx in answered_set

    # Look up the answer previously given for this question (if any)
    prev = next((a for a in state["diag_answers"] if a["question_id"] == q["id"]), None)

    answered_count = len(answered_set)
    st.markdown(
        f'<div class="progress-label">Question {idx + 1} / {total}'
        f'{"  ·  " + str(answered_count) + "/" + str(total) + " answered" if answered_count else ""}</div>',
        unsafe_allow_html=True,
    )
    st.progress(answered_count / total)

    topic_badge = f'<span class="topic-badge">{q["topic"]}</span>'
    diff = q.get("difficulty", "medium")
    _DIFF_FR = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
    diff_badge = f'<span class="difficulty-{diff}">{_DIFF_FR.get(diff, diff.capitalize())}</span>'
    if is_official(q):
        diff_badge = ""   # the official curriculum gives no difficulty level (same as the Quiz)
    st.markdown(f"{topic_badge} {diff_badge}", unsafe_allow_html=True)
    render_question(q["question_en"])

    st.markdown('<div class="answer-label">Choose your answer</div>', unsafe_allow_html=True)

    if is_answered and prev:
        # Read-only: show selected answer highlighted
        _states = {}
        for letter, opt_key in [("A", "option_a"), ("B", "option_b"), ("C", "option_c")]:
            is_correct_opt = letter == q["correct_answer"]
            is_selected = letter == prev["selected"]
            if is_selected and prev["correct"]:
                prefix = "✓  "
            elif is_selected and not prev["correct"]:
                prefix = "✗  "
            elif is_correct_opt and not prev["correct"]:
                prefix = "✓  "
            else:
                prefix = ""
            _states[f"d_{letter}_{idx}"] = ("correct" if is_correct_opt else
                                            "wrong" if is_selected else "neutral")
            opt_text = option_label(q[opt_key])
            st.button(f"{prefix}{letter}.  {opt_text}", key=f"d_{letter}_{idx}",
                      width="stretch", disabled=True)
        style_options(_states)
        if prev["correct"]:
            st.markdown('<div class="answer-correct">Correct!</div>', unsafe_allow_html=True)
        else:
            st.markdown(
                f'<div class="answer-wrong">Incorrect — Correct answer: <b>{q["correct_answer"]}</b></div>',
                unsafe_allow_html=True,
            )
        _parts = []
        _both = q.get("explanation_en") and q.get("explanation_fr")
        if q.get("explanation_en"):
            _parts.append(f'<b>[EN]</b>\n{q["explanation_en"]}' if _both else q["explanation_en"])
        if q.get("explanation_fr"):
            _parts.append(f'<b>[FR]</b>\n{q["explanation_fr"]}')
        if _parts:
            render_explanation(_parts)
        st.markdown("")
        next_q = next((i for i in range(total) if i not in answered_set), None)
        if next_q is not None:
            if st.button("Next question →", key="diag_next_q", type="primary", width="stretch"):
                state["diag_view_idx"] = next_q
                st.rerun()
        else:
            if st.button("See my results →", key="diag_see_results", type="primary", width="stretch"):
                st.rerun()
    else:
        diag_pending = state.setdefault("diag_pending", {})
        pending_letter = diag_pending.get(idx)

        if pending_letter:
            style_options({f"d_{pending_letter}_{idx}": "selected"})
        for letter, opt_key in [("A", "option_a"), ("B", "option_b"), ("C", "option_c")]:
            opt_text = option_label(q[opt_key])
            if st.button(f"{letter}.  {opt_text}", key=f"d_{letter}_{idx}", width="stretch"):
                diag_pending[idx] = letter
                st.rerun()

        if pending_letter:
            st.markdown("")
            if st.button("Confirm", key="diag_validate", type="primary", width="stretch"):
                correct = pending_letter == q["correct_answer"]
                state["diag_answers"].append({
                    "question_id": q["id"],
                    "topic": q["topic"],
                    "selected": pending_letter,
                    "correct": correct,
                })
                db.save_attempt(
                    user_id=user["id"],
                    question_id=q["id"],
                    selected=pending_letter,
                    is_correct=correct,
                    time_sec=0,
                    session_type="diagnostic",
                )
                answered_set.add(idx)
                state["diag_answered_set"] = answered_set
                state["diag_idx"] = len(state["diag_answers"])
                db.save_diagnostic_progress(
                    user["id"], state["diag_idx"],
                    state["diag_questions"], state["diag_answers"],
                    state["diag_start"],
                )
                diag_pending.pop(idx, None)
                # Stay on current question — user will see feedback then click Next
                st.rerun()

    # Navigation bar
    st.markdown('<div class="nav-row">', unsafe_allow_html=True)
    dnav1, _dmid, dnav3 = st.columns([1, 4, 1])
    with dnav1:
        if st.button("← Prev", disabled=(idx == 0), width="stretch", key="dnav_prev"):
            state["diag_view_idx"] -= 1
            st.rerun()
    with dnav3:
        if not is_answered:  # once answered, the primary "Next question →" does it
            if st.button("Skip →", disabled=(idx >= total - 1), width="stretch", key="dnav_next"):
                state["diag_view_idx"] += 1
                st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

    # ── Reset section ──────────────────────────────────────────────────────
    st.markdown("---")
    if state.get("diag_reset_confirm"):
        st.warning("Are you sure you want to restart from the beginning? All progress will be lost.")
        rc1, rc2 = st.columns(2)
        if rc1.button("Cancel", key="diag_reset_cancel", width="stretch"):
            state.pop("diag_reset_confirm", None)
            st.rerun()
        if rc2.button("Restart", key="diag_reset_yes", type="primary", width="stretch"):
            _reset_diagnostic()
    else:
        if st.button("↺ Restart from the beginning", key="diag_reset_btn"):
            state["diag_reset_confirm"] = True
            st.rerun()


def _finish_diagnostic(qs, answers):
    duration = int(time.time() - st.session_state.get("diag_start", time.time()))
    correct = sum(1 for a in answers if a["correct"])
    total = len(answers) or 1
    score = round(correct / total * 100, 1)

    # Per-topic breakdown
    topic_results: dict = {}
    for a in answers:
        t = a["topic"]
        if t not in topic_results:
            topic_results[t] = {"correct": 0, "total": 0}
        topic_results[t]["total"] += 1
        if a["correct"]:
            topic_results[t]["correct"] += 1

    domain_scores = {t: round(v["correct"] / v["total"] * 100, 1)
                     for t, v in topic_results.items() if v["total"]}

    # Save session + progress
    db.save_session(
        user_id=user["id"],
        session_type="diagnostic",
        topic="All",
        total=total,
        correct=correct,
        duration_sec=duration,
        domain_scores=domain_scores,
    )
    for t, v in topic_results.items():
        db.update_progress(user["id"], t, v["correct"], v["total"])

    db.set_diagnostic_result(user["id"], score)
    st.session_state["diagnostic_done"] = True
    st.session_state["diagnostic_score"] = score

    # Clean up diagnostic state (session + DB)
    db.clear_diagnostic_progress(user["id"])
    for k in ["diag_questions", "diag_idx", "diag_answers", "diag_start",
              "diag_reset_confirm", "diag_view_idx", "diag_answered_set", "diag_pending"]:
        st.session_state.pop(k, None)

    # Keep the results on screen across reruns until the user moves on: the
    # diagnostic is now marked done, so without this the next click (even
    # "Start training") reran into the dashboard and the click was lost.
    st.session_state["diag_result_view"] = {"score": score, "domain_scores": domain_scores}
    _render_diag_results()


def _render_diag_results():
    res = st.session_state["diag_result_view"]
    score, domain_scores = res["score"], res["domain_scores"]
    banner_cls = "pass-banner" if score >= 60 else "fail-banner"
    label = "Good starting point!" if score >= 60 else "Room for improvement!"
    st.markdown(
        f'<div class="{banner_cls}">{score:.1f}% — {label}</div>',
        unsafe_allow_html=True,
    )
    st.markdown("---")
    st.subheader("Results by topic")
    for t in topics():
        pct = domain_scores.get(t, 0)
        st.markdown(f"**{t}**")
        st.progress(pct / 100, text=f"{pct:.0f}%")

    # Identify weak topics (< 50%) to guide next steps
    weak_list = sorted(
        [(t, domain_scores.get(t, 0)) for t in topics() if domain_scores.get(t, 0) < 50],
        key=lambda x: x[1]
    )
    if weak_list:
        # inside an HTML block Markdown is not parsed: bold with <b>, text escaped
        weak_names = ", ".join(f"<b>{_html.escape(t)}</b> ({pct:.0f}%)" for t, pct in weak_list[:3])
        st.markdown(
            f'<div style="background:rgba(201,168,76,0.08);border-left:3px solid #C9A84C;'
            f'border-radius:6px;padding:0.9rem 1.1rem;margin:1rem 0;">'
            f'<div style="font-size:0.78rem;font-weight:600;color:#C9A84C;letter-spacing:0.06em;'
            f'text-transform:uppercase;margin-bottom:0.4rem;">Recommended focus areas</div>'
            f'<div style="font-size:0.92rem;color:var(--navy-800);">Your weakest topics: {weak_names}. '
            f'The adaptive quiz will automatically prioritize these areas in every session.</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    _b1, _b2 = st.columns(2)
    if _b1.button("Go to my dashboard", width="stretch", key="diag_to_dashboard"):
        st.session_state.pop("diag_result_view", None)
        st.rerun()
    if _b2.button("Start training →", width="stretch", type="primary", key="diag_start_training"):
        st.session_state.pop("diag_result_view", None)
        st.switch_page("pages/2_Quiz.py")


if db.count_questions() == 0:
    render_page_header("Home", universe_config()["label"])
    st.info(
        "The question bank of this universe is being built. "
        "Quiz, diagnostic, flashcards and exam simulator will open as soon as it is imported and validated."
    )
    st.stop()

_missing_topics = [] if st.session_state.get("diagnostic_done") else db.topics_without_questions()
if not st.session_state.get("diagnostic_done") and _missing_topics:
    # Partial bank (import in progress): a diagnostic on a subset of topics would give a
    # misleading baseline, so it waits until every topic has questions.
    _n_topics = len(topics())
    st.info(
        f"The initial diagnostic opens once all {_n_topics} topics are imported "
        f"({_n_topics - len(_missing_topics)}/{_n_topics} available so far). "
        f"Quiz and flashcards already work on the imported topics."
    )

if not st.session_state.get("diagnostic_done") and not _missing_topics:
    render_page_header(
        "Initial Diagnostic",
        "30 questions · 3 per topic · ~20 minutes",
        help_text="""
**Initial Diagnostic**

A one-time 30-question baseline assessment — 3 questions per CFA topic.

**How it works:**
- Select your answer → click **Confirm** to validate
- Immediate feedback (correct/incorrect) + explanation shown
- Click **Next question →** to advance
- Navigate freely with ← Prev / Next → at the bottom
- Your progress is saved — you can close and resume anytime

**After completion:**
- Per-topic score breakdown
- Your 3 weakest topics are highlighted
- The adaptive quiz is immediately calibrated to your level

You only take this once. It cannot be redone (unless you restart from the beginning).
""",
    )
    _run_diagnostic()
    st.stop()


# Diagnostic just finished: its results stay up until the user chooses where to go.
if st.session_state.get("diag_result_view"):
    render_page_header("Initial Diagnostic", "Your baseline")
    _render_diag_results()
    st.stop()

# ── Dashboard ─────────────────────────────────────────────────────────────────

render_ticker()
render_hero(f"Welcome, {user['first_name']}! · {universe_config()['label']}")

_help_col, _btn_col = st.columns([20, 1])
with _btn_col:
    st.markdown('<div class="wib-help-wrap">', unsafe_allow_html=True)
    with st.popover("?"):
        st.markdown("""
**Your CFA Dashboard**

Your personal preparation hub — everything adapts to your progress.

- **Readiness score**: weighted average across all 10 topics (target: 70%+)
- **Global accuracy**: your overall correct answer rate
- **Mastered topics**: number of topics at or above 70% mastery
- **Mastery radar**: visual overview of all 10 CFA topics
- **Priority weak areas**: topics below 50% mastery — ranked by urgency
- **Topic progress bars**: per-topic score with official CFA exam weight

**30-day program**: suggested study calendar from diagnostic to full mock exams

**Quick actions** at the bottom link directly to each module.

> Tip: complete the Initial Diagnostic first if you haven't — it calibrates the adaptive quiz to your actual level.
""")
    st.markdown('</div>', unsafe_allow_html=True)

from datetime import date as _date, timedelta as _timedelta

progress_rows = db.get_progress(user["id"])
mastery = compute_mastery_map(progress_rows)
readiness = readiness_score(mastery)
sessions = db.get_sessions(user["id"])
exam_date_str = db.load_exam_date_pref(user["id"])

# ── KPI row ───────────────────────────────────────────────────────────────────

k1, k2, k3, k4, k5 = st.columns(5)
total_attempts = sum(r.get("total_attempted", 0) for r in progress_rows)
total_correct = sum(r.get("total_correct", 0) for r in progress_rows)
overall_acc = round(total_correct / total_attempts * 100, 1) if total_attempts else 0
mastered_count = sum(1 for v in mastery.values() if v >= 70)
_diag_score = st.session_state.get("diagnostic_score")
diag_display = f"{_diag_score:.0f}%" if _diag_score is not None else "—"

k1.markdown(metric_card(f"{readiness:.0f}%", "Readiness score"), unsafe_allow_html=True)
k2.markdown(metric_card(f"{overall_acc:.0f}%", "Global accuracy"), unsafe_allow_html=True)
k3.markdown(metric_card(f"{mastered_count}/10", "Mastered topics"), unsafe_allow_html=True)
k4.markdown(metric_card(str(len(sessions)), "Completed sessions"), unsafe_allow_html=True)
k5.markdown(metric_card(diag_display, "Diagnostic score"), unsafe_allow_html=True)

# ── Context bar: streak · last session · exam countdown ──────────────────────

def _compute_streak(sess_list: list) -> int:
    if not sess_list:
        return 0
    sess_dates = set()
    for s in sess_list:
        d = (s.get("completed_at") or "")[:10]
        if d:
            sess_dates.add(d)
    today = str(_date.today())
    yesterday = str(_date.today() - _timedelta(days=1))
    if today not in sess_dates and yesterday not in sess_dates:
        return 0
    streak = 0
    check = _date.today()
    while str(check) in sess_dates:
        streak += 1
        check -= _timedelta(days=1)
    return streak

_streak = _compute_streak(sessions)
_last = sessions[0] if sessions else None
_ctx_parts = []

if _streak > 0:
    _flame = "🔥"
    _ctx_parts.append(
        f'<span style="font-weight:700;color:#C9A84C;">{_flame} {_streak} day{"s" if _streak > 1 else ""} streak</span>'
    )

if _last:
    _l_date = (_last.get("completed_at") or "")[:10]
    _l_score = _last.get("score_pct", 0)
    _L_LABELS = {"quiz": "Quiz", "diagnostic": "Diagnostic", "flashcard": "Flashcards",
                 "mock_partial": "Partial exam", "mock_full": "Full exam"}
    _l_type = _L_LABELS.get(_last.get("session_type", ""), "Session")
    if _l_date:
        _days_ago = (_date.today() - _date.fromisoformat(_l_date)).days
        _when = "today" if _days_ago == 0 else ("yesterday" if _days_ago == 1 else f"{_days_ago}d ago")
    else:
        _when = ""
    _sc = "#1B7F4F" if _l_score >= 70 else ("#C9A84C" if _l_score >= 50 else "#B52B2B")
    _ctx_parts.append(
        f'Last session: <span style="color:rgba(11,37,69,0.6);">{_when}</span>'
        f' · {_l_type}'
        f' · <span style="color:{_sc};font-weight:700;">{_l_score:.0f}%</span>'
    )

if exam_date_str:
    try:
        _exam_dt = _date.fromisoformat(exam_date_str)
        _dl = (_exam_dt - _date.today()).days
        if _dl > 0:
            _uc = "#B52B2B" if _dl < 14 else ("#C9A84C" if _dl < 45 else "#1B7F4F")
            _ctx_parts.append(
                f'<span style="font-weight:700;color:{_uc};">📅 J−{_dl}</span>'
                f'<span style="color:rgba(11,37,69,0.6);"> until exam</span>'
            )
        elif _dl == 0:
            _ctx_parts.append('<span style="font-weight:700;color:#B52B2B;">📅 Exam day!</span>')
    except Exception:
        pass

_SEP = '<span style="color:rgba(11,37,69,0.18);margin:0 0.75rem;">|</span>'

_ctx_col, _date_col = st.columns([8, 1])
with _ctx_col:
    if _ctx_parts:
        st.markdown(
            f'<div style="background:var(--navy-50);border:1px solid rgba(12,29,58,0.08);'
            f'border-radius:8px;padding:0.5rem 1rem;font-size:0.87rem;margin-top:0.4rem;">'
            f'{_SEP.join(_ctx_parts)}'
            f'</div>',
            unsafe_allow_html=True,
        )
with _date_col:
    with st.popover("📅", width="stretch"):
        st.markdown("**Exam date**")
        _default_dt = (
            _date.fromisoformat(exam_date_str)
            if exam_date_str else (_date.today() + _timedelta(days=90))
        )
        _new_dt = st.date_input(
            "Target date",
            value=_default_dt,
            min_value=_date.today(),
            max_value=_date.today() + _timedelta(days=730),
            label_visibility="collapsed",
        )
        _dc1, _dc2 = st.columns(2)
        if _dc1.button("Save", type="primary", width="stretch", key="save_exam_date"):
            db.save_exam_date_pref(user["id"], str(_new_dt))
            st.rerun()
        if _dc2.button("Clear", width="stretch", key="clear_exam_date",
                       disabled=not bool(exam_date_str)):
            db.save_exam_date_pref(user["id"], "")
            st.rerun()

st.markdown("---")

# ── Two-column layout: radar + weak areas ────────────────────────────────────

col_left, col_right = st.columns([3, 2])

with col_left:
    st.markdown('<div class="section-header">Mastery by topic</div>', unsafe_allow_html=True)
    radar_topics = list(mastery.keys())  # not "topics": that name is the imported function
    values = [mastery[t] for t in radar_topics]
    short = [short_topic(t) for t in radar_topics]

    fig = go.Figure(go.Scatterpolar(
        r=values + [values[0]],
        theta=short + [short[0]],
        fill="toself",
        line_color="#C9A84C",
        fillcolor="rgba(201,168,76,0.25)",
    ))
    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 100], tickfont_size=9, gridcolor="#ddd"),
            angularaxis=dict(tickfont_size=11),
            bgcolor="#F8F9FB",
        ),
        paper_bgcolor="#F8F9FB",
        margin=dict(l=40, r=40, t=20, b=20),
        height=360,
    )
    st.plotly_chart(fig, width="stretch")

with col_right:
    st.markdown('<div class="section-header">Priority weak areas</div>', unsafe_allow_html=True)
    weak = weak_topics(mastery, threshold=50)
    medium = weak_topics(mastery, threshold=70)
    if weak:
        for t in weak[:5]:
            pct = mastery[t]
            st.markdown(
                f'<div class="wib-card"><b>{t}</b><br>'
                f'<span style="color:#B52B2B;font-size:1.1rem;font-weight:700;">{pct:.0f}%</span>'
                f' — High priority</div>',
                unsafe_allow_html=True,
            )
    else:
        medium_only = [t for t in medium if t not in weak]
        if medium_only:
            for t in medium_only[:5]:
                pct = mastery[t]
                st.markdown(
                    f'<div class="wib-card"><b>{t}</b><br>'
                    f'<span style="color:#856404;font-size:1.1rem;font-weight:700;">{pct:.0f}%</span>'
                    f' — Needs work</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.success("Excellent! All topics are above 50%.")

st.markdown("---")

# ── Topic mastery bars ────────────────────────────────────────────────────────

st.markdown('<div class="section-header">Detailed progress</div>', unsafe_allow_html=True)

col_a, col_b = st.columns(2)
for i, topic in enumerate(topics()):
    pct = mastery[topic]
    col = col_a if i % 2 == 0 else col_b
    with col:
        label = f"{topic} ({weight_label(topic)})"
        color = "#1B7F4F" if pct >= 70 else ("#C9A84C" if pct >= 50 else "#B52B2B")
        st.markdown(
            f'<div style="margin-bottom:0.3rem;"><b>{label}</b> '
            f'<span style="color:{color};font-weight:700;">{pct:.0f}%</span></div>',
            unsafe_allow_html=True,
        )
        st.progress(pct / 100)

st.markdown("---")

# ── 30-day study plan ─────────────────────────────────────────────────────────

st.markdown('<div class="section-header">30-day program</div>', unsafe_allow_html=True)

plan = universe_config()["study_plan"]
p1, p2, p3, p4 = st.columns(4)
for col, (week, desc) in zip([p1, p2, p3, p4], plan):
    col.markdown(
        f'<div class="wib-card"><b style="color:#C9A84C;">{week}</b><br>'
        f'<span style="font-size:0.88rem;">{desc}</span></div>',
        unsafe_allow_html=True,
    )

# ── Quick-action buttons ──────────────────────────────────────────────────────

st.markdown("---")
qa1, qa2, qa3, qa4 = st.columns(4)
qa1.page_link("pages/2_Quiz.py", label="Start Quiz", icon="🎯")
qa2.page_link("pages/3_Flashcards.py", label="Review Flashcards", icon="🃏")
qa3.page_link("pages/5_Exam_Simulator.py", label="Simulate exam", icon="⏱️")
qa4.page_link("pages/4_Progress.py", label="View progress", icon="📈")
