"""
WIB CFA — Global CSS styles injection.
Call inject_styles() at the top of every page.
"""

import re

import streamlit as st
import streamlit.components.v1 as _components


def run_js(html: str) -> None:
    """Run a script in an invisible iframe that can reach the parent document.

    st.iframe replaces st.components.v1.html (removal announced after
    2026-06-01); older Streamlit versions without st.iframe use the legacy call.
    """
    if hasattr(st, "iframe"):
        st.iframe(html, height=1)
    else:
        _components.html(html, height=0)


# ── Ligature artifact fix (PDF import data issue) ─────────────────────────────

def _liga_case(template: str):
    """Replacement callback that keeps the capitalisation of the matched word."""
    def _repl(m: "re.Match") -> str:
        out = m.expand(template)
        return out[0].upper() + out[1:] if m.group(0)[0].isupper() else out
    return _repl


# PDF extraction dropped the fl / ff / ffi ligature glyphs ("inflation" stored as
# "ination", "effect" as "eect"). Every rule is anchored on word boundaries: a
# plain substring replace corrupted legitimate words ("combination" became
# "combinflation", "poor" became "pfloor", "floating" became "flfloating").
_LIGA_RULES = [(re.compile(p, re.IGNORECASE), _liga_case(r)) for p, r in [
    # fl
    (r"\b(de|in|stag|re|disin|hyperin)ation(ary|s)?\b", r"\1flation\2"),
    (r"\b(cash) ?ow(s|ing)?\b", r"\1 flow\2"),
    (r"\b(out|in|over|under|work)ow(s|ing)?\b", r"\1flow\2"),
    (r"\boat(ing|ed|s)?\b", r"float\1"),
    (r"\boor(s)?\b", r"floor\1"),
    (r"\buctuat(e|es|ed|ing|ion|ions)\b", r"fluctuat\1"),
    # ff / ffi
    (r"\be(ect|ects|ected|ective|ectively|ectiveness)\b", r"eff\1"),
    (r"\ba(ect|ects|ected|ecting)\b", r"aff\1"),
    (r"\bdi(erent|erence|erences|erential|erentiate|erentiated|erentiation|ers|ered)\b", r"diff\1"),
    (r"\bo(er|ers|ered|ering|set|sets|setting)\b", r"off\1"),
    (r"\bo(ce|cer|cers|cial|cially)\b", r"offi\1"),
    (r"\b(in)?e(cient|ciency|ciently)\b", r"\1effi\2"),
    (r"\b(in)?su(cient|ciently|ciency)\b", r"\1suffi\2"),
]]


def fix_ligature_artifacts(text: str) -> str:
    """Restore words whose fl / ff / ffi ligature was lost at PDF extraction."""
    if not text:
        return text
    for pattern, repl in _LIGA_RULES:
        text = pattern.sub(repl, text)
    return text


# ── Question rendering helpers ────────────────────────────────────────────────

# ── Rich text (CFA 2027 curriculum content) ──────────────────────────────────
# Content imported from the 2027 ePubs carries sentinel markers that no classic
# question contains (verified on the 7,249 classic rows): rich rendering only
# ever applies to that content, classic rendering is unchanged.
#   ⟦tex⟧ inline formula   ⟪tex⟫ display formula   {{IMG:path|alt}} figure
#   ⟬V⟭ ... ⟬/V⟭ shared case information (vignette) placed before the stem
RICH_MARKERS = ("⟦", "⟪", "⟬", "{{IMG:")
_MATH_RE = re.compile(r"⟦(.*?)⟧|⟪(.*?)⟫", re.S)
_IMG_RE = re.compile(r"\{\{IMG:([^|}]+)\|?([^}]*)\}\}")
_VIGNETTE_RE = re.compile(r"^⟬V⟭\n(.*?)\n⟬/V⟭\n*", re.S)
IMAGE_BUCKET = "curriculum2027"


def is_rich(text: str) -> bool:
    return bool(text) and any(m in text for m in RICH_MARKERS)


def _image_base_url() -> str:
    import os
    try:
        url = st.secrets.get("supabase", {}).get("SUPABASE_URL")
    except Exception:
        url = None
    url = url or os.environ.get("SUPABASE_URL", "")
    return f"{url.rstrip('/')}/storage/v1/object/public/{IMAGE_BUCKET}/"


def rich_md(text: str, inline: bool = False) -> str:
    """Rich content -> Streamlit Markdown (KaTeX math, images).

    `$` outside formulas is escaped (currency); formulas become $...$ / $$...$$.
    inline=True (button labels) renders display formulas inline."""
    base = _image_base_url() if "{{IMG:" in text else ""
    out, last = [], 0
    for m in _MATH_RE.finditer(text):
        out.append(_rich_plain(text[last:m.start()], base))
        if m.group(1) is not None:
            out.append("$" + m.group(1).strip() + "$")
        elif inline:
            out.append("$" + m.group(2).strip() + "$")
        else:
            out.append("\n\n$$\n" + m.group(2).strip() + "\n$$\n\n")
        last = m.end()
    out.append(_rich_plain(text[last:], base))
    # two adjacent inline formulas would read as "$a$$b$": "$$" opens display math.
    # A zero-width space keeps them apart without any visible change.
    return re.sub(r"(?<=[^\\$])\$\$(?=[^\n$])", "$​$", "".join(out))


def _rich_plain(s: str, base: str) -> str:
    """Non-formula text: escape $ (currency), turn image placeholders into Markdown."""
    s = s.replace("$", r"\$")

    def img(m):
        alt = (m.group(2) or "Exhibit").replace("[", "(").replace("]", ")")
        return f"![{alt}]({base}{m.group(1).strip()})"
    return _IMG_RE.sub(img, s)


def split_vignette(text: str):
    """Return (vignette or '', stem) for rich question text."""
    m = _VIGNETTE_RE.match(text or "")
    if not m:
        return "", text or ""
    return m.group(1), text[m.end():]


def option_label(text: str) -> str:
    """Label for an answer button (classic: ligature fix; rich: inline KaTeX)."""
    return rich_md(text, inline=True) if is_rich(text) else fix_ligature_artifacts(text)


_BLOCK_START_RE = re.compile(r"^(\||#|[-*+] |\d+[.)] |>)")


def _rich_stem_lead(stem: str):
    """Split a rich stem like the classic one: first line in bold, the rest as is.

    Returns (bold Markdown of the first line or '', remaining raw text). The
    first line stays plain when it cannot be wrapped in ** safely: a display
    formula, a figure or a Markdown block (table, list, heading, quote).
    Emphasis already inside the line (**not**) becomes italic within the bold."""
    first, _, rest = stem.lstrip("\n").partition("\n")
    if "{{IMG:" in first:  # text then a figure on the same line: bold the text only
        img = first.index("{{IMG:")
        first, rest = first[:img], first[img:] + ("\n" + rest if rest else "")
    first = first.strip()
    if (not first or "⟪" in first or _BLOCK_START_RE.match(first)):
        return "", stem
    first = re.sub(r"\*\*(.+?)\*\*", r"*\1*", first)
    return f"**{rich_md(first).strip()}**", rest


