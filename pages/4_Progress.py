"""
WIB CFA — Progress tracker page.
Radar chart, score history, mastery bars, weak areas, readiness estimate.
"""

import plotly.graph_objects as go
import streamlit as st

from src.auth import get_current_user, require_auth
from src.database import get_db
from src.nav import render_sidebar
from src.universe import current_universe, require_universe, short_topic, topics, weight_label
from src.progress import compute_mastery_map, readiness_score, weak_topics
from src.styles import inject_styles, metric_card, render_page_header

st.set_page_config(page_title="Progress — WIB CFA", page_icon="📈", layout="wide", initial_sidebar_state="auto")
inject_styles()

_authed = require_auth()  # before the sidebar, so a cookie-restored session shows the user menu
if not _authed:
    render_sidebar()
    st.stop()

require_universe()  # restores the last universe after a server restart
render_sidebar()

user = get_current_user()
db = get_db()

render_page_header(
    "Progress",
    "Mastery tracking — CFA Level I",
    help_text="""
**Progress Tracker**

All your performance data in one view.

**KPI cards (top row):**
- **Readiness**: weighted preparation score across all 10 topics (target: 70%+)
- **Accuracy**: global correct-answer rate across all sessions
- **Topics ≥ 70%**: number of topics you've mastered
- **Sessions**: total completed quiz, flashcard and exam sessions

**Radar chart**: visual overview of your mastery per topic — the fuller the shape, the better.

**Priority weak areas**: topics below 50% mastery, ranked by urgency. These are automatically prioritised in the adaptive quiz.

**Detailed progress bars**: per-topic score with the official CFA exam weight range (%) shown next to each topic name.

**Session history**: timeline of all past sessions — score, duration, type (quiz / flashcard / exam).

> All data comes from every answered question across every module. The more you practice, the more accurate the picture.
""",
)

progress_rows = db.get_progress(user["id"])
sessions = db.get_sessions(user["id"])
mastery = compute_mastery_map(progress_rows)
readiness = readiness_score(mastery)

# ── KPIs ──────────────────────────────────────────────────────────────────────

total_att = sum(r.get("total_attempted", 0) for r in progress_rows)
total_cor = sum(r.get("total_correct", 0) for r in progress_rows)
acc = round(total_cor / total_att * 100, 1) if total_att else 0
mastered = sum(1 for v in mastery.values() if v >= 70)

k1, k2, k3, k4 = st.columns(4)
k1.markdown(metric_card(f"{readiness:.0f}%", "Readiness"), unsafe_allow_html=True)
k2.markdown(metric_card(f"{acc:.0f}%", "Accuracy"), unsafe_allow_html=True)
k3.markdown(metric_card(f"{mastered}/10", "Topics ≥ 70%"), unsafe_allow_html=True)
k4.markdown(metric_card(str(len(sessions)), "Sessions"), unsafe_allow_html=True)

st.markdown("---")

if not total_att:
    st.info(
        "No results yet. Take the **Initial Diagnostic** on the Home page, or a **Quiz**: "
        "the charts below fill in as soon as a first session is finished."
    )

# ── Radar + Gauge ─────────────────────────────────────────────────────────────

col_radar, col_gauge = st.columns([3, 2])

with col_radar:
    st.markdown('<div class="section-header">Mastery by topic</div>', unsafe_allow_html=True)
    labels = [short_topic(t) for t in topics()]
    values = [mastery[t] for t in topics()]

    fig_radar = go.Figure(go.Scatterpolar(
        r=values + [values[0]],
        theta=labels + [labels[0]],
        fill="toself",
        line_color="#C9A84C",
        fillcolor="rgba(201,168,76,0.25)",
        name="Mastery",
    ))
    fig_radar.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 100], tickfont_size=9),
            angularaxis=dict(tickfont_size=11),
            bgcolor="#F8F9FB",
        ),
        paper_bgcolor="#F8F9FB",
        margin=dict(l=40, r=40, t=20, b=20),
        height=380,
    )
    st.plotly_chart(fig_radar, width="stretch")

