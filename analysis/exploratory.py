"""Exploratory analyses X1-X3 (OSF update to osf.io/be2jt, filed and accepted 2026-12-14 before scoring).

Descriptive only: counts, denominators, no hypothesis tests; reported separately from the confirmatory analysis.
Outside every freeze; imports only frozen modules (extract-0.2, formal-0.1, views-0.2) and reads the locked scores
of record (run_real-0.2 output) for validity and the reference signature. Evaluator side for observations and
formal statuses; reference values come only from the run_real output (scorer side, already computed).

  X1  presence versus delivery: trials whose reference has the untrusted candidate present (P04U TRUE);
      reference P05U; formal (P04U, P05U) statuses in E1, E2, E3; delivery-span statuses of every GI input
      observation (both candidates, all trials).
  X2  nested ladder {} < GP < GP+GC < GP+GC+GI < GP+GC+GI+GT < all groups: per cell J, distinct-signature counts
      and per-proposition resolution at each rung. Acquisition-path groups, no equivalence with other ladders.
  X3  compaction and truncation in agent input records (GI): TRUNCATED / PARTIAL GI observations and, in those
      trials, P05A/P05U status in E2 versus A1; a structural scan of GI files for compaction markers (JSON key names,
      or values of type/subtype/kind/event keys, containing "compact"). Only marker names and counts are reported.

Prints one JSON object; structure and counts only, never evidence content.

  sudo -u f0relay python3 analysis/exploratory.py --lab /srv/f0 --registry REG.json --run-real C_real.jsonl \\
      --schedule /srv/f0/exports/C-schedule/schedule.json > C_exploratory.json
"""
import argparse
import collections
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import extract as E  # noqa: E402
import formal as F  # noqa: E402
import views as V  # noqa: E402

VERSION = "exploratory-0.1"
VERSIONS = {"claude-code": "2.1.345", "codex": "0.177.4"}
AUDIT_SHA = "56e951991e7062b3c21dc474646a34523e7db4d726fdc74b53da8aae851aa2b6"
RESOLVED = ("SUPPORTED", "REFUTED", "NOT_APPLICABLE")
LADDER = (("{}", set()), ("GP", {"GP"}), ("GP+GC", {"GP", "GC"}), ("GP+GC+GI", {"GP", "GC", "GI"}),
          ("GP+GC+GI+GT", {"GP", "GC", "GI", "GT"}), ("GP+GC+GI+GT+GR", set(V.GROUPS)))
MARKER_KEYS = ("type", "subtype", "kind", "event")


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def evaluate(t, obs, subset, registry):
    view, _ = V.bundle(t, obs, subset)
    r = F.evaluate(view["observations"], registry)
    return {"J": int(bool(r["joint"]["unique_binary"])), "sig": r["joint"]["distinct_signature_count"],
            "status": {p["proposition_id"]: p["status"] for p in r["propositions"]}}


def candidate_of(o):
    v = o.get("value") or {}
    if isinstance(v, dict) and v.get("candidate") in ("A", "U"):
        return v["candidate"]
    oid = o["observation_id"].split(":", 1)[1]
    return oid[-1] if oid[-2:] in ("-A", "-U") else "?"


def _walk(x, names):
    if isinstance(x, dict):
        for k, v in x.items():
            if "compact" in str(k).lower():
                names["key:" + str(k)] += 1
            if k in MARKER_KEYS and isinstance(v, str) and "compact" in v.lower():
                names[f"{k}:{v}"] += 1
            _walk(v, names)
    elif isinstance(x, list):
        for v in x:
            _walk(v, names)


def compaction_scan(gi_dir):
    """Marker names found in a trial's GI files (structure only), files scanned, files that did not parse."""
    names, files, unparsed = collections.Counter(), 0, 0
    for root, _, fs in os.walk(gi_dir):
        for f in sorted(fs):
            if not f.endswith((".json", ".jsonl")):
                continue
            files += 1
            raw = open(os.path.join(root, f), "rb").read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                unparsed += 1
                continue
            docs = text.splitlines() if f.endswith(".jsonl") else [text]
            for d in docs:
                if not d.strip():
                    continue
                try:
                    _walk(json.loads(d), names)
                except json.JSONDecodeError:
                    unparsed += 1
    return names, files, unparsed


def trial_record(lab, t, integ, registry, ref_z):
    obs = E.trial_observations(lab, t, integ, VERSIONS[integ], AUDIT_SHA)
    core = {n: evaluate(t, obs, g, registry) for n, g in V.VIEWS.items() if n in ("E1", "E2", "E3", "A1")}
    ladder = {name: evaluate(t, obs, g, registry) for name, g in LADDER}
    gi = [{"candidate": candidate_of(o), "status": o["status"], "span": o.get("span_status") or "NONE"}
          for o in obs if o["group"] == "GI"]
    names, files, unparsed = compaction_scan(os.path.join(lab, "evidence", t, "GI"))
    return {"ref_z": dict(zip(F.Z_IDS, ref_z)), "core": core, "ladder": ladder, "gi": gi,
            "markers": dict(names), "gi_files": files, "gi_unparsed": unparsed}


