"""
WIB CFA — Shared sidebar navigation (all pages).

Replaces the sidebar block that every page used to duplicate, and adds the
active universe with a "Switch universe" button.
"""

from __future__ import annotations

import streamlit as st

from src.auth import get_current_user, logout
from src.styles import render_sidebar_brand, render_sidebar_user
from src.universe import (
    available_universes, choose_universe, config, is_admin, request_universe_picker,
)


def render_universe_badge() -> None:
    """Active universe pill + switch button (call inside st.sidebar)."""
    u = st.session_state.get("universe")
    if not u:
        return
    st.markdown(
        '<div style="font-size:0.68rem;letter-spacing:0.08em;text-transform:uppercase;'
        'color:rgba(255,255,255,0.55);margin-bottom:0.2rem;">Universe</div>'
        '<div style="display:inline-block;background:rgba(201,168,76,0.18);'
        'border:1px solid rgba(201,168,76,0.55);color:#E8D49A;border-radius:999px;'
        'padding:0.15rem 0.7rem;font-size:0.8rem;font-weight:600;">'
        f'{config(u)["label"]}</div>',
        unsafe_allow_html=True,
    )
    if len(available_universes()) > 1:
        st.button("⇄ Switch universe", width="stretch", key="nav_switch_universe",
                  on_click=request_universe_picker)


def render_universe_selector(db, user: dict) -> None:
    """Post-login screen: one card per available universe."""
    from src.progress import compute_mastery_map, readiness_score
    from src.universe import UNIVERSES

    st.markdown(
        f'<div style="text-align:center;margin:1.5rem 0 0.4rem;">'
        f'<span style="font-family:\'Cormorant Garamond\',Georgia,serif;font-size:2.6rem;'
        f'font-weight:700;color:#0B2545;letter-spacing:4px;">WIB</span></div>'
        f'<div style="text-align:center;color:#0B2545;font-size:1.15rem;font-weight:600;">'
        f'Welcome, {user["first_name"]}! Choose your universe</div>'
        f'<div style="text-align:center;color:#666;font-size:0.86rem;margin-bottom:1.6rem;">'
        f'Each universe has its own question bank, notes, flashcards, progress and diagnostic. '
        f'You can switch at any time from the sidebar.</div>',
        unsafe_allow_html=True,
    )

    rows = db.get_universe_rows(user["id"])
    allowed = available_universes()
    # Most relevant first: the newest curriculum leads.
    order = [k for k in ("2027", "classic") if k in allowed] + [k for k in allowed if k not in ("2027", "classic")]
    cols = st.columns(len(order))
    for col, key in zip(cols, order):
        u = UNIVERSES[key]
        n_q = db.count_questions(key)
        progress_rows = db.get_progress(user["id"], universe=key)
        readiness = readiness_score(compute_mastery_map(progress_rows, universe=key), universe=key)
        attempted = sum(r.get("total_attempted", 0) for r in progress_rows)
        last = (rows.get(key) or {}).get("last_opened_at")
        last_txt = f"Last opened {str(last)[:10]}" if last else "Never opened"
        preview = "" if u["public"] else (
            '<span style="background:#B52B2B;color:#fff;border-radius:4px;font-size:0.68rem;'
            'padding:0.05rem 0.4rem;margin-left:0.4rem;vertical-align:middle;">ADMIN PREVIEW</span>'
        )
        bank = f"{n_q:,} questions" if n_q else "Question bank in preparation"
        with col:
            st.markdown(
                f'<div class="wib-card" style="min-height:215px;">'
                f'<div style="font-size:1.12rem;font-weight:700;color:#0B2545;">{u["label"]}{preview}</div>'
                f'<div style="color:#C9A84C;font-size:0.78rem;font-weight:600;letter-spacing:0.05em;'
                f'text-transform:uppercase;margin:0.2rem 0 0.6rem;">{u["curriculum"]}</div>'
                f'<div style="font-size:0.88rem;color:#333;margin-bottom:0.8rem;">{u["description"]}</div>'
                f'<div style="font-size:0.84rem;color:#0B2545;">📚 {bank}<br>'
                f'🎯 Readiness {readiness:.0f}% · {attempted:,} questions answered<br>'
                f'🕒 {last_txt}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            st.button(f"Open {u['short_label']} →", key=f"open_universe_{key}",
                      type="primary", width="stretch",
                      on_click=choose_universe, args=(key,))


# On a phone the sidebar is an overlay: after a tap on a page link it stayed open
# over the new page. This bridge closes it once when the page (URL path) changes.
_CLOSE_SIDEBAR_JS = r"""
export default function(component) {
    const path = window.location.pathname;
    const prev = window.__wibLastPath;
    window.__wibLastPath = path;
    if (prev === undefined || prev === path || window.innerWidth > 768) return;
    let tries = 0;
    const close = () => {
        const sb = document.querySelector('[data-testid="stSidebar"]');
        const r = sb ? sb.getBoundingClientRect() : null;
        const isOpen = r && r.width > 100 && r.right > 100;
        const btn = document.querySelector('[data-testid="stSidebarCollapseButton"] button')
            || (sb && sb.querySelector('[data-testid="stSidebarHeader"] button'));
        if (isOpen && btn) { btn.click(); return; }
        if (++tries < 20) setTimeout(close, 100);  // the new page may still be mounting
    };
    setTimeout(close, 50);
}
"""


def _close_sidebar_on_mobile_nav() -> None:
    try:
        # a value that changes on every run makes the frontend call the script again
        # (with constant data the mounted element is kept across page switches)
        n = st.session_state.get("_sidebar_closer_runs", 0) + 1
        st.session_state["_sidebar_closer_runs"] = n
        st.components.v2.component("wib_sidebar_closer", js=_CLOSE_SIDEBAR_JS)(
            key="wib_sidebar_closer", data={"run": n})
    except Exception:  # Streamlit without components v2: keep the default behaviour
        pass


def render_sidebar() -> None:
    """Full sidebar: brand, user, universe, page links, sign out."""
    _close_sidebar_on_mobile_nav()
    with st.sidebar:
        render_sidebar_brand()
        st.divider()
        if st.session_state.get("user_id"):
            render_sidebar_user(get_current_user()["username"])
            if st.session_state.get("universe"):
                st.markdown("")
                render_universe_badge()
            st.divider()
            st.page_link("streamlit_app.py", label="Home", icon="🏠")
            st.page_link("pages/1_Study.py", label="Study Notes", icon="📖")
            st.page_link("pages/2_Quiz.py", label="Quiz", icon="🎯")
            st.page_link("pages/3_Flashcards.py", label="Flashcards", icon="🃏")
            st.page_link("pages/4_Progress.py", label="Progress", icon="📈")
            st.page_link("pages/5_Exam_Simulator.py", label="Exam Simulator", icon="⏱️")
            if is_admin():
                st.divider()
                st.page_link("pages/admin.py", label="Admin", icon="🔐")
            st.divider()
            if st.button("Sign out", width="stretch"):
                logout()
