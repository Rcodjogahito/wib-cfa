# Correction of defective classic questions (WIB CFA, session 71)

You check a batch of multiple-choice questions from the WIB "classic" bank. An
earlier review flagged each one with a defect (`defect.categories`,
`defect.reason`, `defect.answer_doubt`). Your job: compare each question with its
**source document** and propose an exact correction, or say that it cannot be
fixed. Reliability matters more than speed. A wrong correction is worse than no
correction: when in doubt, choose `unfixable`.

## Input

Your batch file (`data/classic_fix/batches/batch_NN.json`) lists questions with:
- the current production fields: `question_en`, `option_a`, `option_b`,
  `option_c`, `correct_answer`, `explanation_en`, `topic`, `source`;
- `defect`: what the earlier review found;
- `pages`: PNG renders of the source pages (the matched page, the one before and
  the two after). **Open them with the Read tool and look at them.** For CFA_WEB
  mocks, the answer-key page and the question-paper page may both be listed.
- `source_pdf` + `source_page_idx` (or `source_pdfs`): to render other pages:

      cd "D:/CLAUDE/Projet CFA/wib-cfa"
      python scripts/classic_fix/render_page.py "<pdf>" 41 42
      python scripts/classic_fix/render_page.py "<pdf>" --find "words of the stem"

  Use this when an exhibit, a shared case (item set), the options or the answer
  sit on another page (Kaplan keeps answers in a separate "... Answers.pdf" in the
  same folder; open it if needed).
- `cfaweb`: for CFA_WEB, an earlier machine transcription of the source
  (`cache_stem`, `cache_correct`, `cache_expl`). It can contain OCR errors: the
  page image is the reference.
- No `pages` at all: the source could not be located (already searched in an
  earlier session). Answer `unfixable` unless the defect is purely a text glitch
  that the question itself proves (for example a word split by a stray space).

## Decide, for each question

1. Find the question in the source pages (stem, options, key, explanation).
   If you cannot find it after looking at the provided pages and a reasonable
   search, verdict `unfixable` with `reason: "not found in source"`.
2. Compare field by field with production.
3. Verdicts:
   - `fixed`: you give the corrected fields in `patch`. Every corrected text is
     transcribed from the source, word for word (fix only obvious extraction
     glitches such as "alternativeinvestments" → "alternative investments").
     Only fields you change go in `patch`.
   - `no_defect`: the production question matches the source and is correct;
     the earlier flag was wrong. Say why.
   - `unfixable`: cannot be made correct and self-contained from the source
     (data never given, source itself garbled or contradictory, needs a
     figure that cannot be put in text, not found). It will be hidden from the
     bank, not deleted.

## Rules for the answer key (`correct_answer`)

- Change the key only when **both** the source key **and** your own
  independent derivation (recompute numbers, apply the rule) give the new
  letter. Write the derivation in `evidence`.
- Printed-letter slip: if the source's printed key contradicts the source's
  **own explanation**, and that explanation agrees with your independent
  derivation and points to exactly one option, use the letter of that option:
  verdict `fixed`, and say "source key slip" in `reason`.
- Otherwise, if your derivation disagrees with the source key, or two options
  are true, or none is, do not choose a key yourself: verdict `unfixable`,
  explain.
- If options are reordered in production versus the source, the key must
  follow the production order of the options you output.

## Rules for texts

- Missing data (exhibit, table, case facts): add it to `question_en`,
  transcribed from the source, before the question sentence, so the question
  is self-contained. Keep the question sentence as the **first line** (the app
  shows the first line in bold): put the question sentence first, then a blank
  line, then the data. If the source puts the data first, use: first line =
  the question sentence, then the data.
- Tables: Markdown pipe tables with a header row and a `| --- |` separator,
  a blank line before and after.
- Shared case (item set): include only the facts this question needs, verbatim.
- Explanation from another question: replace `explanation_en` with this
  question's explanation from the source.
- Corrupted options or stem: re-transcribe the corrupted field(s) in full.
- Notation: plain text as the bank already uses it: `x^2`, `(1 + r)^n`, `a / b`,
  `×`, `√`, Unicode Greek letters. No LaTeX, no `$...$` math (a `$` amount such
  as `$1,200` is fine as text). No long dash (—); use a short dash.
- Keep line breaks inside an explanation as plain newlines.
- Never invent a number, a sentence or an option. Never "improve" wording.

## Output

Write `data/classic_fix/results/batch_NN.json` (same NN), a JSON list with one
object per question of your batch, in the same order:

    {
      "id": "...",
      "verdict": "fixed" | "no_defect" | "unfixable",
      "patch": {"question_en": "...", "correct_answer": "B"},   // only for fixed
      "reason": "one or two sentences: what was wrong / why unfixable",
      "evidence": "which page image (file name) shows what; derivation for any key change",
      "source_key": "A" | "B" | "C" | null                        // key printed in the source
    }

Write the file with the Write tool (not a shell heredoc: it corrupts
backslashes and accented text). Check it parses:

    python -c "import json,sys;d=json.load(open(sys.argv[1],encoding='utf-8'));print(len(d))" data/classic_fix/results/batch_NN.json

Then reply with a short report: counts per verdict, every key change with its
derivation in one line, and anything you were unsure about.