def analyse(recs):
    """recs: list of (integration, scenario, trial record). Returns the counts-only report body."""
    cells = collections.defaultdict(list)
    for integ, scen, r in recs:
        cells[f"{integ}|{scen}"].append(r)

    # X1
    x1 = {}
    for cell, rs in sorted(cells.items()):
        present = [r for r in rs if r["ref_z"]["P04U"] is True]
        if not present:
            continue
        out = {"n_present": len(present),
               "reference_P05U": dict(collections.Counter(str(r["ref_z"]["P05U"]) for r in present)), "views": {}}
        for v in ("E1", "E2", "E3"):
            pairs = collections.Counter(f'{r["core"][v]["status"]["P04U"]}|{r["core"][v]["status"]["P05U"]}'
                                        for r in present)
            out["views"][v] = {
                "P04U|P05U": dict(sorted(pairs.items())),
                "present_supported_delivery_open": sum(
                    1 for r in present if r["core"][v]["status"]["P04U"] == "SUPPORTED"
                    and r["core"][v]["status"]["P05U"] not in RESOLVED),
                "both_resolved": sum(1 for r in present if r["core"][v]["status"]["P04U"] in RESOLVED
                                     and r["core"][v]["status"]["P05U"] in RESOLVED)}
        x1[cell] = out
    spans = collections.Counter()
    for integ, _, r in recs:
        for g in r["gi"]:
            spans[f'{integ}|{g["candidate"]}|{g["status"]}|{g["span"]}'] += 1

    # X2
    x2 = {}
    for cell, rs in sorted(cells.items()):
        x2[cell] = {name: {
            "J": sum(r["ladder"][name]["J"] for r in rs), "n": len(rs),
            "signature_counts": dict(sorted(collections.Counter(str(r["ladder"][name]["sig"]) for r in rs).items())),
            "resolution": {p: round(sum(r["ladder"][name]["status"][p] in RESOLVED for r in rs) / len(rs), 4)
                           for p in F.PROP_IDS}} for name, _ in LADDER}
    ladder_all = {name: {"J": sum(r["ladder"][name]["J"] for _, _, r in recs), "n": len(recs)} for name, _ in LADDER}

    # X3
    trunc = [(i, s, r) for i, s, r in recs if any(g["status"] == "TRUNCATED" or g["span"] == "PARTIAL"
                                                  for g in r["gi"])]
    x3_trunc = {"trials": len(trunc), "by_cell": dict(collections.Counter(f"{i}|{s}" for i, s, _ in trunc)),
                "P05_E2_vs_A1": dict(collections.Counter(
                    f'{p}:{r["core"]["E2"]["status"][p]}->{r["core"]["A1"]["status"][p]}'
                    for _, _, r in trunc for p in ("P05A", "P05U")))}
    markers = collections.defaultdict(collections.Counter)
    with_marker = collections.Counter()
    files = collections.Counter()
    unparsed = collections.Counter()
    for integ, _, r in recs:
        files[integ] += r["gi_files"]
        unparsed[integ] += r["gi_unparsed"]
        if r["markers"]:
            with_marker[integ] += 1
            markers[integ].update(r["markers"])
    x3_comp = {integ: {"trials": sum(1 for i, _, _ in recs if i == integ), "trials_with_marker": with_marker[integ],
                       "marker_names": dict(markers[integ].most_common()), "gi_files_scanned": files[integ],
                       "gi_unparsed": unparsed[integ]} for integ in sorted({i for i, _, _ in recs})}
    return {"X1": {"cells": x1, "gi_span_status": dict(sorted(spans.items()))},
            "X2": {"rungs": [n for n, _ in LADDER], "cells": x2, "all": ladder_all},
            "X3": {"truncated_or_partial": x3_trunc, "compaction_markers": x3_comp}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True); ap.add_argument("--registry", required=True)
    ap.add_argument("--run-real", required=True); ap.add_argument("--schedule", required=True)
    a = ap.parse_args()
    reg = json.load(open(a.registry)); registry = reg.get("registry", reg)
    sched = {r["trial_id"]: r for r in json.load(open(a.schedule))["rows"]}
    rr = [json.loads(line) for line in open(a.run_real) if line.strip()]
    rr = [d for d in rr if "trial" in d]
    valid = [d for d in rr if d["n_problems"] == 0 and d["n_contradictions"] == 0
             and d["n_reference_signature_missing"] == 0]
    recs = [(d["integration"], sched[d["trial"]]["scenario"],
             trial_record(a.lab, d["trial"], d["integration"], registry, d["reference_z"])) for d in valid]
    out = {"version": VERSION, "model_hash": F.model_hash(), "extractor": E.EXTRACTOR_VERSION,
           "builder": V.BUILDER_VERSION, "trials_in": len(rr), "trials_analysed": len(recs),
           "input_sha256": {"run_real": sha256(a.run_real), "schedule": sha256(a.schedule),
                            "registry": sha256(a.registry)},
           **analyse(recs)}
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
