"""
WIB CFA — Quiz page.
Topic selection, difficulty filter, immediate bilingual feedback, saves attempts.
Free navigation between questions — answer in any order.
"""

import time

import streamlit as st

from src.adaptive import get_weighted_questions
from src.auth import get_current_user, require_auth
from src.database import get_db
from src.nav import render_sidebar
from src.universe import current_universe, is_official, require_universe, source_options, topics
from src.styles import inject_styles, render_page_header, render_question, render_explanation, question_first_line, option_label, style_options

st.set_page_config(page_title="Quiz — WIB CFA", page_icon="🎯", layout="wide", initial_sidebar_state="auto")
inject_styles()

_authed = require_auth()  # before the sidebar, so a cookie-restored session shows the user menu
if not _authed:
    render_sidebar()
    st.stop()

require_universe()  # restores the last universe after a server restart


@st.cache_data(ttl=600, show_spinner=False)
def _module_labels(topic: str) -> dict:
    """LM number -> 'LMn · title' for a 2027 topic (from the study modules)."""
    return {m["lm"]: f"LM{m['lm']} · {m['title']}"
            for m in get_db().get_study_items(topic, "module", universe="2027")}
render_sidebar()

user = get_current_user()
db = get_db()

render_page_header(
    "Quiz",
    f"Adaptive practice — {db.count_questions():,} questions",
    help_text="""
**Adaptive Quiz**

**Modes:**
- **All (Adaptive)**: questions weighted by your weakest topics — areas below 50% mastery appear up to 5× more often; previously wrong questions get an extra 2× boost
- **Specific topic**: drill one subject at a chosen difficulty level (Easy / Medium / Hard)

**Timer** (optional): global countdown at 90 s per question — time runs out → quiz auto-submits.

**Flow per question:**
1. Select an answer option
2. Click **Confirm** to validate
3. Read the feedback and explanation
4. Click **Next question →** to advance

**Navigation grid**: jump to any question directly. Answered questions show ✓.

**Finish early**: click **Finish quiz** at the bottom. Unanswered questions count as wrong in the score, as in the exam.

Results and progress are saved automatically after each session.
""",
)

# ── Quiz configuration ────────────────────────────────────────────────────────

if db.count_questions() == 0:
    st.info("The question bank of this universe is being built. "
            "This page opens as soon as it is imported and validated.")
    st.stop()

state = st.session_state

if "quiz_active" not in state:
    state["quiz_active"] = False

# ── Restore in-progress quiz (once per page load) ────────────────────────────
if not state.get("quiz_active") and not state.get("_quiz_restore_checked"):
    state["_quiz_restore_checked"] = True
    _saved = db.load_quiz_progress(user["id"])
    if _saved and _saved.get("quiz_questions"):
        state["_quiz_restore_candidate"] = _saved

