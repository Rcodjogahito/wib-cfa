# Full check of classic questions against the source (session 74)

Batches 51 to 79 hold classic questions with **no known defect**
(`defect.categories = ["full_check"]`). They were reviewed in text only in an
earlier phase. Your job is to compare each one with its source page image and
confirm it or correct it. Follow `INSTRUCTIONS.md` for everything (verdicts,
key rules, text rules, output format), with these additions.

## What to check, for each question

1. Stem: same question as the source, complete, with every exhibit or data
   table the question needs.
2. Options A, B, C: same as the source, in the same order (or the key follows
   the production order).
3. Key: production key = source key, and your own derivation agrees
   (recompute every number; apply the rule for conceptual items).
4. Explanation: it belongs to this question and agrees with the key.

Verdict `no_defect` when all four hold. Report only real defects: a wrong key,
an explanation of another question or one that contradicts the key, missing
data, missing or garbled words that change the meaning or block reading.
Do not "fix" spacing, punctuation, capitalisation, a missing final period,
or Markdown layout that already reads correctly. When a fix is needed, the
patch follows `INSTRUCTIONS.md` (word for word from the source).

## Finding the source page

- `pages` lists PNG renders of the matched page and its neighbours: open them.
  Kaplan and UWorld answers may sit in the "... Answers.pdf" next to the
  question PDF; Extra_QB answers are at the end of `EXTRA 700 MCQs.pdf`.
- CFA_WEB items have no `pages`: use `cfaweb.cache_file` and `cfaweb.cache_n`.
  These PDFs are scans without text: render pages and read them.
  - `Equity,_Ethics.json` -> `D:/CLAUDE/Projet CFA/CFA L1/3. QB CFA WEB PAID-1000 MCQs/Equity, Ethics.pdf`
  - `AI,_Corporate,_Deriv,_Eco.json` -> `.../3. QB CFA WEB PAID-1000 MCQs/AI, Corporate, Deriv, Eco.pdf`
  - other QB caches: the PDF of the same name in that folder (underscores -> spaces)
  - `MOCK_n_SSk_ANS.json` -> `D:/CLAUDE/Projet CFA/CFA L1/9. CFA WEB MOCKS-900 MCQs/MOCK n SSk ANS.pdf`
    (question paper: `MOCK n SSk.pdf`)
  Questions are printed "Question N of M" and answers "Answer N of M"; jump
  through the PDF by rendering a few pages and bisecting on N. Other batch
  files (`data/classic_fix/batches/*.json`) list `source_pdfs` page indexes of
  neighbouring questions of the same PDF, which helps to jump close.
- No source info at all: `render_page.py "<pdf>" --find "words of the stem"` on
  the likely PDF of that source (text PDFs only). If the question cannot be
  found after a reasonable search, and it shows no defect by itself (stem,
  options, key and explanation consistent, key recomputed), verdict
  `no_defect` with `reason: "source not found; internally consistent, key
  recomputed"`. If it shows a defect and cannot be found, `unfixable`.

Render pages with:

    cd "D:/CLAUDE/Projet CFA/wib-cfa"
    python scripts/classic_fix/render_page.py "<pdf>" 41 42

## Final reply

Counts per verdict; every key change with its one-line derivation; every
`fixed` item in one line (what changed); items whose source was not found;
anything you were unsure about.