def render_question(question_text: str) -> None:
    """Render question with full Markdown support (enables table rendering)."""
    if is_rich(question_text):
        vignette, stem = split_vignette(question_text)
        if vignette:
            with st.container(border=True):
                st.caption("Case information (shared by several questions)")
                st.markdown(rich_md(vignette))
        first, rest = _rich_stem_lead(stem)
        if first:
            st.markdown(first)
        if rest.strip():
            st.markdown(rich_md(rest))
        return
    question_text = fix_ligature_artifacts(question_text)
    safe = question_text.replace('$', r'\$')
    if '\n' in safe:
        parts = safe.split('\n', 1)
        first = parts[0].strip()
        rest = parts[1].strip()
        if first:
            st.markdown(f"**{first}**")
        if rest:
            st.markdown(_hard_breaks(rest))
    else:
        st.markdown(f"**{safe}**")


def _hard_breaks(text: str) -> str:
    """Single newlines become Markdown hard breaks, so data lines of a stem
    ('Net income: $100' / 'Depreciation: 25', 'Statement 1: ...' / 'Statement 2: ...')
    stay on separate lines instead of merging into one paragraph. Blank lines
    (paragraphs, tables, lists) are untouched; a table row ending in two spaces
    still parses as a table."""
    return re.sub(r'(?<!\n)\n(?!\n)', '  \n', text)


def _prep_explanation_text(text: str) -> str:
    """Escape $ (avoid LaTeX math-mode misrendering of dollar amounts, same as
    render_question) and turn bare single newlines into explicit Markdown hard
    breaks. Needed because the explanation box used to rely on CSS
    white-space:pre-wrap to preserve line breaks, which double-inflates
    spacing wherever a real paragraph break (blank line) is present -- and
    explanations increasingly contain blank-line-separated Markdown tables.
    Blank lines (real paragraph breaks) are left untouched."""
    text = fix_ligature_artifacts(text).replace('$', r'\$')
    return _hard_breaks(text)


def render_explanation(parts: list) -> None:
    """Render one or more explanation blocks (EN/FR) with full Markdown
    support (tables, etc.), mirroring render_question's $ escaping."""
    if not parts:
        return
    # rich content already carries explicit Markdown breaks (tables, lists, $$ blocks)
    processed = [rich_md(p) if is_rich(p) else _prep_explanation_text(p) for p in parts if p]
    joined = "\n\n".join(processed)
    st.markdown('<div class="explanation-label">Explanation</div>', unsafe_allow_html=True)
    # A blank line must immediately follow the opening <div> so CommonMark's
    # raw-HTML-block rule (which otherwise swallows everything up to the next
    # blank line as unparsed text) terminates right away -- letting the actual
    # content behave as normal Markdown (hard breaks, tables) instead of inert text.
    st.markdown(f'<div class="explanation-box">\n\n{joined}\n\n</div>', unsafe_allow_html=True)


def question_first_line(question_text: str, max_chars: int = 120) -> str:
    """Return only the first prose line of a question for compact displays."""
    if is_rich(question_text):
        _, stem = split_vignette(question_text)
        first = next((ln.strip() for ln in stem.split("\n") if ln.strip()), "")
        first = _MATH_RE.sub("…", first)
        first = _IMG_RE.sub("[figure]", first)
        first = re.sub(r"\\([*_`\[\]\\|])", r"\1", first).replace("**", "")
        return (first[:max_chars] + "…") if len(first) > max_chars else first
    first = fix_ligature_artifacts(question_text).split('\n')[0].strip()
    return (first[:max_chars] + "…") if len(first) > max_chars else first


# ── CSS injection ─────────────────────────────────────────────────────────────