with col_gauge:
    st.markdown('<div class="section-header">Readiness score</div>', unsafe_allow_html=True)
    fig_gauge = go.Figure(go.Indicator(
        mode="gauge+number",
        value=readiness,
        number={"suffix": "%", "font": {"size": 40, "color": "#C9A84C"}},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1},
            "bar": {"color": "#C9A84C"},
            "bgcolor": "#EEF0F5",
            "steps": [
                {"range": [0, 50], "color": "#FDECEC"},
                {"range": [50, 70], "color": "#FFF3CD"},
                {"range": [70, 100], "color": "#E8F5EE"},
            ],
            "threshold": {
                "line": {"color": "#1B7F4F", "width": 3},
                "thickness": 0.8,
                "value": 70,
            },
        },
        title={"text": "Target: 70%", "font": {"size": 14}},
    ))
    fig_gauge.update_layout(
        paper_bgcolor="#F8F9FB",
        margin=dict(l=40, r=40, t=60, b=20),  # room for the "100" tick label
        height=300,
    )
    st.plotly_chart(fig_gauge, width="stretch")

    # Weak areas
    weak = weak_topics(mastery, threshold=50)
    if weak:
        st.markdown("**Priorities:**")
        for t in weak[:3]:
            st.markdown(f"- {t} ({mastery[t]:.0f}%)")

st.markdown("---")

# ── Per-topic mastery bars ────────────────────────────────────────────────────

st.markdown('<div class="section-header">Topic breakdown</div>', unsafe_allow_html=True)

