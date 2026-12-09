"""Record the main session's decision on reviewer proposals (data/classic_fix/review.json).

  python scripts/classic_fix/review.py show 20                      # proposals of batch 20, before/after
  python scripts/classic_fix/review.py accept 20 [--skip id8,id8]   # accept the batch as proposed
  python scripts/classic_fix/review.py hide <id8> "note"
  python scripts/classic_fix/review.py reject <id8> "note"
  python scripts/classic_fix/review.py patch <id8> <patch.json> "note"   # own patch (file with a JSON object)

id8 = first 8 characters of the question id. Decisions already recorded are only
changed by an explicit hide / reject / patch.
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import OUT  # noqa: E402

RP = os.path.join(OUT, "review.json")


def results(batch=None):
    pat = f"batch_{int(batch):02d}.json" if batch else "batch_*.json"
    out = []
    for f in sorted(glob.glob(os.path.join(OUT, "results", pat))):
        out += json.load(open(f, encoding="utf-8"))
    return out


def full_id(id8):
    ids = [r["id"] for r in results() if r["id"].startswith(id8)]
    assert len(ids) == 1, f"{id8}: {len(ids)} matches"
    return ids[0]


def load():
    d = json.load(open(RP, encoding="utf-8")) if os.path.exists(RP) else {}
    return {k: v for k, v in d.items() if v}


def save(d):
    json.dump(d, open(RP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1]
    d = load()
    if cmd == "show":
        bk = json.load(open(sorted(glob.glob(os.path.join(OUT, "backup_*.json")))[0], encoding="utf-8"))
        for r in results(sys.argv[2]):
            print("=" * 8, r["id"][:8], r["verdict"], "|", r.get("reason"))
            print("   evidence:", r.get("evidence"))
            for k, v in (r.get("patch") or {}).items():
                print(f"   -- {k} BEFORE:\n{bk[r['id']][k]}\n   -- AFTER:\n{v}")
    elif cmd == "accept":
        skip = set()
        if "--skip" in sys.argv:
            skip = set(sys.argv[sys.argv.index("--skip") + 1].split(","))
        n = 0
        for r in results(sys.argv[2]):
            if r["id"][:8] in skip or r["id"] in d:
                continue
            d[r["id"]] = {"action": "accept", "verdict": r["verdict"]}
            n += 1
        save(d)
        print("accepted", n)
    elif cmd in ("hide", "reject"):
        d[full_id(sys.argv[2])] = {"action": cmd, "note": sys.argv[3]}
        save(d)
    elif cmd == "patch":
        d[full_id(sys.argv[2])] = {"action": "patch", "patch": json.load(open(sys.argv[3], encoding="utf-8")),
                                   "note": sys.argv[4]}
        save(d)
    print("decisions:", len(d))


if __name__ == "__main__":
    main()