def inject_styles():
    st.markdown(
        """
        <style>
        /* ── Hide Streamlit chrome ─────────────────────────────────────── */
        [data-testid="stDecoration"]     { display: none !important; }
        /* run_js() helper iframes: keep them in the DOM (their script must run) but take no space */
        [data-testid="stElementContainer"]:has(> iframe[title="st.iframe"]),
        [data-testid="stElementContainer"]:has(> iframe[title="st.iframe"]) > iframe {
            position: absolute !important; width: 0 !important; height: 0 !important;
            overflow: hidden !important; border: 0 !important; margin: 0 !important; padding: 0 !important;
        }
        #MainMenu                        { display: none !important; }
        footer                           { display: none !important; }

        /* Hide the entire header (Fork / Favourite / Share toolbar).
           visibility:hidden keeps the layout space so children can override.
           The JS below extracts the sidebar toggle and re-positions it. */
        header[data-testid="stHeader"] {
            visibility: hidden !important;
        }

        /* ── Fonts ─────────────────────────────────────────────────────── */
        @import url('https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,500;0,600;1,400&family=Cormorant+Garamond:ital,wght@0,300;0,400;0,600;0,700;1,400&family=Inter:wght@300;400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');

        /* ── Design tokens ─────────────────────────────────────────────── */
        :root {
            /* Brand navy */
            --navy-950:  #04101F;
            --navy-900:  #071426;
            --navy-800:  #0C1D3A;
            --navy-700:  #142E58;
            --navy-600:  #1C3F78;
            --navy-100:  #EEF3FA;
            --navy-50:   #F4F8FF;
            /* Brand gold */
            --gold-500:  #C9A84C;
            --gold-400:  #DFC06E;
            --gold-300:  #EDD08E;
            --gold-100:  #F9F0D6;
            /* Neutrals */
            --white:     #FFFFFF;
            --gray-25:   #FAFBFC;
            --gray-50:   #F4F6FA;
            --gray-100:  #E8ECF3;
            --gray-200:  #CDD3DE;
            --gray-400:  #8A95A8;
            --gray-600:  #4A5568;
            --gray-800:  #1A2337;
            /* Semantic */
            --success:        #0D5E35;
            --success-bg:     #EBF7F2;
            --success-border: #1B9E5C;
            --error:          #8B1C1C;
            --error-bg:       #FDF0F0;
            --error-border:   #CC3333;
            /* Shape */
            --radius-sm: 3px;
            --radius:    6px;
            --radius-lg: 10px;
            /* Shadows */
            --shadow-xs: 0 1px 3px rgba(7,20,38,0.07);
            --shadow-sm: 0 2px 8px rgba(7,20,38,0.10);
            --shadow-md: 0 4px 18px rgba(7,20,38,0.14);
        }

        /* ── Base ─────────────────────────────────────────────────────── */
        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            color: var(--gray-800);
            background-color: var(--gray-25);
            font-variant-ligatures: none !important;
            font-feature-settings: "liga" 0, "clig" 0 !important;
        }
        /* Belt-and-suspenders: disable ligatures on every element */
        * {
            font-variant-ligatures: none !important;
            font-feature-settings: "liga" 0, "clig" 0 !important;
        }
        .main .block-container,
        [data-testid="stMainBlockContainer"] {
            padding-top: 2.75rem !important;
            padding-bottom: 5rem !important;
        }
        /* Reduce gap between topic selector and tabs on Study Notes */
        .stTabs { margin-top: 0.5rem !important; }

        /* Page fade-in on load */
        @keyframes wib-fadein {
            from { opacity: 0; transform: translateY(6px); }
            to   { opacity: 1; transform: translateY(0); }
        }
        .main .block-container {
            animation: wib-fadein 0.28s ease-out both;
        }
        h1, h2, h3 {
            font-family: 'Cormorant Garamond', Georgia, serif;
            color: var(--navy-800);
            letter-spacing: -0.01em;
        }

        /* Keyboard-navigation focus ring — visible only for keyboard users */
        :focus-visible {
            outline: 2px solid var(--gold-400) !important;
            outline-offset: 2px !important;
        }

        /* ── Hide Streamlit auto-nav ───────────────────────────────────── */
        [data-testid="stSidebarNav"] { display: none !important; }

        /* ── Sidebar ──────────────────────────────────────────────────── */
        section[data-testid="stSidebar"] {
            background-color: var(--navy-900) !important;
            border-right: 1px solid rgba(201,168,76,0.12) !important;
            transition: transform 0.25s ease-out !important;
        }
        /* Active page link — gold highlight + left rule so users always know
           which module they're on. Streamlit marks the active link with
           aria-current="page". */
        section[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"],
        section[data-testid="stSidebar"] [data-testid="stPageLink"] a.active {
            color: var(--gold-400) !important;
            font-weight: 700 !important;
            border-left: 2px solid var(--gold-500) !important;
            padding-left: 8px !important;
            background: rgba(201,168,76,0.08) !important;
            border-radius: 0 var(--radius-sm) var(--radius-sm) 0 !important;
        }
        section[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span,
        section[data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] p {
            color: var(--gold-400) !important;
            font-weight: 700 !important;
        }
        section[data-testid="stSidebar"] * {
            color: rgba(255,255,255,0.82) !important;
        }
        section[data-testid="stSidebar"] a {
            color: rgba(255,255,255,0.65) !important;
            font-size: 0.85rem !important;
            font-weight: 500 !important;
            letter-spacing: 0.02em !important;
            transition: color 0.15s !important;
            text-decoration: none !important;
        }
        section[data-testid="stSidebar"] a:hover {
            color: var(--gold-400) !important;
        }
        section[data-testid="stSidebar"] hr {
            border-color: rgba(255,255,255,0.08) !important;
            margin: 0.75rem 0 !important;
        }
        /* ── Sidebar buttons (Sign out, etc.) ────────────────────────── */
        section[data-testid="stSidebar"] .stButton > button {
            background-color: rgba(255,255,255,0.07) !important;
            color: rgba(255,255,255,0.80) !important;
            border: 1px solid rgba(255,255,255,0.15) !important;
            border-left: 3px solid transparent !important;
            box-shadow: none !important;
        }
        section[data-testid="stSidebar"] .stButton > button p,
        section[data-testid="stSidebar"] .stButton > button span,
        section[data-testid="stSidebar"] .stButton > button div {
            color: rgba(255,255,255,0.80) !important;
        }
        section[data-testid="stSidebar"] .stButton > button:hover {
            background-color: rgba(201,168,76,0.18) !important;
            color: var(--gold-400) !important;
            border-left-color: var(--gold-500) !important;
        }
        section[data-testid="stSidebar"] .stButton > button:hover p,
        section[data-testid="stSidebar"] .stButton > button:hover span {
            color: var(--gold-400) !important;
        }

        section[data-testid="stSidebar"] .stSelectbox label,
        section[data-testid="stSidebar"] .stRadio label {
            color: var(--gold-300) !important;
            font-size: 0.72rem !important;
            font-weight: 600 !important;
            text-transform: uppercase !important;
            letter-spacing: 0.08em !important;
        }

        /* ── Buttons — default (answer panels + secondary actions) ───── */
        .stButton > button {
            background-color: var(--white) !important;
            color: var(--gray-800) !important;
            border: 1px solid var(--gray-200) !important;
            border-left: 3px solid transparent !important;
            border-radius: var(--radius) !important;
            font-family: 'Inter', sans-serif !important;
            font-size: 0.9rem !important;
            font-weight: 500 !important;
            letter-spacing: 0.005em !important;
            text-align: left !important;
            justify-content: flex-start !important;
            padding: 0.7rem 1.25rem !important;
            min-height: 48px !important;
            width: 100% !important;
            transition: border-color 0.15s, background-color 0.15s, box-shadow 0.15s !important;
            box-shadow: var(--shadow-xs) !important;
        }
        /* Force left-align on ALL inner Streamlit button elements */
        .stButton > button p,
        .stButton > button span,
        .stButton > button div {
            text-align: left !important;
            color: inherit !important;
            justify-content: flex-start !important;
        }
        .stButton > button:hover {
            border-left-color: var(--gold-500) !important;
            background-color: var(--gold-100) !important;
            color: var(--navy-800) !important;
            box-shadow: var(--shadow-sm) !important;
        }
        .stButton > button:hover p,
        .stButton > button:hover span,
        .stButton > button:hover div {
            color: var(--navy-800) !important;
        }
        /* Kill Streamlit's gold focus-color on non-primary buttons */
        .stButton > button:focus,
        .stButton > button:focus-visible,
        .stButton > button:focus p,
        .stButton > button:focus span {
            color: var(--gray-800) !important;
            outline: 2px solid var(--gold-300) !important;
            outline-offset: 2px !important;
            box-shadow: none !important;
        }
        .stButton > button:active {
            transform: translateY(1px) !important;
        }
        .stButton > button:disabled {
            opacity: 0.38 !important;
            cursor: not-allowed !important;
        }

        /* ── Nav row — Prev/Next keep text on one line on all breakpoints */
        .nav-row .stButton > button {
            white-space: nowrap !important;
            text-align: center !important;
            justify-content: center !important;
            padding: 0.5rem 0.75rem !important;
            font-size: 0.84rem !important;
        }

        /* ── Buttons — primary (CTA actions) ─────────────────────────── */
        [data-testid="baseButton-primary"],
        .stButton > button[kind="primary"] {
            background-color: var(--navy-800) !important;
            color: var(--gold-500) !important;
            border: none !important;
            border-left: 3px solid transparent !important;
            font-weight: 600 !important;
            letter-spacing: 0.06em !important;
            text-transform: uppercase !important;
            font-size: 0.76rem !important;
            text-align: center !important;
            justify-content: center !important;
            box-shadow: var(--shadow-sm) !important;
        }
        [data-testid="baseButton-primary"] p,
        [data-testid="baseButton-primary"] span,
        .stButton > button[kind="primary"] p,
        .stButton > button[kind="primary"] span {
            color: var(--gold-500) !important;
            text-align: center !important;
        }
        [data-testid="baseButton-primary"]:hover,
        .stButton > button[kind="primary"]:hover {
            background-color: var(--navy-700) !important;
            color: var(--gold-400) !important;
            box-shadow: var(--shadow-md) !important;
        }

        /* ── Form inputs ──────────────────────────────────────────────── */
        .stSelectbox [data-baseweb="select"] > div,
        .stTextInput > div > div > input {
            border-color: var(--gray-200) !important;
            border-radius: var(--radius) !important;
            background-color: var(--white) !important;
            font-size: 0.875rem !important;
            color: var(--gray-800) !important;
        }
        .stSelectbox [data-baseweb="select"] > div:focus-within,
        .stTextInput > div > div > input:focus {
            border-color: var(--gold-500) !important;
            box-shadow: 0 0 0 3px rgba(201,168,76,0.15) !important;
        }
        .stCheckbox label {
            font-size: 0.875rem !important;
            color: var(--gray-600) !important;
        }

        /* ── Cards ────────────────────────────────────────────────────── */
        .wib-card {
            background: var(--white);
            border: 1px solid var(--gray-100);
            border-top: 3px solid var(--gold-500);
            border-radius: var(--radius-lg);
            padding: 1.5rem 1.75rem;
            box-shadow: var(--shadow-sm);
            margin-bottom: 1rem;
        }
        .wib-card h3 {
            margin-top: 0;
            font-size: 1.1rem;
            color: var(--navy-800);
        }

        /* ── Metric cards ─────────────────────────────────────────────── */
        .metric-card {
            background: var(--navy-800);
            border: 1px solid rgba(201,168,76,0.18);
            border-radius: var(--radius-lg);
            padding: 1.25rem 1.5rem;
            text-align: center;
            box-shadow: var(--shadow-sm);
            position: relative;
            overflow: hidden;
        }
        .metric-card::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 2px;
            background: linear-gradient(90deg, var(--gold-500), var(--gold-300));
        }
        .metric-card .metric-value {
            font-family: 'IBM Plex Mono', 'Courier New', monospace;
            font-size: 2.1rem;
            font-weight: 500;
            color: var(--gold-500);
            line-height: 1.1;
            letter-spacing: -0.02em;
        }
        .metric-card .metric-label {
            font-size: 0.68rem;
            color: rgba(255,255,255,0.50);
            text-transform: uppercase;
            letter-spacing: 0.12em;
            margin-top: 6px;
            font-weight: 600;
        }

        /* ── Page header (inner pages) ────────────────────────────────── */
        .wib-page-header {
            padding: 0 0 0.6rem 0;
            margin-bottom: 0.9rem;
            border-bottom: 1px solid var(--gray-100);
        }
        /* Brand identity row: WIB · Who wants to be an Investment Banker? */
        .wib-page-header .brand-identity {
            display: flex;
            align-items: baseline;
            flex-wrap: wrap;
            gap: 0 0.40rem;
            margin-bottom: 8px;
        }
        .wib-page-header .brand-mark-word {
            font-family: 'Cormorant Garamond', serif;
            font-size: 0.82rem;
            font-weight: 600;
            color: var(--gold-500);
            letter-spacing: 0.12em;
        }
        .wib-page-header .brand-sep {
            font-size: 0.72rem;
            color: rgba(201,168,76,0.42);
            font-weight: 400;
        }
        .wib-page-header .brand-fullname {
            font-family: 'Cormorant Garamond', serif;
            font-size: 0.88rem;
            font-weight: 400;
            font-style: italic;
            color: var(--gray-600);
            letter-spacing: 0.005em;
            text-transform: none !important;
        }
        .wib-page-header .page-title {
            font-family: 'Cormorant Garamond', serif;
            font-size: 2.1rem;
            font-weight: 400;
            color: var(--navy-800);
            line-height: 1.1;
            letter-spacing: -0.01em;
        }
        .wib-page-header .page-subtitle {
            font-size: 0.80rem;
            color: var(--gray-400);
            margin-top: 6px;
            font-weight: 400;
            letter-spacing: 0.01em;
        }

        /* ── Hero (home page) ────────────────────────────────────────── */
        .wib-hero {
            background: var(--navy-900);
            border-radius: var(--radius-lg);
            padding: 2rem 2.5rem;
            margin-bottom: 1.75rem;
            position: relative;
            overflow: hidden;
        }
        .wib-hero::after {
            content: '';
            position: absolute;
            bottom: 0; left: 0; right: 0;
            height: 1.5px;
            background: linear-gradient(90deg, var(--gold-500) 0%, transparent 55%);
        }
        /* Single thin gold rule above wordmark */
        .wib-hero .brand-rule { margin-bottom: 16px; }
        .wib-hero .brand-rule::after {
            content: ''; display: block;
            height: 1px; width: 38px;
            background: rgba(201,168,76,0.45);
        }
        .wib-hero .brand {
            font-family: 'EB Garamond', 'Cormorant Garamond', serif;
            font-size: 3.1rem;
            font-weight: 500;
            color: #FFFFFF;
            letter-spacing: 0.16em;
            text-indent: 0.16em;
            line-height: 1;
        }
        .wib-hero .tagline {
            font-size: 0.66rem;
            color: rgba(201,168,76,0.62);
            margin-top: 14px;
            font-weight: 400;
            letter-spacing: 0.20em;
            text-indent: 0.20em;
            text-transform: none !important;
        }

        /* ── Ticker ───────────────────────────────────────────────────── */
        .ticker-wrapper {
            background: var(--navy-950);
            border: 1px solid rgba(201,168,76,0.14);
            padding: 7px 0;
            overflow: hidden;
            border-radius: var(--radius);
            margin-bottom: 1.5rem;
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.76rem;
            font-weight: 400;
        }
        .ticker-inner {
            display: inline-block;
            white-space: nowrap;
            animation: ticker-scroll 34s linear infinite;
        }
        @keyframes ticker-scroll {
            0%   { transform: translateX(100%); }
            100% { transform: translateX(-100%); }
        }
        .ticker-item { margin-right: 3.5rem; color: rgba(255,255,255,0.55); }
        .ticker-item strong { color: var(--white); font-weight: 500; }
        .ticker-up   { color: #4ADE80; }
        .ticker-down { color: #F87171; }

        /* ── Progress bar ─────────────────────────────────────────────── */
        .stProgress > div > div > div > div {
            background: linear-gradient(90deg, var(--navy-700), var(--gold-500)) !important;
        }

        /* ── Question card wrapper ────────────────────────────────────── */
        .question-card {
            background: var(--white);
            border: 1px solid var(--gray-100);
            border-radius: var(--radius-lg);
            padding: 1.5rem 1.75rem 1.25rem 1.75rem;
            max-width: 820px;
            margin-bottom: 1rem;
            box-shadow: var(--shadow-xs);
            font-size: 0.95rem;
            line-height: 1.7;
            color: var(--gray-800);
        }
        .question-card strong, .question-card b {
            color: var(--navy-800);
            font-weight: 600;
        }

        /* ── Answer section label ──────────────────────────────────────── */
        .answer-label {
            font-size: 0.75rem;
            font-weight: 600;
            color: var(--gray-500);
            letter-spacing: 0.03em;
            margin-bottom: 0.5rem;
            margin-top: 0.25rem;
        }

        /* ── Progress label ────────────────────────────────────────────── */
        .progress-label {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.78rem;
            font-weight: 500;
            color: var(--gray-400);
            letter-spacing: 0.04em;
            margin-bottom: 0.4rem;
        }

        /* ── Answer feedback ──────────────────────────────────────────── */
        .answer-correct {
            background: var(--success-bg);
            border: 1px solid rgba(27,158,92,0.25);
            border-left: 4px solid var(--success);
            border-radius: var(--radius);
            padding: 0.85rem 1.2rem;
            color: var(--success);
            font-weight: 600;
            font-size: 0.875rem;
        }
        .answer-wrong {
            background: var(--error-bg);
            border: 1px solid rgba(204,51,51,0.20);
            border-left: 4px solid var(--error);
            border-radius: var(--radius);
            padding: 0.85rem 1.2rem;
            color: var(--error);
            font-weight: 600;
            font-size: 0.875rem;
        }
        .explanation-box {
            background: var(--gray-50);
            border: 1px solid var(--gray-100);
            border-left: 3px solid var(--gold-500);
            border-radius: var(--radius);
            padding: 1rem 1.25rem;
            margin-top: 0.75rem;
            font-size: 0.86rem;
            line-height: 1.68;
            color: var(--gray-600);
            word-wrap: break-word;
        }
        .explanation-box table {
            border-collapse: collapse;
            margin: 0.5rem 0;
        }
        .explanation-box th, .explanation-box td {
            border: 1px solid var(--gray-100);
            padding: 0.35rem 0.6rem;
            text-align: left;
        }
        .explanation-label {
            font-size: 0.68rem;
            font-weight: 700;
            color: var(--gold-500);
            text-transform: uppercase;
            letter-spacing: 0.12em;
            margin-top: 0.75rem;
            margin-bottom: 0.15rem;
        }

        /* ── Section header ───────────────────────────────────────────── */
        .section-header {
            font-family: 'Cormorant Garamond', serif;
            font-size: 1.35rem;
            font-weight: 600;
            color: var(--navy-800);
            letter-spacing: -0.01em;
            padding-bottom: 8px;
            border-bottom: 1px solid var(--gray-100);
            margin-bottom: 1.25rem;
            position: relative;
        }
        .section-header::after {
            content: '';
            display: block;
            width: 36px;
            height: 2px;
            background: var(--gold-500);
            position: absolute;
            bottom: -1px;
            left: 0;
        }

        /* ── Badges ───────────────────────────────────────────────────── */
        .topic-badge {
            display: inline-block;
            background: var(--navy-100);
            color: var(--navy-800);
            border: 1px solid rgba(12,29,58,0.10);
            border-radius: var(--radius-sm);
            padding: 2px 8px;
            font-size: 0.70rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            margin-right: 5px;
        }
        .difficulty-easy   { background: var(--success-bg);  color: var(--success); border-radius: var(--radius-sm); padding: 2px 8px; font-size: 0.70rem; font-weight: 600; border: 1px solid rgba(13,94,53,0.15); }
        .difficulty-medium { background: #FFF8E8; color: #7A5C00; border-radius: var(--radius-sm); padding: 2px 8px; font-size: 0.70rem; font-weight: 600; border: 1px solid rgba(122,92,0,0.15); }
        .difficulty-hard   { background: var(--error-bg);    color: var(--error);   border-radius: var(--radius-sm); padding: 2px 8px; font-size: 0.70rem; font-weight: 600; border: 1px solid rgba(139,28,28,0.15); }

        /* ── Flashcard ────────────────────────────────────────────────── */
        .flashcard-front {
            background: var(--navy-800);
            border-radius: var(--radius-lg);
            padding: 2.5rem 2rem;
            min-height: 180px;
            display: flex;
            align-items: center;
            justify-content: center;
            text-align: center;
            box-shadow: var(--shadow-md);
            position: relative;
            overflow: hidden;
        }
        .flashcard-front::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 2px;
            background: linear-gradient(90deg, var(--gold-500), var(--gold-300));
        }
        .flashcard-front .concept {
            font-family: 'Cormorant Garamond', serif;
            font-size: 1.8rem;
            font-weight: 600;
            color: var(--gold-500);
            line-height: 1.2;
        }
        .flashcard-back {
            background: var(--white);
            border: 1px solid var(--gray-100);
            border-top: 3px solid var(--gold-500);
            border-radius: var(--radius-lg);
            padding: 1.75rem 2rem;
            box-shadow: var(--shadow-sm);
        }
        .formula-box {
            background: var(--gray-50);
            border: 1px solid var(--gray-100);
            color: var(--navy-800);
            font-family: 'IBM Plex Mono', monospace;
            border-radius: var(--radius);
            padding: 0.75rem 1rem;
            font-size: 0.9rem;
            margin-top: 0.75rem;
            letter-spacing: -0.01em;
        }

        /* ── Flashcard rating buttons — colour-coded outcome ──────────────
           The .fc-rate-row marker wraps the next horizontal block (3 columns):
           col1 = "I knew it" (green), col2 = "Study more" (amber), col3 = Skip.
           Centred labels + semantic colours give an instant visual read. */
        .fc-rate-row + div [data-testid="stHorizontalBlock"] .stButton > button {
            text-align: center !important;
            justify-content: center !important;
            font-weight: 600 !important;
        }
        .fc-rate-row + div [data-testid="stHorizontalBlock"] .stButton > button p {
            text-align: center !important;
            justify-content: center !important;
        }
        /* col 1 — I knew it → success green */
        .fc-rate-row + div [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"]:nth-of-type(1) .stButton > button {
            background: var(--success-bg) !important;
            color: var(--success) !important;
            border: 1px solid rgba(27,158,92,0.35) !important;
            border-left: 3px solid var(--success-border) !important;
        }
        .fc-rate-row + div [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"]:nth-of-type(1) .stButton > button:hover {
            background: #DCF1E7 !important;
            color: var(--success) !important;
        }
        .fc-rate-row + div [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"]:nth-of-type(1) .stButton > button p { color: var(--success) !important; }
        /* col 2 — Study more → amber / needs-work */
        .fc-rate-row + div [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"]:nth-of-type(2) .stButton > button {
            background: #FFF8E8 !important;
            color: #8A6400 !important;
            border: 1px solid rgba(122,92,0,0.30) !important;
            border-left: 3px solid #E0A800 !important;
        }
        .fc-rate-row + div [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"]:nth-of-type(2) .stButton > button:hover {
            background: #FBEFD0 !important;
            color: #8A6400 !important;
        }
        .fc-rate-row + div [data-testid="stHorizontalBlock"]
            > [data-testid="stColumn"]:nth-of-type(2) .stButton > button p { color: #8A6400 !important; }

        /* ── Data tables (dataframe) ──────────────────────────────────── */
        .dataframe thead tr th {
            background-color: var(--navy-800) !important;
            color: var(--gold-500) !important;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.07em;
            text-transform: uppercase;
        }
        .dataframe tbody tr:nth-child(even) { background-color: var(--gray-25); }
        .dataframe tbody tr:hover { background-color: var(--gold-100) !important; }

        /* Markdown tables in question text */
        [data-testid="stMarkdownContainer"] table {
            border-collapse: collapse;
            width: auto;
            margin: 0.75rem 0 1rem 0;
            font-family: 'Inter', sans-serif;
            font-size: 0.84rem;
            border-radius: var(--radius);
            overflow: hidden;
            border: 1px solid var(--gray-200);
            box-shadow: var(--shadow-xs);
        }
        [data-testid="stMarkdownContainer"] table th {
            background-color: var(--navy-800) !important;
            color: var(--gold-500) !important;
            padding: 8px 16px;
            font-weight: 700;
            font-size: 0.75rem;
            letter-spacing: 0.05em;
            text-transform: uppercase;
        }
        [data-testid="stMarkdownContainer"] table td {
            border-bottom: 1px solid var(--gray-100);
            padding: 7px 16px;
            background-color: var(--white);
            color: var(--gray-800);
        }
        [data-testid="stMarkdownContainer"] table tr:last-child td { border-bottom: none; }
        [data-testid="stMarkdownContainer"] table tr:nth-child(even) td { background-color: var(--gray-25); }

        /* ── Pass / Fail banners ──────────────────────────────────────── */
        .pass-banner {
            background: var(--success-bg);
            border: 1px solid rgba(27,158,92,0.25);
            border-top: 3px solid var(--success);
            color: var(--success);
            text-align: center;
            padding: 1.5rem 2rem;
            border-radius: var(--radius-lg);
            font-family: 'Cormorant Garamond', serif;
            font-size: 1.8rem;
            font-weight: 700;
        }
        .fail-banner {
            background: var(--error-bg);
            border: 1px solid rgba(204,51,51,0.20);
            border-top: 3px solid var(--error);
            color: var(--error);
            text-align: center;
            padding: 1.5rem 2rem;
            border-radius: var(--radius-lg);
            font-family: 'Cormorant Garamond', serif;
            font-size: 1.8rem;
            font-weight: 700;
        }

        /* ── Help button (? popover) ──────────────────────────────────── */
        .wib-help-wrap,
        .st-key-wib_help {
            display: flex;
            justify-content: flex-end;
            align-items: flex-start;
            padding-top: 0.6rem;
        }
        .st-key-wib_help button,
        .wib-help-wrap button[kind="secondary"],
        .wib-help-wrap button {
            border-radius: 50% !important;
            width: 2rem !important;
            height: 2rem !important;
            min-height: 2rem !important;
            padding: 0 !important;
            font-size: 0.82rem !important;
            font-weight: 700 !important;
            background: var(--navy-100) !important;
            color: var(--navy-600) !important;
            border: 1.5px solid rgba(12,29,58,0.18) !important;
            line-height: 1 !important;
            box-shadow: none !important;
            transition: background 0.15s, color 0.15s, border-color 0.15s !important;
        }
        .st-key-wib_help button:hover,
        .wib-help-wrap button:hover {
            background: var(--navy-700) !important;
            color: #fff !important;
            border-color: var(--navy-700) !important;
        }

        /* ── Responsive ───────────────────────────────────────────────── */
        @media (max-width: 768px) {
            .wib-hero .brand { font-size: 2.4rem; letter-spacing: 0.12em; text-indent: 0.12em; }
            .wib-hero .tagline { font-size: 0.70rem; }
            .metric-card .metric-value { font-size: 1.7rem; }
            .metric-card { padding: 0.85rem 0.7rem; }
            .wib-page-header .page-title { font-size: 1.65rem; }
            .wib-page-header .brand-fullname { font-size: 0.80rem; }

            /* Quiz / question options — full width stacked on mobile */
            .question-option {
                padding: 0.75rem 0.9rem;
                font-size: 0.9rem;
            }

            /* Flashcard front/back — tighter padding */
            .flashcard-front, .flashcard-back {
                padding: 1.4rem 1.1rem;
                min-height: 160px;
            }

            /* Pass/fail banner — fit on small screen */
            .pass-banner, .fail-banner {
                font-size: 1.2rem;
                padding: 1rem 1.2rem;
            }

            /* Topic badge wraps gracefully */
            .topic-badge {
                font-size: 0.68rem;
                padding: 0.22rem 0.55rem;
            }

            /* Study content — reduce side padding */
            .study-content {
                padding: 1rem 0.9rem;
            }

            /* Keep the "?" help button on the title row (columns stack on a phone) */
            .st-key-wib_header [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
            .st-key-wib_header [data-testid="stColumn"]:first-child { flex: 1 1 auto !important; min-width: 0 !important; width: auto !important; }
            .st-key-wib_header [data-testid="stColumn"]:last-child { flex: 0 0 auto !important; min-width: 2.2rem !important; width: auto !important; }

            /* Less empty space above the page title on a phone */
            .main .block-container,
            [data-testid="stMainBlockContainer"] {
                padding-top: 1.25rem !important;
                padding-bottom: 6rem !important;
            }

            /* Larger touch targets for all buttons on mobile */
            .stButton > button {
                min-height: 52px !important;
                padding: 0.8rem 1.1rem !important;
                font-size: 0.95rem !important;
            }

            /* Metric cards: 5-across is unreadable on a phone. Reflow any
               horizontal block that holds metric cards to 2 per row so the
               value stays legible. We target the block via :has(). */
            [data-testid="stHorizontalBlock"]:has(.metric-card) {
                flex-wrap: wrap !important;
                gap: 0.5rem !important;
            }
            [data-testid="stHorizontalBlock"]:has(.metric-card)
                > [data-testid="stColumn"] {
                flex: 0 0 calc(50% - 0.25rem) !important;
                min-width: calc(50% - 0.25rem) !important;
                width: calc(50% - 0.25rem) !important;
            }
        }

        @media (max-width: 480px) {
            .wib-hero .brand { font-size: 2rem; }
            .metric-card .metric-value { font-size: 1.5rem; }
            .metric-card .metric-label { font-size: 0.65rem; }
        }

        </style>
        """,
        unsafe_allow_html=True,
    )
    _hide_toolbar_js()


