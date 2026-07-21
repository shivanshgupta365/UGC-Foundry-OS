#!/usr/bin/env python3
"""Verify every production model against the checked-in revision manifest."""

import hashlib
import json
import sys
from pathlib import Path


repo_root = Path(__file__).resolve().parents[2]
manifest = json.loads((repo_root / "config/model-manifest.json").read_text(encoding="utf-8"))
failures: list[str] = []

for model in manifest["models"]:
    for expected in model["files"]:
        path = repo_root / expected["path"]
        if not path.is_file():
            failures.append(f"missing: {expected['path']}")
            continue
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(8 * 1024 * 1024), b""):
                digest.update(chunk)
        actual = digest.hexdigest()
        if actual != expected["sha256"]:
            failures.append(f"checksum: {expected['path']} expected={expected['sha256']} actual={actual}")
        else:
            print(f"verified {model['id']}: {expected['path']}")

if failures:
    print("\n".join(failures), file=sys.stderr)
    raise SystemExit(1)
print("all production model files match the pinned manifest")
