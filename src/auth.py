"""
WIB CFA — Authentication helpers.
Login with pseudo + last 2 letters of surname — no password required.
The composite key (pseudo + suffix, both lowercased) uniquely identifies a user.

Session persistence: cookie "wib_uid" (90 days) read and written in the
browser by a tiny st.components.v2 bridge (_cookie_bridge) whose JavaScript
runs in the app page and reports the cookie value back to Python.

Why not st.context.cookies: on Streamlit Community Cloud the proxy forwards no
cookies to the app (verified 2026-11-29: st.context.cookies was empty while the
browser held wib_uid), so server-side reading never restored a session there.
It is kept only as a fallback when components v2 is unavailable.
"""

from __future__ import annotations

import re as _re

import streamlit as st

from src.database import get_db


CFA_TOPICS = [
    "Ethics & Professional Standards",
    "Quantitative Methods",
    "Economics",
    "Financial Statement Analysis",
    "Corporate Issuers",
    "Equity Investments",
    "Fixed Income",
    "Derivatives",
    "Alternative Investments",
    "Portfolio Management",
]

_COOKIE = "wib_uid"
_MAX_AGE = 60 * 60 * 24 * 90  # 90 days


# ── Cookie bridge ─────────────────────────────────────────────────────────────

_COOKIE_JS = r"""
export default function(component) {
    const { data, setStateValue } = component;
    const d = data || {};
    if (d.action === "write" && d.value) {
        document.cookie = "wib_uid=" + encodeURIComponent(d.value)
            + "; max-age=" + d.maxAge + "; path=/; SameSite=Lax";
    } else if (d.action === "erase") {
        document.cookie = "wib_uid=; max-age=0; path=/; SameSite=Lax";
    }
    const m = document.cookie.match(/(?:^|;\s*)wib_uid=([^;]*)/);
    setStateValue("uid", m ? decodeURIComponent(m[1]) : "");
}
"""

def _cookie_component():
    """Register (idempotent, no warning) and return the bridge, or None.

    Registered on every run rather than once at import: on Streamlit < 1.67
    the registry can be reset while this module stays cached, which raised
    "Component 'wib_cookie_bridge' is not registered".
    """
    try:
        return st.components.v2.component("wib_cookie_bridge", js=_COOKIE_JS)
    except Exception:  # Streamlit without components v2
        return None


def _read_cookie_server() -> str | None:
    """Server-side read: works locally, empty on Streamlit Community Cloud."""
    try:
        return st.context.cookies.get(_COOKIE)
    except Exception:
        return None


def _cookie_bridge(action: str | None = None, value: str | None = None) -> str | None:
    """Mount the bridge (call exactly once per run) and return the cookie value.

    Returns the uid seen by the browser, "" when there is no cookie, or None
    while the browser has not reported yet (first run of a page load).
    """
    component = _cookie_component()
    if component is None:
        return _read_cookie_server()
    res = component(
        key="wib_cookie_bridge",
        data={"action": action, "value": value, "maxAge": _MAX_AGE},
        on_uid_change=lambda: None,
    )
    uid = getattr(res, "uid", None)
    if uid is None:
        uid = _read_cookie_server()
    return uid


# ── Session helpers ───────────────────────────────────────────────────────────

def _load_session(user: dict) -> None:
    st.session_state["user_id"] = user["id"]
    st.session_state["user_email"] = user.get("email", "")
    st.session_state["user_first_name"] = user.get("first_name", "")
    st.session_state["user_username"] = user.get("first_name") or user.get("email", "")
    st.session_state["diagnostic_done"] = bool(user.get("diagnostic_done", False))
    st.session_state["diagnostic_score"] = user.get("diagnostic_score")


# ── Public API ────────────────────────────────────────────────────────────────

@st.fragment(run_every=60)
def _keepalive_fragment() -> None:
    """Fires every 60 s — prevents Streamlit Cloud from closing idle WebSocket sessions."""
    st.session_state["_ka"] = st.session_state.get("_ka", 0) + 1


def _start_keepalive() -> None:
    # Must be called on every full run: a run_every fragment that is not
    # rendered during a rerun is removed and stops ticking (verified on 1.67).
    _keepalive_fragment()