def _hide_toolbar_js():
    """
    Hide the Streamlit Cloud toolbar (Fork / Favourite / Share) and expose
    the sidebar reopen toggle at a fixed position below the toolbar zone.

    Key invariant: the sidebar reopen toggle only exists in the header when
    the sidebar is CLOSED. When the sidebar is OPEN the toggle lives inside
    the sidebar itself, and btn[0] in the header becomes a Fork/Share button.
    We must check sidebar state before touching any button, otherwise the
    MutationObserver re-fires after every sidebar interaction and repositions
    the wrong button.
    """
    run_js(
        """
        <script>
        (function() {
            function fix() {
                try {
                    var doc = window.parent.document;
                    var header = doc.querySelector('header[data-testid="stHeader"]');
                    if (!header) return;

                    // Step 1 — always keep the whole header invisible.
                    header.style.setProperty('visibility', 'hidden', 'important');

                    // Step 2 — determine whether the sidebar is currently open.
                    // The sidebar element is always in the DOM; its width collapses to 0
                    // (or near 0) when it is closed.
                    var sidebar = doc.querySelector('section[data-testid="stSidebar"]');
                    var sidebarOpen = sidebar && sidebar.getBoundingClientRect().width > 80;

                    if (sidebarOpen) {
                        // Sidebar is open: the reopen toggle is inside the sidebar, NOT in
                        // the header. btn[0] in the header is a Fork/Share button — do not
                        // touch it. Nothing more to do.
                        return;
                    }

                    // Step 3 — sidebar is closed: find the reopen toggle.
                    // Priority 1: look for the Streamlit-specific container testid.
                    var toggleEl = null;
                    var container = header.querySelector('[data-testid="stSidebarCollapsedControl"]');
                    if (container) {
                        toggleEl = container.querySelector('button') || container;
                    }

                    // Priority 2: leftmost button in the header (toggle is always left-
                    // aligned; Fork/Share buttons are right-aligned at x > 500px).
                    if (!toggleEl) {
                        var btns = header.querySelectorAll('button');
                        var best = null, bestX = Infinity;
                        for (var i = 0; i < btns.length; i++) {
                            var x = btns[i].getBoundingClientRect().left;
                            if (x < bestX) { bestX = x; best = btns[i]; }
                        }
                        // Only accept a button that is genuinely on the left side.
                        if (best && bestX < 300) toggleEl = best;
                    }

                    if (!toggleEl) return;  // No toggle found — leave as-is.

                    // Step 4 — reposition the toggle.
                    // On mobile (viewport < 768 px) the toggle sits at the bottom-left
                    // as a FAB: it stays below the readable content and is reachable
                    // with the thumb.  On desktop it stays just below the toolbar zone.
                    var isMobile = window.parent.innerWidth < 768;
                    toggleEl.style.setProperty('position', 'fixed', 'important');
                    toggleEl.style.setProperty('z-index', '2147483647', 'important');
                    toggleEl.style.setProperty('visibility', 'visible', 'important');
                    toggleEl.style.setProperty('pointer-events', 'auto', 'important');

                    if (isMobile) {
                        toggleEl.style.setProperty('top',    'auto',    'important');
                        toggleEl.style.setProperty('bottom', '1.75rem', 'important');
                        toggleEl.style.setProperty('left',   '1rem',    'important');
                        toggleEl.style.setProperty('right',  'auto',    'important');
                        // FAB styling: circular, elevated — matches standard mobile UX
                        toggleEl.style.setProperty('width',         '44px',   'important');
                        toggleEl.style.setProperty('height',        '44px',   'important');
                        toggleEl.style.setProperty('min-height',    '44px',   'important');
                        toggleEl.style.setProperty('border-radius', '50%',    'important');
                        toggleEl.style.setProperty('box-shadow',
                            '0 4px 14px rgba(7,20,38,0.22), 0 1px 4px rgba(7,20,38,0.14)',
                            'important');
                        toggleEl.style.setProperty('background', '#0C1D3A', 'important');
                        toggleEl.style.setProperty('border',     'none',    'important');
                        toggleEl.style.setProperty('padding',    '0',       'important');
                        toggleEl.style.setProperty('display',    'flex',    'important');
                        toggleEl.style.setProperty('align-items',     'center', 'important');
                        toggleEl.style.setProperty('justify-content', 'center', 'important');
                        toggleEl.style.setProperty('color', '#C9A84C', 'important');
                        toggleEl.setAttribute('aria-label', 'Open navigation menu');
                        toggleEl.setAttribute('title', 'Menu');
                    } else {
                        toggleEl.style.setProperty('top',    '6rem',   'important');
                        toggleEl.style.setProperty('bottom', 'auto',   'important');
                        toggleEl.style.setProperty('left',   '3.5rem', 'important');
                        toggleEl.style.setProperty('right',  'auto',   'important');
                    }

                    // Make all descendants visible (visibility is inherited from header).
                    // We do NOT walk up to ancestors — siblings (Fork/Share) share the
                    // same parent and would inherit visibility:visible from it.
                    var desc = toggleEl.querySelectorAll('*');
                    for (var i = 0; i < desc.length; i++) {
                        desc[i].style.setProperty('visibility', 'visible', 'important');
                        desc[i].style.setProperty('pointer-events', 'auto', 'important');
                        if (isMobile) {
                            desc[i].style.setProperty('color', '#C9A84C', 'important');
                        }
                    }
                } catch(e) {}

                // Hide Streamlit Cloud viewer badge + fork link in the outer page.
                // These are rendered outside ~/+/ so visibility:hidden on the header
                // doesn't reach them. window.top = the outer wib-cfa.streamlit.app page.
                try {
                    var topDoc = window.top.document;
                    if (!topDoc.getElementById('wib-outer-css')) {
                        var outerStyle = topDoc.createElement('style');
                        outerStyle.id = 'wib-outer-css';
                        outerStyle.textContent =
                            '[class*="viewerBadge"],[class*="ViewerBadge"]' +
                            '{display:none!important}' +
                            'a[href*="share.streamlit"],a[href*="/app/fork"]' +
                            '{display:none!important}';
                        topDoc.head.appendChild(outerStyle);
                    }
                } catch(e2) {}
            }

            // ── Auto-close sidebar on page navigation ──────────────────────
            // st.page_link renders an <a> tag. When the sidebar is open and the
            // user taps a nav link, close the sidebar first so the destination
            // page (initial_sidebar_state="collapsed") doesn't keep it pinned
            // open. We click Streamlit's own collapse control inside the sidebar.
            function closeSidebarIfOpen() {
                try {
                    var doc = window.parent.document;
                    var sidebar = doc.querySelector('section[data-testid="stSidebar"]');
                    if (!sidebar) return;
                    var isOpen = sidebar.getBoundingClientRect().width > 80;
                    if (!isOpen) return;
                    // Streamlit's collapse button lives inside the open sidebar.
                    var closeBtn = sidebar.querySelector(
                        '[data-testid="stSidebarCollapseButton"] button, '
                        + 'button[data-testid="stSidebarCollapseButton"], '
                        + 'button[aria-label*="lose"], button[aria-label*="ollapse"]'
                    );
                    if (closeBtn) { closeBtn.click(); return; }
                    // Fallback: leftmost button in the header zone (the toggle).
                    var header = doc.querySelector('header[data-testid="stHeader"]');
                    if (header) {
                        var btns = header.querySelectorAll('button');
                        for (var i = 0; i < btns.length; i++) {
                            if (btns[i].getBoundingClientRect().left < 300) {
                                btns[i].click();
                                return;
                            }
                        }
                    }
                    // Last resort: first button inside the sidebar.
                    var sbBtns = sidebar.querySelectorAll('button');
                    if (sbBtns.length > 0) sbBtns[0].click();
                } catch(e) {}
            }

            try {
                var navDoc = window.parent.document;
                if (!navDoc._wibNavClose) {
                    navDoc._wibNavClose = true;
                    navDoc.addEventListener('click', function(e) {
                        var link = e.target.closest(
                            '[data-testid="stPageLink"] a, a[data-testid="stPageLink-NavLink"]'
                        );
                        if (link) { closeSidebarIfOpen(); }
                    }, true);
                }
            } catch(e) {}

            // Two-timer scheduler: runs fix() at 100ms (instant changes) AND
            // 600ms (after the ~300ms sidebar CSS transition finishes).
            // A single debounce at 150ms fires mid-animation and sees the
            // sidebar as still-open, so the toggle never gets repositioned.
            function schedule() {
                if (_t1) clearTimeout(_t1);
                if (_t2) clearTimeout(_t2);
                _t1 = setTimeout(fix, 100);
                _t2 = setTimeout(fix, 600);
            }
            var _t1 = null, _t2 = null;

            // Initial runs to catch Streamlit's deferred rendering.
            [100, 400, 900, 2000, 4000].forEach(function(d) { setTimeout(fix, d); });

            // Watch for DOM mutations (buttons appear/disappear, page navigations).
            try {
                var obs = new MutationObserver(schedule);
                obs.observe(window.parent.document.body, { childList: true, subtree: true });
                // Also watch sidebar attributes — catches class/style changes at the
                // end of the CSS open/close transition (no childList event fires then).
                var sbEl = window.parent.document.querySelector('section[data-testid="stSidebar"]');
                if (sbEl) obs.observe(sbEl, { attributes: true });
            } catch(e) {}

            // Health ping every 2 min — keeps CDN/proxy from dropping idle connections
            setInterval(function() {
                try { fetch('/_stcore/health').catch(function(){}); } catch(e) {}
            }, 120000);
        })();
        </script>
        """
    )


