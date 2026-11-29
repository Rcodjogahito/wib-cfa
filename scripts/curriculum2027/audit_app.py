"""
Visual audit of imported 2027 questions, rendered with the app's own functions.

  WIB_FORCE_SQLITE=1 WIB_SQLITE_PATH=<db> streamlit run scripts/curriculum2027/audit_app.py
  then open ?topic=Equities&lm=6   (or ?ref=V05-LM06-QS-001)

Local tool only (not part of the deployed pages).
"""

import json
import os
import sqlite3
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from src.styles import inject_styles, option_label, render_explanation, render_question  # noqa: E402

st.set_page_config(page_title="Audit 2027", layout="wide")
inject_styles()

conn = sqlite3.connect(os.environ["WIB_SQLITE_PATH"])
conn.row_factory = sqlite3.Row
qp = st.query_params
if "ref" in qp:
    rows = conn.execute("SELECT * FROM questions WHERE source_ref=?", (qp["ref"],)).fetchall()
else:
    rows = conn.execute(
        "SELECT * FROM questions WHERE universe='2027' AND topic=? AND module_no=? ORDER BY source_ref",
        (qp.get("topic", "Quantitative Methods"), int(qp.get("lm", 1)))).fetchall()

st.markdown(f"<div id='audit-count'>{len(rows)}</div>", unsafe_allow_html=True)
for r in rows:
    meta = json.loads(r["meta"])
    st.markdown(f"<div class='audit-ref'>{r['source_ref']} · {meta['block_title']} #{meta['number']} "
                f"· PDF p.{r['source_page']}</div>", unsafe_allow_html=True)
    render_question(r["question_en"])
    for letter, key in (("A", "option_a"), ("B", "option_b"), ("C", "option_c")):
        mark = "✓  " if letter == r["correct_answer"] else ""
        st.button(f"{mark}{letter}.  {option_label(r[key])}", key=f"{r['source_ref']}_{letter}",
                  width="stretch", disabled=True)
    render_explanation([r["explanation_en"]])
    st.markdown("---")