if not state["quiz_active"]:
    st.markdown('<div class="section-header">Quiz configuration</div>', unsafe_allow_html=True)

    # ── Resume banner ─────────────────────────────────────────────────────
    if state.get("_quiz_restore_candidate"):
        _cand = state["_quiz_restore_candidate"]
        _c_total = len(_cand["quiz_questions"])
        _c_ans = len(_cand.get("quiz_answers", {}))
        _c_topic = _cand.get("quiz_topic", "All (Adaptive)")
        st.markdown(
            f'<div style="background:rgba(201,168,76,0.10);border:1px solid rgba(201,168,76,0.35);'
            f'border-left:4px solid #C9A84C;border-radius:8px;padding:0.9rem 1.2rem;margin-bottom:1rem;">'
            f'<b style="color:#0B2545;">Unfinished quiz</b>'
            f'<span style="color:rgba(11,37,69,0.65);font-size:0.88rem;"> — '
            f'{_c_ans}/{_c_total} answered · {_c_topic}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        _rb1, _rb2 = st.columns(2)
        if _rb1.button("Resume →", type="primary", width="stretch", key="quiz_resume"):
            _ans_r = {int(k): v for k, v in _cand.get("quiz_answers", {}).items()}
            state.update({
                "quiz_active": True,
                "quiz_questions": _cand["quiz_questions"],
                "quiz_idx": _cand.get("quiz_idx", len(_ans_r)),
                "quiz_answers": _ans_r,
                "quiz_q_starts": {int(k): time.time() for k in _ans_r},
                "quiz_pending": {},
                "quiz_start": _cand.get("quiz_start", time.time()),
                "quiz_use_timer": _cand.get("quiz_use_timer", False),
                "quiz_total_duration": 0,
                "quiz_topic": _cand.get("quiz_topic", "All (Adaptive)"),
            })
            state.pop("_quiz_restore_candidate", None)
            state.pop("_quiz_restore_checked", None)
            st.rerun()
        if _rb2.button("Start new quiz", width="stretch", key="quiz_discard"):
            db.clear_quiz_progress(user["id"])
            state.pop("_quiz_restore_candidate", None)
            state.pop("_quiz_restore_checked", None)
            st.rerun()
        st.markdown("---")

    topic_options = ["All (Adaptive)"] + topics()
    _preselect = state.pop("quiz_preselect_topic", None)
    _default_idx = topic_options.index(_preselect) if _preselect in topic_options else 0

    col1, col2, col3 = st.columns(3)
    with col1:
        topic_choice = st.selectbox("Topic", topic_options, index=_default_idx)
    _DIFF_LABELS = {"All": None, "Easy": "easy", "Medium": "medium", "Hard": "hard"}
    with col2:
        if topic_choice == "All (Adaptive)":
            difficulty = None
            st.caption("Adaptive mode — all difficulties, weak topics prioritized")
        else:
            _diff_label = st.selectbox("Difficulty", list(_DIFF_LABELS.keys()))
            difficulty = _DIFF_LABELS[_diff_label]
    with col3:
        n_questions = st.selectbox("Number of questions", [10, 20, 30], index=1)

    # 2027: a topic can be narrowed to one learning module (LM)
    module_no = None
    _pre_lm = state.pop("quiz_preselect_lm", None)
    if topic_choice != "All (Adaptive)" and current_universe() == "2027":
        _mods = _module_labels(topic_choice)
        if _mods:
            _lm_opts = [0] + list(_mods)  # 0 = all modules (a None option reads as "no selection")
            if _pre_lm in _mods:  # coming from a study note: open on its module
                state[f"quiz_lm_{topic_choice}"] = _pre_lm
            module_no = st.selectbox(
                "Learning module", _lm_opts,
                format_func=lambda x: "All modules" if x == 0 else _mods[x],
                key=f"quiz_lm_{topic_choice}") or None

    source_group = None
    if source_options():
        _src_labels = {label: key for key, label in source_options()}
        _src_choice = st.radio("Questions", list(_src_labels), horizontal=True, key="quiz_source_choice")
        source_group = _src_labels[_src_choice]

    use_timer = st.checkbox("Global timer (1 min 30 s / question)", value=False)

    if st.button("Start quiz", width="stretch", type="primary"):
        topic = None if topic_choice == "All (Adaptive)" else topic_choice

        with st.spinner("Picking your questions…"):
            if topic_choice == "All (Adaptive)":
                questions = get_weighted_questions(user["id"], topic=None, n=n_questions, db=db,
                                                   source_group=source_group)
            else:
                questions = db.get_questions(topic=topic, difficulty=difficulty, n=n_questions,
                                             source_group=source_group, module_no=module_no)

        if not questions:
            st.error("No questions found with these filters.")
        else:
            state["quiz_active"] = True
            state["quiz_questions"] = questions
            state["quiz_idx"] = 0
            state["quiz_answers"] = {}
            state["quiz_q_starts"] = {}
            state["quiz_start"] = time.time()
            state["quiz_use_timer"] = use_timer
            state["quiz_total_duration"] = len(questions) * 90 if use_timer else 0
            state["quiz_topic"] = topic_choice if topic_choice != "All (Adaptive)" else "All (Adaptive)"
            st.rerun()
    st.stop()

# ── Active quiz ───────────────────────────────────────────────────────────────

questions = state["quiz_questions"]
idx = state["quiz_idx"]
total = len(questions)
answers = state.setdefault("quiz_answers", {})
q_starts = state.setdefault("quiz_q_starts", {})
pending = state.setdefault("quiz_pending", {})

# Track first view time for this question
if 0 <= idx < total and idx not in q_starts:
    q_starts[idx] = time.time()

answered_count = len(answers)

# ── Results screen ────────────────────────────────────────────────────────────

if idx >= total:
    results = []
    for i, q in enumerate(questions):
        ans = answers.get(i)
        if ans:
            results.append({
                "question_id": questions[i]["id"],
                "question": questions[i]["question_en"],
                "topic": questions[i]["topic"],
                "selected": ans["selected"],
                "correct_answer": questions[i]["correct_answer"],
                "correct": ans["correct"],
                "explanation_en": questions[i].get("explanation_en", ""),
                "explanation_fr": questions[i].get("explanation_fr", ""),
            })

    total_answered = len(results)
    correct_count = sum(1 for r in results if r["correct"])
    # Scored on every question of the quiz, as in the exam: an unanswered
    # question counts as wrong (2 right out of 10 is 20%, not 100%).
    score_pct = round(correct_count / total * 100, 1) if total else 0
    skipped = total - total_answered
    duration = int(time.time() - state["quiz_start"])

    if score_pct >= 70:
        st.markdown(f'<div class="pass-banner">Score: {score_pct:.0f}% — Passed!</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="fail-banner">Score: {score_pct:.0f}% — Needs work</div>', unsafe_allow_html=True)

    _h, _rem = divmod(duration, 3600)
    _m, _s = divmod(_rem, 60)
    _dur_str = f"{_h}h {_m:02d}m {_s:02d}s" if _h else f"{_m}m {_s:02d}s"
    skip_note = f" · {skipped} not answered (counted as wrong)" if skipped else ""
    st.markdown(f"**{correct_count} / {total}** correct · {_dur_str}{skip_note}")
    st.markdown("---")

    # Build per-topic stats
    topic_results: dict = {}
    for r in results:
        t = r["topic"]
        topic_results.setdefault(t, {"correct": 0, "total": 0})
        topic_results[t]["total"] += 1
        if r["correct"]:
            topic_results[t]["correct"] += 1

    # Save once only
    if not state.get("quiz_saved") and total_answered > 0:
        domain_scores = {t: round(v["correct"] / v["total"] * 100, 1) for t, v in topic_results.items()}
        db.save_session(
            user_id=user["id"],
            session_type="quiz",
            topic=state.get("quiz_topic", "All"),
            total=total_answered,
            correct=correct_count,
            duration_sec=duration,
            domain_scores=domain_scores,
        )
        for t, v in topic_results.items():
            db.update_progress(user["id"], t, v["correct"], v["total"])
        db.clear_quiz_progress(user["id"])
        state["quiz_saved"] = True

    st.subheader("Results by topic")
    for t, v in topic_results.items():
        pct = round(v["correct"] / v["total"] * 100)
        color = "#1B7F4F" if pct >= 70 else ("#856404" if pct >= 50 else "#B52B2B")
        st.markdown(f'<b>{t}</b> — <span style="color:{color};font-weight:700;">{pct}%</span>', unsafe_allow_html=True)
        st.progress(pct / 100)

    with st.expander("Review all questions", expanded=True):
        _show_all_expls = st.checkbox("Show explanations for correct answers too", value=False)
        for i, r in enumerate(results):
            icon = "✓" if r["correct"] else "✗"
            cls = "answer-correct" if r["correct"] else "answer-wrong"
            preview = question_first_line(r["question"])
            selected = r["selected"]
            correct_ans = r["correct_answer"]
            st.markdown(
                f'<div class="{cls}">{icon} Q{i+1}. {preview}'
                + (f' — <b>Your answer: {selected}</b> · Correct: <b>{correct_ans}</b>' if not r["correct"] else "")
                + '</div>',
                unsafe_allow_html=True,
            )
            if not r["correct"] or _show_all_expls:
                expl_parts = []
                _has_both = r.get("explanation_en") and r.get("explanation_fr")
                if r.get("explanation_en"):
                    expl_parts.append(f'<b>[EN]</b>\n{r["explanation_en"]}' if _has_both else r["explanation_en"])
                if r.get("explanation_fr"):
                    expl_parts.append(f'<b>[FR]</b>\n{r["explanation_fr"]}')
                render_explanation(expl_parts)

    col1, col2, col3 = st.columns(3)
    if col1.button("Restart", width="stretch"):
        state["quiz_idx"] = 0
        state["quiz_answers"] = {}
        state["quiz_q_starts"] = {0: time.time()}
        state["quiz_start"] = time.time()
        state.pop("quiz_saved", None)
        state.pop("quiz_pending", None)
        st.rerun()
    if col2.button("New quiz", width="stretch", type="primary"):
        db.clear_quiz_progress(user["id"])
        for k in ["quiz_active", "quiz_questions", "quiz_idx", "quiz_answers",
                  "quiz_q_starts", "quiz_start", "quiz_use_timer", "quiz_topic",
                  "quiz_saved", "quiz_pending", "_quiz_restore_checked",
                  "_quiz_restore_candidate"]:
            state.pop(k, None)
        st.rerun()
    if col3.button("View progress", width="stretch"):
        st.switch_page("pages/4_Progress.py")
    st.stop()

# ── Current question ──────────────────────────────────────────────────────────

q = questions[idx]
current = answers.get(idx)   # None or {"selected": letter, "correct": bool}
answered = current is not None

# ── Timer bar — toujours visible (temps écoulé, ou décompte si activé) ─────────
@st.fragment(run_every=1)
def _quiz_timer():
    _use_countdown = st.session_state.get("quiz_use_timer", False)
    _start = st.session_state.get("quiz_start", time.time())
    _elapsed = int(time.time() - _start)
    _total_dur = st.session_state.get("quiz_total_duration", 0)
    _topic = st.session_state.get("quiz_topic", "All (Adaptive)")
    _q_total = len(st.session_state.get("quiz_questions", []))
    _ans_count = len(st.session_state.get("quiz_answers", {}))

    if _use_countdown and _total_dur > 0:
        _remaining = max(0, _total_dur - _elapsed)
        _color = "#B52B2B" if _remaining < 60 else ("#C9A84C" if _remaining < 300 else "#FFFFFF")
        _m, _s = divmod(int(_remaining), 60)
        _time_str = f"⏱ {_m:02d}:{_s:02d} remaining"
        if _remaining == 0:
            st.session_state["quiz_idx"] = _q_total
            st.rerun()
    else:
        _color = "#C9A84C"
        _m, _s = divmod(_elapsed, 60)
        _time_str = f"⏱ {_m:02d}:{_s:02d}"

    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;'
        f'background:#0B2545;padding:0.5rem 1.2rem;border-radius:8px;margin-bottom:1rem;">'
        f'<span style="color:#C9A84C;font-weight:700;">'
        f'Quiz{(" — " + _topic) if _topic not in ("All (Adaptive)",) else ""}</span>'
        f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:1.15rem;'
        f'letter-spacing:0.04em;color:{_color};font-weight:700;">'
        f'{_time_str}</span>'
        f'<span style="color:rgba(255,255,255,0.7);">{_ans_count} / {_q_total} answered</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

_quiz_timer()

# Progress
st.markdown(
    f'<div class="progress-label">Question {idx + 1} / {total}'
    f'{"  ·  " + str(answered_count) + " answered" if answered_count else ""}</div>',
    unsafe_allow_html=True,
)
st.progress(answered_count / total if total else 0)

# Badges
topic_badge = f'<span class="topic-badge">{q["topic"]}</span>'
diff = q.get("difficulty", "medium")
_DIFF_FR = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
diff_badge = f'<span class="difficulty-{diff}">{_DIFF_FR.get(diff, diff.capitalize())}</span>'
if is_official(q):
    diff_badge = ""   # the official curriculum gives no difficulty level
source = q.get("source", "")
src_badge = (
    f'<span style="background:var(--navy-100);color:var(--navy-700);border:1px solid '
    f'rgba(12,29,58,0.12);border-radius:3px;padding:2px 8px;font-size:0.70rem;'
    f'font-weight:700;letter-spacing:0.04em;margin-left:4px;">{source}</span>'
) if source else ""
st.markdown(f"{topic_badge} {diff_badge}{src_badge}", unsafe_allow_html=True)

render_question(q["question_en"])

# ── Answer buttons — deux étapes : sélection → validation ────────────────────
st.markdown('<div class="answer-label">Select your answer</div>', unsafe_allow_html=True)

pending_letter = pending.get(idx)

if not answered:
    if pending_letter:
        style_options({f"q_{idx}_{pending_letter}": "selected"})
    for letter, option in [("A", q["option_a"]), ("B", q["option_b"]), ("C", q["option_c"])]:
        if st.button(f"{letter}.  {option_label(option)}", key=f"q_{idx}_{letter}", width="stretch"):
            pending[idx] = letter
            st.rerun()
    if pending_letter:
        st.markdown("")
        if st.button("Confirm", key="quiz_validate", type="primary", width="stretch"):
            correct = pending_letter == q["correct_answer"]
            time_sec = int(time.time() - q_starts.get(idx, time.time()))
            db.save_attempt(
                user_id=user["id"],
                question_id=q["id"],
                selected=pending_letter,
                is_correct=correct,
                time_sec=time_sec,
                session_type="quiz",
            )
            state["quiz_answers"][idx] = {"selected": pending_letter, "correct": correct}
            pending.pop(idx, None)
            db.save_quiz_progress(
                user_id=user["id"],
                quiz_idx=idx,
                question_ids=[q["id"] for q in questions],
                quiz_answers={str(k): v for k, v in state["quiz_answers"].items()},
                quiz_start=state["quiz_start"],
                quiz_topic=state.get("quiz_topic", "All (Adaptive)"),
                quiz_use_timer=state.get("quiz_use_timer", False),
            )
            st.rerun()
else:
    _states = {}
    for letter, option in [("A", q["option_a"]), ("B", q["option_b"]), ("C", q["option_c"])]:
        is_selected = current["selected"] == letter
        is_correct_ans = letter == q["correct_answer"]
        if is_selected and not is_correct_ans:
            prefix = "✗  "
            _states[f"q_{idx}_{letter}"] = "wrong"
        elif is_correct_ans:
            prefix = "✓  "
            _states[f"q_{idx}_{letter}"] = "correct"
        else:
            prefix = ""
            _states[f"q_{idx}_{letter}"] = "neutral"
        st.button(f"{prefix}{letter}.  {option_label(option)}", key=f"q_{idx}_{letter}",
                  width="stretch", disabled=True)
    style_options(_states)

# ── Feedback ──────────────────────────────────────────────────────────────────
if answered:
    if current["correct"]:
        st.markdown('<div class="answer-correct">Correct!</div>', unsafe_allow_html=True)
    else:
        st.markdown(
            f'<div class="answer-wrong">Incorrect — Correct answer: <b>{q["correct_answer"]}</b></div>',
            unsafe_allow_html=True,
        )
    expl_parts = []
    _has_both = q.get("explanation_en") and q.get("explanation_fr")
    if q.get("explanation_en"):
        expl_parts.append(f'<b>[EN]</b>\n{q["explanation_en"]}' if _has_both else q["explanation_en"])
    if q.get("explanation_fr"):
        expl_parts.append(f'<b>[FR]</b>\n{q["explanation_fr"]}')
    render_explanation(expl_parts)
    st.markdown("")
    _next_label_inline = "View results →" if idx == total - 1 else "Next question →"
    if st.button(_next_label_inline, key="qnav_next_inline", type="primary", width="stretch"):
        state["quiz_idx"] += 1
        st.rerun()

# ── Navigation bar ────────────────────────────────────────────────────────────
nav1, _nav_mid, nav3 = st.columns([1, 4, 1])
with nav1:
    if st.button("← Prev", disabled=(idx == 0), width="stretch", key="qnav_prev"):
        state["quiz_idx"] -= 1
        st.rerun()
with nav3:
    if not answered:  # once answered, the primary "Next question →" above does it
        next_label = "Skip to results →" if idx == total - 1 else "Skip →"
        if st.button(next_label, width="stretch", key="qnav_next"):
            state["quiz_idx"] += 1
            st.rerun()

# ── Question grid navigator ──────────────────────────────────────────────────
with st.expander("Navigate questions", expanded=True):
    _gcols = st.columns(5)
    for _gi in range(total):
        _gc = _gcols[_gi % 5]
        _ga = answers.get(_gi)
        _is_current = (_gi == idx)
        _label = f"{'✓' if _ga else ''}{_gi+1}"
        _btn_type = "primary" if _is_current else "secondary"
        if _gc.button(_label, key=f"qnav_grid_{_gi}", type=_btn_type,
                      help=f"Q{_gi+1}: {'Answered' if _ga else 'Not answered'}"):
            state["quiz_idx"] = _gi
            st.rerun()

# ── Bottom actions ────────────────────────────────────────────────────────────
st.markdown("---")
_tcol, _rcol = st.columns([3, 1])
with _tcol:
    if answered_count > 0:
        all_done = answered_count == total
        if st.button(
            "Finish quiz" if all_done else f"Finish quiz ({answered_count}/{total} answered)",
            width="stretch",
            type="primary" if all_done else "secondary",
        ):
            state["quiz_idx"] = total
            st.rerun()
with _rcol:
    if not state.get("quiz_restart_confirm"):
        if st.button("Restart", width="stretch", key="quiz_restart"):
            state["quiz_restart_confirm"] = True
            st.rerun()
if state.get("quiz_restart_confirm"):
    st.warning("Restart this quiz from question 1? Your answers in this quiz will be cleared.")
    _c1, _c2 = st.columns(2)
    if _c1.button("Cancel", width="stretch", key="quiz_restart_cancel"):
        state.pop("quiz_restart_confirm", None)
        st.rerun()
    if _c2.button("Yes, restart", width="stretch", type="primary", key="quiz_restart_yes"):
        state["quiz_idx"] = 0
        state["quiz_answers"] = {}
        state["quiz_q_starts"] = {0: time.time()}
        state["quiz_start"] = time.time()
        state.pop("quiz_saved", None)
        state.pop("quiz_pending", None)
        state.pop("quiz_restart_confirm", None)
        st.rerun()