# ── Component helpers ─────────────────────────────────────────────────────────

# Original logo — kept verbatim, referenced as "logo initial" if rollback needed.
_SIDEBAR_BRAND_ORIGINAL = """
<div style="font-family:'Cormorant Garamond',Georgia,serif;font-size:1.9rem;font-weight:700;color:#C9A84C;letter-spacing:5px;line-height:1;">WIB</div>
<div style="font-size:0.63rem;color:rgba(255,255,255,0.38);letter-spacing:0.20em;text-transform:uppercase;margin-top:4px;font-weight:600;">CFA Level I</div>
"""

_SIDEBAR_BRAND = """
<div style="padding:4px 0 12px 0;">
  <div style="height:1px;width:30px;background:rgba(201,168,76,0.45);margin-bottom:13px;"></div>
  <div style="font-family:'EB Garamond','Cormorant Garamond',Georgia,serif;font-size:1.72rem;font-weight:500;color:#FFFFFF;letter-spacing:0.16em;text-indent:0.16em;line-height:1;">WIB</div>
  <div style="height:1px;background:linear-gradient(90deg,rgba(201,168,76,0.50) 0%,transparent 80%);margin:10px 0 8px 0;"></div>
  <div style="font-family:'Inter',sans-serif;font-size:0.52rem;color:rgba(201,168,76,0.62);letter-spacing:0.22em;text-indent:0.22em;text-transform:uppercase;font-weight:500;">CFA &middot; Level I</div>
</div>
"""