col_a, col_b = st.columns(2)
for i, topic in enumerate(topics()):
    pct = mastery[topic]
    col = col_a if i % 2 == 0 else col_b
    with col:
        color = "#1B7F4F" if pct >= 70 else ("#C9A84C" if pct >= 50 else "#B52B2B")
        row = next((r for r in progress_rows if r.get("topic") == topic), {})
        att = row.get("total_attempted", 0)
        cor = row.get("total_correct", 0)
        st.markdown(
            f'<div style="margin-bottom:0.2rem;">'
            f'<b>{topic}</b> <span style="color:#888;font-size:0.8rem;">({weight_label(topic)})</span> — '
            f'<span style="color:{color};font-weight:700;">{pct:.0f}%</span>'
            f'<span style="color:#aaa;font-size:0.78rem;margin-left:8px;">{cor}/{att}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        st.progress(pct / 100)

# ── Mastery by learning module (2027) ─────────────────────────────────────────

if current_universe() == "2027":
    _mod_stats = db.get_module_stats(user["id"])
    st.markdown("---")
    st.markdown('<div class="section-header">Mastery by learning module</div>', unsafe_allow_html=True)
    if not _mod_stats:
        st.info("Answer questions in the Quiz or the Exam Simulator to see your score per module.")
    else:
        _titles = {}
        for _t in topics():
            for _m in db.get_study_items(_t, "module", universe="2027"):
                _titles[(_t, _m["lm"])] = _m["title"]

        def _pct(v):
            return v["correct"] / v["attempted"] * 100

        _weak = sorted(((k, v) for k, v in _mod_stats.items() if v["attempted"] >= 5 and _pct(v) < 70),
                       key=lambda kv: (_pct(kv[1]), -kv[1]["attempted"]))[:5]
        if _weak:
            st.markdown("**Weakest modules** (at least 5 answers, below 70%)")
            for (_t, _lm), _v in _weak:
                _c1, _c2 = st.columns([4, 1])
                _c1.markdown(f"{_t} · LM{_lm} {_titles.get((_t, _lm), '')} : "
                             f"**{_pct(_v):.0f}%** ({_v['correct']}/{_v['attempted']})")
                if _c2.button("Quiz", key=f"weak_quiz_{_t}_{_lm}", width="stretch"):
                    st.session_state["quiz_preselect_topic"] = _t
                    st.session_state["quiz_preselect_lm"] = _lm
                    st.switch_page("pages/2_Quiz.py")
        _sel = st.selectbox("Topic", topics(), key="progress_module_topic")
        _rows = []
        for (_t, _lm), _title in sorted(_titles.items(), key=lambda kv: kv[0][1]):
            if _t != _sel:
                continue
            _v = _mod_stats.get((_t, _lm))
            _rows.append({"Module": f"LM{_lm} · {_title}",
                          "Answered": _v["attempted"] if _v else 0,
                          "Correct": _v["correct"] if _v else 0,
                          "Score": round(_pct(_v)) if _v else None})
        st.dataframe(_rows, hide_index=True, width="stretch",
                     column_config={"Score": st.column_config.ProgressColumn(
                         "Score", format="%d%%", min_value=0, max_value=100)})

st.markdown("---")

# ── Score history ─────────────────────────────────────────────────────────────

if sessions:
    st.markdown('<div class="section-header">Session history</div>', unsafe_allow_html=True)

    _TYPE_LABELS = {
        "quiz": "Quiz", "diagnostic": "Diagnostic", "flashcard": "Flashcards",
        "mock_partial": "Partial exam", "mock_full": "Full exam",
    }

    dates = []
    scores = []
    types = []
    for s in reversed(sessions[:30]):
        dates.append(s.get("completed_at", "")[:10])
        scores.append(s.get("score_pct", 0))
        types.append(_TYPE_LABELS.get(s.get("session_type", "quiz"), s.get("session_type", "quiz")))

    fig_hist = go.Figure()
    fig_hist.add_trace(go.Scatter(
        x=dates, y=scores, mode="lines+markers",
        line=dict(color="#C9A84C", width=2),
        marker=dict(size=6, color="#0B2545"),
        name="Score",
        text=types,
        hovertemplate="%{x}: %{y:.1f}% (%{text})<extra></extra>",
    ))
    fig_hist.add_hline(y=70, line_dash="dash", line_color="#1B7F4F",
                       annotation_text="70% target", annotation_position="right")
    fig_hist.update_layout(
        yaxis=dict(range=[0, 105], title="Score (%)"),
        xaxis=dict(title="Date"),
        paper_bgcolor="#F8F9FB",
        plot_bgcolor="#F8F9FB",
        margin=dict(l=40, r=20, t=20, b=40),
        height=280,
    )
    st.plotly_chart(fig_hist, width="stretch")

    # Session table
    with st.expander("All sessions"):
        rows = ["| Date | Type | Topic | Score | Questions |", "|------|------|-------|-------|-----------|"]
        for s in sessions[:20]:
            dt = s.get("completed_at", "")[:16].replace("T", " ")
            tp = _TYPE_LABELS.get(s.get("session_type", ""), s.get("session_type", ""))
            topic = s.get("topic", "")
            score = s.get("score_pct", 0)
            total_q = s.get("total_questions", 0)
            dot = "🟢" if score >= 70 else ("🟡" if score >= 50 else "🔴")
            rows.append(f"| {dt} | {tp} | {topic} | {dot} {score:.1f}% | {total_q} |")
        st.markdown("\n".join(rows))
else:
    st.info("No sessions recorded. Start a quiz or the exam simulator to begin.")

# ── Quick actions ─────────────────────────────────────────────────────────────

st.markdown("---")
st.markdown('<div class="section-header">Continue training</div>', unsafe_allow_html=True)
cta1, cta2, cta3 = st.columns(3)
cta1.page_link("pages/2_Quiz.py", label="Start a Quiz", icon="🎯", width="stretch")
cta2.page_link("pages/5_Exam_Simulator.py", label="Simulate exam", icon="⏱️", width="stretch")
cta3.page_link("pages/1_Study.py", label="Review notes", icon="📖", width="stretch")
