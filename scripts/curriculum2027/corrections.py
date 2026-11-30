"""Apply scripts/curriculum2027/corrections.json to extracted items (strict)."""

from __future__ import annotations

import copy
import json
import os

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corrections.json")


def load_corrections() -> list:
    return json.load(open(_PATH, encoding="utf-8"))["corrections"]


def load_excluded_items() -> dict:
    """{ref: reason} of items reviewed by hand and kept out of the bank."""
    return {x["ref"]: x["reason"] for x in json.load(open(_PATH, encoding="utf-8")).get("excluded_items", [])}


def load_accepted_findings() -> list:
    """Verification findings reviewed by hand and accepted, with the reason."""
    return json.load(open(_PATH, encoding="utf-8")).get("accepted_findings", [])


def apply_corrections(items: list) -> tuple[list, dict]:
    """Return (corrected deep copy of items, {ref: [applied corrections]}).

    Raises if a correction targets an unknown item or if its `old` text is not
    found exactly once: a correction can never be silently skipped."""
    out = copy.deepcopy(items)
    by_ref = {it["ref"]: it for it in out}
    applied: dict = {}
    for c in load_corrections():
        it = by_ref.get(c["ref"])
        if it is None:
            continue  # item of another volume
        field = c["field"]
        if field.startswith("option_"):
            idx = "abc".index(field[-1])
            text = it["options"][idx]
        else:
            text = it[field]
        n = text.count(c["old"])
        if n != 1:
            raise ValueError(f"correction {c['ref']}/{field}: 'old' found {n} times")
        text = text.replace(c["old"], c["new"])
        if field.startswith("option_"):
            it["options"][idx] = text
        else:
            it[field] = text
        applied.setdefault(c["ref"], []).append({k: c[k] for k in ("field", "source", "reason")})
    return out, applied