def render_sidebar_brand():
    """Inject the WIB brand mark inside st.sidebar context."""
    st.markdown(_SIDEBAR_BRAND, unsafe_allow_html=True)


def render_sidebar_user(username: str) -> None:
    """Display pseudo in sidebar — call inside st.sidebar context."""
    st.markdown(
        f'<div style="font-size:0.85rem;font-weight:600;color:rgba(255,255,255,0.90);'
        f'letter-spacing:0.02em;">{username}</div>',
        unsafe_allow_html=True,
    )


def render_hero(subtitle: str = "Who wants to be an Investment Banker?"):
    """Full hero banner — home page only."""
    st.markdown(
        f"""
        <div class="wib-hero">
            <div class="brand-rule"></div>
            <div class="brand">WIB</div>
            <div class="tagline" style="text-transform:none!important">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(title: str, subtitle: str = "", help_text: str = ""):
    """Refined page header for inner pages. Pass help_text to show a ? popover."""
    sub_html = f'<div class="page-subtitle">{subtitle}</div>' if subtitle else ""
    header_html = f"""
        <div class="wib-page-header">
            <div class="brand-identity">
                <span class="brand-mark-word">WIB</span>
                <span class="brand-sep">&middot;</span>
                <span class="brand-fullname" style="text-transform:none!important">Who wants to be an Investment Banker?</span>
            </div>
            <div class="page-title">{title}</div>
            {sub_html}
        </div>
        """
    if help_text:
        with st.container(key="wib_header"):
            col_h, col_btn = st.columns([20, 1], vertical_alignment="top")
            with col_h:
                st.markdown(header_html, unsafe_allow_html=True)
            with col_btn:
                with st.container(key="wib_help"):
                    with st.popover("?", help="How this page works"):
                        st.markdown(help_text)
    else:
        st.markdown(header_html, unsafe_allow_html=True)


_OPTION_CSS = {
    # chosen but not yet confirmed (quiz, diagnostic) or chosen (exam)
    "selected": "background-color:#FBF3DC!important;border-color:#C9A84C!important;"
                "border-left:4px solid #C9A84C!important;color:#0B2545!important;font-weight:600!important;",
    "correct": "background-color:#E6F4EC!important;border-color:#1B7F4F!important;"
               "border-left:4px solid #1B7F4F!important;color:#0F4D2F!important;opacity:1!important;font-weight:600!important;",
    "wrong": "background-color:#FBE9E9!important;border-color:#B52B2B!important;"
             "border-left:4px solid #B52B2B!important;color:#7A1D1D!important;opacity:1!important;font-weight:600!important;",
    "neutral": "opacity:0.6!important;",
}


def style_options(states: dict) -> None:
    """Colour answer buttons by state. states: widget key -> selected|correct|wrong|neutral.
    Streamlit puts a st-key-<key> class on the container of every keyed widget."""
    # div.st-key-x .stButton > button:disabled outranks the generic disabled rule
    # (.stButton > button:disabled, opacity 0.38) that would otherwise fade the colours.
    css = "".join(
        f"div.st-key-{k} .stButton > button,div.st-key-{k} .stButton > button:disabled,"
        f"div.st-key-{k} .stButton > button:hover{{{_OPTION_CSS[v]}}}"
        f"div.st-key-{k} .stButton > button p{{color:inherit!important}}"
        for k, v in states.items() if v in _OPTION_CSS
    )
    if css:
        st.html(f"<style>{css}</style>")


def render_ticker():
    st.markdown(
        """
        <div class="ticker-wrapper">
          <div class="ticker-inner">
            <span class="ticker-item">CAC 40 &nbsp;<strong>5,234</strong>&nbsp;<span class="ticker-up">&#9650; 1.2%</span></span>
            <span class="ticker-item">S&amp;P 500 &nbsp;<strong>5,678</strong>&nbsp;<span class="ticker-up">&#9650; 0.8%</span></span>
            <span class="ticker-item">EUR/USD &nbsp;<strong>1.0823</strong>&nbsp;<span class="ticker-down">&#9660; 0.1%</span></span>
            <span class="ticker-item">Brent Crude &nbsp;<strong>$82.4</strong>&nbsp;<span class="ticker-down">&#9660; 0.3%</span></span>
            <span class="ticker-item">10Y UST &nbsp;<strong>4.35%</strong>&nbsp;<span class="ticker-up">&#9650; 2bp</span></span>
            <span class="ticker-item">Gold &nbsp;<strong>$2,318</strong>&nbsp;<span class="ticker-up">&#9650; 0.5%</span></span>
            <span class="ticker-item">USD/JPY &nbsp;<strong>154.2</strong>&nbsp;<span class="ticker-down">&#9660; 0.2%</span></span>
            <span class="ticker-item">DAX &nbsp;<strong>18,450</strong>&nbsp;<span class="ticker-up">&#9650; 0.6%</span></span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def metric_card(value: str, label: str) -> str:
    return f"""
    <div class="metric-card">
        <div class="metric-value">{value}</div>
        <div class="metric-label">{label}</div>
    </div>
    """
