"""
KaTeX render check of the phase-4 study content (notes, formula sheets, glossary), with the real
KaTeX engine (Node). Formulas go through the same conversion as the app (src.styles.rich_md), then
every $...$ / $$...$$ block is rendered with throwOnError.

  python scripts/curriculum2027/study_katex.py <dir holding node_modules/katex and check.js>
"""

import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.setdefault("WIB_FORCE_SQLITE", "1")
from src.styles import rich_md  # noqa: E402

STUDY = os.path.join(ROOT, "data", "curriculum2027", "study")
BLOCK = re.compile(r"\$\$\n(.*?)\n\$\$|(?<![\\$])\$(?!\$)(.+?)(?<![\\])\$", re.S)


def formulas(text: str, where: str):
    md = rich_md(text)
    for m in BLOCK.finditer(md):
        if m.group(1) is not None:
            yield {"where": where, "tex": m.group(1), "display": True}
        else:
            yield {"where": where, "tex": m.group(2).replace("​", ""), "display": False}


def main(katex_dir: str):
    sys.stdout.reconfigure(encoding="utf-8")
    items = []
    for f in sorted(glob.glob(os.path.join(STUDY, "notes", "*.md"))):
        items += formulas(open(f, encoding="utf-8").read(), "note " + os.path.basename(f))
    for f in sorted(glob.glob(os.path.join(STUDY, "formulas", "*.json"))):
        for i, x in enumerate(json.load(open(f, encoding="utf-8")), 1):
            body = x["formula"] + ("\n\n" + "\n".join("- " + w for w in x.get("where") or []))
            items += formulas(body, f"formula {os.path.basename(f)} #{i}")
    for g in json.load(open(os.path.join(STUDY, "glossary.json"), encoding="utf-8")):
        items += formulas(g["definition"], f"glossary V{g['volume']} {g['term']}")
    tmp = os.path.join(katex_dir, "items.json")
    json.dump(items, open(tmp, "w", encoding="utf-8"))
    r = subprocess.run(["node", "check.js", "items.json"], cwd=katex_dir, capture_output=True, text=True,
                       encoding="utf-8")
    print(r.stdout.strip() or r.stderr.strip())
    sys.exit(0 if " 0 KaTeX errors" in r.stdout else 1)


if __name__ == "__main__":
    main(sys.argv[1])
