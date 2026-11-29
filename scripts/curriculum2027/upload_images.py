"""Upload the figure files referenced by the extracted items to Supabase Storage.

Bucket "curriculum2027" (public read). Idempotent: existing files are replaced.
  python scripts/curriculum2027/upload_images.py 1 5 10
"""

import json
import os
import sys
import tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import OUT_DIR  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUCKET = "curriculum2027"


def main(vols):
    from supabase import create_client
    sec = tomllib.load(open(os.path.join(ROOT, ".streamlit", "secrets.toml"), "rb"))["supabase"]
    sb = create_client(sec["SUPABASE_URL"], sec["SUPABASE_SERVICE_KEY"])
    if BUCKET not in [b.name for b in sb.storage.list_buckets()]:
        sb.storage.create_bucket(BUCKET, options={"public": True})
        print("bucket created")
    paths = set()
    for v in vols:
        for it in json.load(open(os.path.join(OUT_DIR, f"items_V{v}.json"), encoding="utf-8"))["items"]:
            paths.update(it["images"])
    for p in sorted(paths):
        data = open(os.path.join(OUT_DIR, "images", p), "rb").read()
        ctype = "image/png" if p.lower().endswith(".png") else "image/jpeg"
        sb.storage.from_(BUCKET).upload(p, data, {"content-type": ctype, "upsert": "true"})
        print("uploaded", p, len(data), "bytes")
    print(f"{len(paths)} images in bucket {BUCKET}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main([int(x) for x in sys.argv[1:]])
