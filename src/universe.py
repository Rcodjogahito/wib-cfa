"""
WIB CFA — Universes.

An universe is a self-contained study space: its own question bank, flashcards,
study notes, topic list, exam weights, progress and diagnostic.

    classic : CFA Level 1, curriculum 2025-2026 (archive, the historical app)
    2027    : CFA Level 1, curriculum 2027 (sources: D:\\CLAUDE\\Projet CFA\\CFA L1_2027)

Every database read/write is scoped to the active universe (see
src/database.py, which resolves `universe=None` to `current_universe()`).
The classic configuration below reproduces the values that were hard-coded in
the pages before universes existed; tests/test_universe.py pins them.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import streamlit as st

ADMIN_EMAIL = "samto"
DEFAULT_UNIVERSE = "classic"

# Session keys that survive a universe switch (authentication + cookie bridge).
_KEEP_ON_SWITCH = {
    "user_id", "user_email", "user_first_name", "user_username",
    "_browser_uid", "_logged_out_uid", "_ka", "wib_cookie_bridge",
}

# ── Configuration ─────────────────────────────────────────────────────────────

_CLASSIC_TOPICS = [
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

# Topic names exactly as in the 2027 curriculum volumes and Topic Outlines.
_TOPICS_2027 = [
    "Ethical and Professional Standards",
    "Quantitative Methods",
    "Economics",
    "Financial Statement Analysis",
    "Corporate Finance",
    "Equities",
    "Fixed Income",
    "Derivatives",
    "Alternative Investments",
    "Portfolio Construction",
]

UNIVERSES: Dict[str, Dict] = {
    "classic": {
        "label": "CFA Level 1 - classic (archive 2026)",
        "short_label": "Classic (archive 2026)",
        "curriculum": "2026 curriculum",
        "description": "The historical WIB question bank, built on the 2025-2026 curriculum. "
                       "Kept as an archive with all your history.",
        "public": True,
        "topics": _CLASSIC_TOPICS,
        # Readiness score weights (sum = 1.00)
        "weights": {
            "Ethics & Professional Standards": 0.15,
            "Quantitative Methods": 0.10,
            "Economics": 0.10,
            "Financial Statement Analysis": 0.13,
            "Corporate Issuers": 0.09,
            "Equity Investments": 0.11,
            "Fixed Income": 0.11,
            "Derivatives": 0.06,
            "Alternative Investments": 0.06,
            "Portfolio Management": 0.09,
        },
        # Official CFA Institute 2026 ranges: (low %, high %)
        "weight_ranges": {
            "Ethics & Professional Standards": (15, 20),
            "Quantitative Methods": (6, 9),
            "Economics": (6, 9),
            "Financial Statement Analysis": (11, 14),
            "Corporate Issuers": (6, 9),
            "Equity Investments": (11, 14),
            "Fixed Income": (11, 14),
            "Derivatives": (5, 8),
            "Alternative Investments": (7, 10),
            "Portfolio Management": (8, 12),
        },
        "exam_counts_180": {
            "Ethics & Professional Standards": 27,
            "Quantitative Methods": 14,
            "Economics": 14,
            "Financial Statement Analysis": 21,
            "Corporate Issuers": 14,
            "Equity Investments": 21,
            "Fixed Income": 21,
            "Derivatives": 12,
            "Alternative Investments": 15,
            "Portfolio Management": 21,
        },
        "exam_counts_45": {
            "Ethics & Professional Standards": 8,
            "Quantitative Methods": 4,
            "Economics": 4,
            "Financial Statement Analysis": 5,
            "Corporate Issuers": 3,
            "Equity Investments": 5,
            "Fixed Income": 5,
            "Derivatives": 3,
            "Alternative Investments": 4,
            "Portfolio Management": 4,
        },
        "study_plan": [
            ("Week 1", "Diagnostic + Ethics, Quant, Economics, FSA"),
            ("Week 2", "Corporate Issuers, Equity, Fixed Income + review weak areas from W1"),
            ("Week 3", "Derivatives, Alternatives, Portfolio Mgmt + Mock Partial"),
            ("Week 4", "Mock Full ×3 + targeted weak area review"),
        ],
    },
    "2027": {
        "label": "CFA Level 1 - 2027",
        "short_label": "2027",
        "curriculum": "2027 curriculum",
        "description": "Built from the official 2027 curriculum: new topic names and weights, "
                       "rewritten Quant, Equities and Ethics.",
        # Public since 2026-12-15 (bank, notes, mocks validated; opened with Codjo's agreement).
        "public": True,
        # official curriculum questions carry this source; the others are the WIB bank
        "official_source": "CFA Institute 2027 Curriculum",
        "topics": _TOPICS_2027,
        # Readiness weights = midpoints of the official 2027 ranges, normalised (sum = 1.00)
        "weights": {
            "Ethical and Professional Standards": 0.122,
            "Quantitative Methods": 0.122,
            "Economics": 0.073,
            "Financial Statement Analysis": 0.122,
            "Corporate Finance": 0.073,
            "Equities": 0.122,
            "Fixed Income": 0.122,
            "Derivatives": 0.073,
            "Alternative Investments": 0.073,
            "Portfolio Construction": 0.098,
        },
        # Official CFA Institute 2027 ranges (Level I exam page)
        "weight_ranges": {
            "Ethical and Professional Standards": (10, 15),
            "Quantitative Methods": (11, 14),
            "Economics": (6, 9),
            "Financial Statement Analysis": (11, 14),
            "Corporate Finance": (6, 9),
            "Equities": (11, 14),
            "Fixed Income": (11, 14),
            "Derivatives": (6, 9),
            "Alternative Investments": (6, 9),
            "Portfolio Construction": (8, 12),
        },
        "exam_counts_180": {
            "Ethical and Professional Standards": 22,
            "Quantitative Methods": 22,
            "Economics": 13,
            "Financial Statement Analysis": 22,
            "Corporate Finance": 13,
            "Equities": 22,
            "Fixed Income": 22,
            "Derivatives": 13,
            "Alternative Investments": 13,
            "Portfolio Construction": 18,
        },
        "exam_counts_45": {
            "Ethical and Professional Standards": 6,
            "Quantitative Methods": 5,
            "Economics": 3,
            "Financial Statement Analysis": 6,
            "Corporate Finance": 3,
            "Equities": 6,
            "Fixed Income": 6,
            "Derivatives": 3,
            "Alternative Investments": 3,
            "Portfolio Construction": 4,
        },
        "study_plan": [
            ("Week 1", "Diagnostic + Ethics, Quant, Economics, FSA"),
            ("Week 2", "Corporate Finance, Equities, Fixed Income + review weak areas from W1"),
            ("Week 3", "Derivatives, Alternatives, Portfolio Construction + Mock Partial"),
            ("Week 4", "Mock Full ×3 + targeted weak area review"),
        ],
    },
}


# ── Integrity checks (run by tests and at import) ─────────────────────────────

def validate_config() -> List[str]:
    """Return a list of configuration errors (empty list = valid)."""
    errors: List[str] = []
    for key, u in UNIVERSES.items():
        topics = u["topics"]
        if len(topics) != 10 or len(set(topics)) != 10:
            errors.append(f"{key}: expected 10 distinct topics")
        for field in ("weights", "weight_ranges", "exam_counts_180", "exam_counts_45"):
            if set(u[field]) != set(topics):
                errors.append(f"{key}.{field}: keys differ from topics")
        if abs(sum(u["weights"].values()) - 1.0) > 0.0015:
            errors.append(f"{key}.weights: sum {sum(u['weights'].values()):.4f} != 1")
        for field, total in (("exam_counts_180", 180), ("exam_counts_45", 45)):
            counts = u[field]
            if sum(counts.values()) != total:
                errors.append(f"{key}.{field}: sum {sum(counts.values())} != {total}")
            for t, n in counts.items():
                lo, hi = u["weight_ranges"].get(t, (0, 100))
                pct = n / total * 100
                if not (lo - 1e-9 <= pct <= hi + 1e-9):
                    errors.append(f"{key}.{field}: {t} {pct:.1f}% outside {lo}-{hi}%")
    return errors


_ERRORS = validate_config()
if _ERRORS:  # fail loudly: a wrong weight table must never reach users
    raise ValueError("Invalid universe configuration: " + "; ".join(_ERRORS))


# ── Accessors ─────────────────────────────────────────────────────────────────

def current_universe() -> str:
    """Active universe of the current Streamlit session ('classic' outside a session)."""
    try:
        u = st.session_state.get("universe")
    except Exception:  # no Streamlit runtime (scripts, tests)
        u = None
    return u if u in UNIVERSES else DEFAULT_UNIVERSE


def config(universe: Optional[str] = None) -> Dict:
    return UNIVERSES[universe or current_universe()]


def topics(universe: Optional[str] = None) -> List[str]:
    return list(config(universe)["topics"])


def official_source(universe: Optional[str] = None) -> Optional[str]:
    return config(universe).get("official_source")


def source_options(universe: Optional[str] = None) -> List[tuple]:
    """(source_group, label) choices of the question-source filter; empty if the
    universe has a single source."""
    if not official_source(universe):
        return []
    return [(None, "All sources"), ("official", "Official 2027 curriculum"), ("wib", "WIB bank")]


def is_official(q: Dict, universe: Optional[str] = None) -> bool:
    src = official_source(universe)
    return bool(src) and q.get("source") == src


def weight_label(topic: str, universe: Optional[str] = None) -> str:
    rng = config(universe)["weight_ranges"].get(topic)
    return f"{rng[0]}–{rng[1]}%" if rng else ""


def is_admin(email: Optional[str] = None) -> bool:
    if email is None:
        try:
            email = st.session_state.get("user_email")
        except Exception:
            email = None
    return email == ADMIN_EMAIL


def available_universes(email: Optional[str] = None) -> List[str]:
    """Universes the user may open: public ones, plus hidden ones for the admin."""
    admin = is_admin(email)
    return [k for k, u in UNIVERSES.items() if u["public"] or admin]


# ── Activation ────────────────────────────────────────────────────────────────

def activate_universe(universe: str) -> None:
    """Switch the session to `universe`.

    Clears every universe-scoped session key (quiz, diagnostic, flashcards,
    exam, widget states) so nothing from the previous universe leaks, then
    loads this universe's diagnostic status and records the opening.
    """
    if universe not in available_universes():
        raise ValueError(f"Universe not available: {universe}")
    from src.database import get_db

    ss = st.session_state
    # Database work first, session changes last: if the run is interrupted in
    # between, the session is untouched and the activation simply happens again.
    done, score = False, None
    uid = ss.get("user_id")
    if uid:
        db = get_db()
        done, score = db.get_diagnostic_status(uid, universe)
        db.touch_universe(uid, universe)

    for k in list(ss.keys()):
        if k not in _KEEP_ON_SWITCH:
            del ss[k]
    ss["diagnostic_done"] = done
    ss["diagnostic_score"] = score
    ss["universe"] = universe  # set last: marks the activation as complete


def require_universe() -> str:
    """Make sure a universe is active on inner pages.

    After a server restart the session is wiped: restore the user's last opened
    universe (or the only available one) instead of bouncing to the selector.
    """
    ss = st.session_state
    if ss.get("_universe_picker"):  # the user asked to switch: go to the selector
        st.switch_page("streamlit_app.py")
    if ss.get("universe") in available_universes():
        return ss["universe"]
    allowed = available_universes()
    target = None
    uid = ss.get("user_id")
    if uid:
        from src.database import get_db
        last = get_db().get_last_universe(uid)
        if last in allowed:
            target = last
    if target is None and len(allowed) == 1:
        target = allowed[0]
    if target is None:
        st.switch_page("streamlit_app.py")
    activate_universe(target)
    return target


def leave_universe() -> None:
    """Return to the universe selector (keeps authentication)."""
    ss = st.session_state
    for k in list(ss.keys()):
        if k not in _KEEP_ON_SWITCH:
            del ss[k]


# ── Button callbacks ──────────────────────────────────────────────────────────
# Universe buttons use on_click callbacks, never `if st.button(...)`: callbacks
# run before the script, so the choice survives a rerun that is interrupted by
# another rerun request (on Streamlit Cloud the cookie bridge can request one
# while the selector is still querying Supabase, which silently dropped clicks).

def choose_universe(universe: str) -> None:
    """on_click of a selector card: remember the choice (applied by Home)."""
    st.session_state["_universe_choice"] = universe


def request_universe_picker() -> None:
    """on_click of "Switch universe": leave the universe and show the selector."""
    leave_universe()
    st.session_state["_universe_picker"] = True


def apply_pending_choice() -> None:
    """Home: activate the universe chosen through choose_universe(), if any."""
    choice = st.session_state.get("_universe_choice")
    if choice in available_universes():
        activate_universe(choice)  # clears every other key, incl. this choice
    else:
        st.session_state.pop("_universe_choice", None)


_SHORT_TOPIC = {
    "Ethics & Professional Standards": "Ethics", "Ethical and Professional Standards": "Ethics",
    "Quantitative Methods": "Quant", "Economics": "Economics",
    "Financial Statement Analysis": "FSA", "Corporate Issuers": "Corporate",
    "Corporate Finance": "Corporate", "Equity Investments": "Equities", "Equities": "Equities",
    "Fixed Income": "Fixed Income", "Derivatives": "Derivatives",
    "Alternative Investments": "Alternatives", "Portfolio Management": "Portfolio",
    "Portfolio Construction": "Portfolio",
}


def short_topic(topic: str) -> str:
    """Short label for charts and small cards (e.g. 'Financial Statement Analysis' -> 'FSA')."""
    return _SHORT_TOPIC.get(topic, topic.split(" ")[0])
