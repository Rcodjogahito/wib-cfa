"""
WIB CFA — Study Notes page.
Browse course summaries by topic with key formulas and examples.
"""

import re

import streamlit as st

from src.auth import require_auth
from src.nav import render_sidebar
from src.universe import current_universe, require_universe, topics
from src.content.study_notes import STUDY_NOTES
from src.database import get_db
from src.styles import inject_styles, render_page_header, rich_md

st.set_page_config(page_title="Study Notes — WIB CFA", page_icon="📖", layout="wide", initial_sidebar_state="auto")
inject_styles()

_authed = require_auth()  # before the sidebar, so a cookie-restored session shows the user menu
if not _authed:
    render_sidebar()
    st.stop()

require_universe()  # restores the last universe after a server restart
render_sidebar()

render_page_header(
    "Study Notes",
    "CFA Level I — Summaries & key formulas",
    help_text=f"""
**Study Notes**

Concise summaries of all 10 CFA Level I topics — your revision reference.

**How to use:**
- Use the **topic selector** to switch between subjects
- **Content tab**: key concepts, definitions, formulas
- **Exam Tips tab**: what the CFA exam specifically tests on this topic, common traps, high-frequency formulas
- Click **"Practice this topic →"** at the bottom to launch an adaptive quiz focused on the selected topic

**10 topics covered:**
{" · ".join(topics())}
""",
)

# ── Topic selector ────────────────────────────────────────────────────────────

selected_topic = st.selectbox("Choose a topic", topics(), key="study_topic")

# ── Render notes ──────────────────────────────────────────────────────────────



_HEADING_NO = re.compile(r"^(#{2,4})[ \t]*(?:\d+(?:\.\d+)+\.?|\d+\.)[ \t]+", re.M)


def _unnumber(md: str) -> str:
    """Drop the curriculum section numbers from headings ("## 2. Ethics" -> "## Ethics"):
    the notes skip each module's introduction, so they started at "2." and read
    as if a part was missing."""
    return _HEADING_NO.sub(r"\1 ", md)


@st.cache_data(ttl=600, show_spinner=False)
def _study_items(topic: str, kind: str, lm=None, universe: str = "2027"):
    return get_db().get_study_items(topic, kind, lm=lm, universe=universe)


@st.cache_data(ttl=600, show_spinner=False)
def _module_cards(topic: str, lm: int, universe: str = "2027"):
    return [c for c in get_db().get_flashcards(topic=topic, lm=lm, universe=universe)
            if "glossary" in str(c.get("meta") or "")]


def _formula_block(f) -> None:
    st.markdown(f"**{f['title']}**")
    st.markdown(rich_md(f["body_md"]))
    where = (f.get("meta") or {}).get("where") or []
    if where:
        st.markdown(rich_md("\n".join("- " + w for w in where)))


def _quiz_cta(topic: str, lm=None) -> None:
    st.markdown("---")
    label = f"🎯  Quiz — {topic}" + (f" · LM{lm}" if lm is not None else "")
    if st.button(label, width="stretch", type="primary"):
        st.session_state["quiz_preselect_topic"] = topic
        if lm is not None:
            st.session_state["quiz_preselect_lm"] = lm
        st.switch_page("pages/2_Quiz.py")


if current_universe() == "2027":
    mods = _study_items(selected_topic, "module")
    if not mods:
        st.warning(f"The study material for **{selected_topic}** is being prepared.")
        st.stop()
    labels = {m["lm"]: f"LM{m['lm']} · {m['title']}" for m in mods}
    choice = st.selectbox("Learning module", ["sheet"] + list(labels),
                          format_func=lambda x: "Formula sheet (all modules)" if x == "sheet" else labels[x],
                          index=1, key=f"study_lm_{selected_topic}")
    if choice == "sheet":
        st.markdown(f'<div class="section-header">{selected_topic} · formula sheet</div>', unsafe_allow_html=True)
        forms = _study_items(selected_topic, "formula")
        if not forms:
            st.info("The formula sheet of this topic is being prepared, module by module.")
        for lm in sorted({f["lm"] for f in forms}):
            with st.expander(labels.get(lm, f"LM{lm}"), expanded=False):
                for f in [x for x in forms if x["lm"] == lm]:
                    _formula_block(f)
        _quiz_cta(selected_topic)
        st.stop()

    mod = next(m for m in mods if m["lm"] == choice)
    meta = mod.get("meta") or {}
    st.markdown(f'<div class="section-header">{labels[choice]}</div>', unsafe_allow_html=True)
    notes = _study_items(selected_topic, "note", lm=choice)
    forms = _study_items(selected_topic, "formula", lm=choice)
    cards = _module_cards(selected_topic, choice)
    t_note, t_form, t_gloss, t_los = st.tabs(["Notes", f"Formulas ({len(forms)})",
                                             f"Key terms ({len(cards)})", "LOS"])
    with t_note:
        if notes:
            st.markdown(rich_md(_unnumber(notes[0]["body_md"])))
        else:
            st.info("The study note of this module is being written and verified. "
                    "The LOS and the key terms are already available.")
    with t_form:
        if forms:
            for f in forms:
                _formula_block(f)
        elif notes:
            st.info("This module has no formula to learn.")
        else:
            st.info("The formula sheet of this module is being prepared.")
    with t_gloss:
        for c in sorted(cards, key=lambda c: c["concept_en"].lower()):
            st.markdown(f"**{c['concept_en']}**: " + rich_md(c["definition_en"]))
        st.caption("Definitions from the official 2027 curriculum glossary.")
    with t_los:
        for sec in meta.get("sections") or []:
            if sec.get("los"):
                st.markdown(f"**{sec['title']}**")
                for los in sec["los"]:
                    st.markdown(f"- {los}")
    _quiz_cta(selected_topic, choice)
    st.stop()

note = STUDY_NOTES.get(selected_topic) if current_universe() == "classic" else None

if not note:
    st.warning(f"No study notes available for **{selected_topic}** at the moment."
               + ("" if current_universe() == "classic" else " The 2027 notes are being written module by module."))
    st.stop()

st.markdown(f'<div class="section-header">{selected_topic}</div>', unsafe_allow_html=True)

# Overview
if note.get("overview"):
    st.markdown(note["overview"])

st.markdown("---")

# Tab layout
tab_content, tab_tips = st.tabs(["Content", "Exam Tips"])

with tab_content:
    for section in note.get("sections", []):
        st.markdown(f"### {section['title']}")
        body = section.get("content") or section.get("body", "")
        st.markdown(body)
        if section.get("example"):
            with st.expander("Example"):
                st.markdown(section["example"])
        st.markdown("")

with tab_tips:
    exam_tips = note.get("exam_tips") or note.get("key_points", [])
    if exam_tips:
        st.markdown("#### Key Points")
        for tip in exam_tips:
            st.markdown(
                f'<div class="wib-card" style="padding:0.7rem 1rem;margin-bottom:0.5rem;">'
                f'{tip}</div>',
                unsafe_allow_html=True,
            )
    else:
        st.info("No exam tips available for this topic.")

st.markdown("---")

# CTA: go to quiz pre-filtered on this topic
st.markdown(
    f'<div class="wib-card"><b>Ready to test your knowledge?</b><br>'
    f'Start a quiz on <em>{selected_topic}</em></div>',
    unsafe_allow_html=True,
)
if st.button(f"🎯  Quiz — {selected_topic}", width="stretch", type="primary"):
    st.session_state["quiz_preselect_topic"] = selected_topic
    st.switch_page("pages/2_Quiz.py")
