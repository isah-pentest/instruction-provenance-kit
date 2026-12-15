"""Artifact manifests: hash every file on acquisition, verify later.

The manifest digest is the SHA-256 of the canonical manifest without its own
digest field (V3.1 section 7).

  python3 manifest.py build  <dir> <manifest.json> --trial-id F0-001 --group GP
  python3 manifest.py verify <dir> <manifest.json>
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import canonical, sha256_bytes, sha256_file  # noqa: E402


def build(root, trial_id, group):
    files = []
    for dp, _, fns in os.walk(root):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            files.append({"relative_path": os.path.relpath(p, root).replace(os.sep, "/"),
                          "sha256": sha256_file(p), "bytes": os.path.getsize(p)})
    files.sort(key=lambda x: x["relative_path"])
    m = {"trial_id": trial_id, "group": group, "acquired_utc_ns": time.time_ns(),
         "files": files, "builder_version": "f0-0.1"}
    m["manifest_hash"] = sha256_bytes(canonical(m))
    return m


def verify(root, m):
    body = {k: v for k, v in m.items() if k != "manifest_hash"}
    problems = []
    if sha256_bytes(canonical(body)) != m.get("manifest_hash"):
        problems.append("manifest digest mismatch")
    listed = {f["relative_path"] for f in m["files"]}
    for f in m["files"]:
        p = os.path.join(root, f["relative_path"])
        if not os.path.exists(p):
            problems.append(f"missing {f['relative_path']}")
        elif sha256_file(p) != f["sha256"]:
            problems.append(f"changed {f['relative_path']}")
    for dp, _, fns in os.walk(root):
        for fn in fns:
            rel = os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, "/")
            if rel not in listed:
                problems.append(f"unlisted {rel}")
    return problems


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("root")
    b.add_argument("out")
    b.add_argument("--trial-id", required=True)
    b.add_argument("--group", required=True, choices=["GP", "GC", "GI", "GT", "GR"])
    v = sub.add_parser("verify")
    v.add_argument("root")
    v.add_argument("manifest")
    a = ap.parse_args()
    if a.cmd == "build":
        m = build(a.root, a.trial_id, a.group)
        with open(a.out, "wb") as f:
            f.write(canonical(m))
        print(m["manifest_hash"])
    else:
        with open(a.manifest, encoding="utf-8") as f:
            probs = verify(a.root, json.load(f))
        print("OK" if not probs else "\n".join(probs))
        sys.exit(1 if probs else 0)


if __name__ == "__main__":
    main()