def _sync_cookie() -> None:
    """Mount the cookie bridge once per run, write/erase as needed, restore sessions.

    Cookie writes happen from a complete page run (never right before
    st.rerun(), which raced with the browser and often dropped the write).
    """
    ss = st.session_state
    uid = ss.get("user_id")
    known = ss.get("_browser_uid")
    action = value = None
    if uid and known != uid:
        action, value = "write", uid
    elif not uid and known and known == ss.get("_logged_out_uid"):
        action = "erase"
    browser_uid = _cookie_bridge(action, value)
    if browser_uid is not None:
        ss["_browser_uid"] = browser_uid
    if not uid and browser_uid and browser_uid != ss.get("_logged_out_uid"):
        user = get_db().get_user_by_id(browser_uid)
        if user:
            _load_session(user)


def require_auth() -> bool:
    """Return True if authenticated; show login form and return False otherwise."""
    _sync_cookie()
    if st.session_state.get("user_id"):
        _start_keepalive()
        return True
    _render_login_form()
    return False


def _render_login_form() -> None:
    # Center in a narrow column for clean form layout on wide screens
    _, col, _ = st.columns([1, 1.1, 1])

    with col:
        # ── Branding ──────────────────────────────────────────────────────────
        st.markdown(
            """
            <div style="text-align:center;margin:2.5rem 0 2rem;">
              <span style="font-family:'Cormorant Garamond',Georgia,serif;font-size:3.2rem;
                           font-weight:700;color:#0B2545;letter-spacing:4px;">WIB</span><br>
              <span style="color:#666;font-size:0.92rem;letter-spacing:0.02em;">
                CFA Level 1 — Your personal prep space
              </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # ── Login form ────────────────────────────────────────────────────────
        with st.form("login_form", border=True):
            st.markdown(
                '<p style="font-size:1.05rem;font-weight:600;color:#0B2545;margin-bottom:0.1rem;">'
                'Access your space</p>'
                '<p style="font-size:0.81rem;color:#666;margin-top:0;margin-bottom:1.1rem;">'
                'Your pseudo + the last 2 letters of your surname '
                'form your unique personal key.</p>',
                unsafe_allow_html=True,
            )

            pseudo = st.text_input(
                "Pseudo",
                placeholder="e.g. AlexFinance, JeanDupont…",
                help="3–30 characters · letters, numbers, underscores",
            )
            suffix = st.text_input(
                "Last 2 letters of your surname",
                placeholder='e.g. "nt" for Dupont · "on" for Johnson',
                max_chars=2,
                help="Only letters · case-insensitive",
            )

            submitted = st.form_submit_button(
                "Enter WIB →",
                width="stretch",
                type="primary",
            )

        # ── Validation & login (inside col for aligned error messages) ────────
        if submitted:
            raw_pseudo = pseudo.strip()
            raw_suffix = suffix.strip()

            if len(raw_pseudo) < 3:
                st.error("Your pseudo must be at least 3 characters.")
                return
            if len(raw_pseudo) > 30:
                st.error("Your pseudo cannot exceed 30 characters.")
                return
            if not _re.match(r"^[A-Za-z0-9_À-ÿ]+$", raw_pseudo):
                st.error("Your pseudo can only contain letters, numbers and underscores.")
                return
            if len(raw_suffix) != 2:
                st.error("Please enter exactly 2 letters from your surname.")
                return
            if not _re.match(r"^[A-Za-zÀ-ÿ]{2}$", raw_suffix):
                st.error("The surname letters must be letters only (no numbers or symbols).")
                return

            composite_key = raw_pseudo.lower() + raw_suffix.lower()
            db = get_db()
            user = db.get_or_create_user(composite_key, raw_pseudo)
            _load_session(user)
            st.session_state.pop("_logged_out_uid", None)
            st.rerun()  # cookie written by _sync_cookie_with_session() on the next run


def logout() -> None:
    uid = st.session_state.get("user_id", "")
    for key in ["user_id", "user_email", "user_first_name", "user_username",
                "diagnostic_done", "diagnostic_score"]:
        st.session_state.pop(key, None)
    if uid:
        st.session_state["_logged_out_uid"] = uid
    st.rerun()


def get_current_user() -> dict:
    username = (
        st.session_state.get("user_username")
        or st.session_state.get("user_first_name")
        or st.session_state.get("user_email")
        or ""
    )
    return {
        "id": st.session_state.get("user_id"),
        "email": st.session_state.get("user_email"),
        "first_name": username,
        "username": username,
        "diagnostic_done": st.session_state.get("diagnostic_done", False),
        "diagnostic_score": st.session_state.get("diagnostic_score"),
    }
