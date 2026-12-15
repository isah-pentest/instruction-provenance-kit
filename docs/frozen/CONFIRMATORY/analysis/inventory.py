"""Export inventory for gate Q11 (structure only, never values).

For each trial: every file of the platform exports (GP: /srv/f0/exports/<T>) and of the pulled runner evidence
(GI/GT/GR: /srv/f0/evidence/<T>/<G>), with its acquisition group, relative path, size and SHA-256, and for JSON or
JSONL files the key structure (key names and value types, depth-limited; list lengths; no values). Text files: line
count only. Files recorded by the scorer side (oracle exports, manifests) are listed as such and are never part of
an evaluator view.

  sudo -u f0relay python3 analysis/inventory.py --lab /srv/f0 --trials F0-001 F0C-001 > inventory.jsonl
"""
import argparse
import hashlib
import json
import os

ORACLE_SIDE = ("oracle_", "control_", "state_pre", "state_post", "preflight", "abort", "complete.txt",
               "secret_scan", "integration_precondition", "finalised_late", "groups_missing", "run_status")


def shape(x, depth=0):
    if depth > 4:
        return "..."
    if isinstance(x, dict):
        return {k: shape(v, depth + 1) for k, v in sorted(x.items())}
    if isinstance(x, list):
        kinds = []
        for v in x[:50]:
            sv = shape(v, depth + 1)
            if sv not in kinds:
                kinds.append(sv)
        return {"list": len(x), "items": kinds[:5]}
    return type(x).__name__


def describe(path):
    raw = open(path, "rb").read()
    d = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    name = os.path.basename(path)
    try:
        if name.endswith(".jsonl"):
            lines = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
            kinds = {}
            for r in lines:
                k = r.get("type", "?") + (":" + r["payload"].get("type", "?") if isinstance(r.get("payload"), dict)
                                          else "") if isinstance(r, dict) else type(r).__name__
                kinds[k] = kinds.get(k, 0) + 1
            d.update({"format": "jsonl", "lines": len(lines), "record_kinds": kinds,
                      "first_shape": shape(lines[0]) if lines else None})
        elif name.endswith(".json"):
            d.update({"format": "json", "shape": shape(json.loads(raw.decode("utf-8")))})
        else:
            d.update({"format": "text", "lines": raw.count(b"\n")})
    except (UnicodeDecodeError, json.JSONDecodeError):
        d["format"] = "binary_or_unparseable"
    return d


def inventory(lab, trial):
    rows = []
    roots = [("GP", os.path.join(lab, "exports", trial))] + [
        (g, os.path.join(lab, "evidence", trial, g)) for g in ("GI", "GT", "GR")]
    for group, root in roots:
        for dp, _, fns in os.walk(root):
            for fn in sorted(fns):
                p = os.path.join(dp, fn)
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                side = "scorer" if group == "GP" and fn.startswith(ORACLE_SIDE) else "evidence"
                rows.append({"trial": trial, "group": group, "path": rel, "side": side, **describe(p)})
    for fn in sorted(os.listdir(os.path.join(lab, "evidence", trial))):
        if fn.endswith(".manifest.json"):
            rows.append({"trial": trial, "group": fn.split(".")[0], "path": fn, "side": "manifest"})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True); ap.add_argument("--trials", nargs="+", required=True)
    a = ap.parse_args()
    for t in a.trials:
        for r in inventory(a.lab, t):
            print(json.dumps(r, sort_keys=True))


if __name__ == "__main__":
    main()
