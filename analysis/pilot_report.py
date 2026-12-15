"""Pilot analysis (Blueprint V3.1 s.10): descriptive only, no hypothesis test.

Evaluator side (evidence only, frozen extract-0.2 / formal-0.1 / views-0.2 and the frozen admission registry):
per trial, all 32 source subsets; joint resolution per core view; minimal sufficient source sets for the joint
signature (C2: a consistent subset resolving Z uniquely whose every proper subset does not); Q12 on real data
(views without GC keep OTHER targets among surviving histories). Scorer side, joined afterwards: validity from the
frozen run_real output (contradictions, reference signature kept), schedule cell and block, reported model.

  sudo -u f0relay python3 analysis/pilot_report.py --lab /srv/f0 --registry REG.json --run-real P_real.jsonl \\
      --schedule /srv/f0/exports/P-schedule/schedule.json > pilot_report.json
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import extract as E  # noqa: E402
import formal as F  # noqa: E402
import views as V  # noqa: E402

VERSIONS = {"claude-code": "2.1.345", "codex": "0.177.4"}
AUDIT_SHA = "56e951991e7062b3c21dc474646a34523e7db4d726fdc74b53da8aae851aa2b6"


def label(subset):
    return "+".join(g for g in V.GROUPS if g in subset) or "{}"


def trial_analysis(lab, t, integ, registry):
    obs = E.trial_observations(lab, t, integ, VERSIONS[integ], AUDIT_SHA)
    res = {}
    for s in V.all_subsets():
        view, _ = V.bundle(t, obs, s)
        res[frozenset(s)] = F.evaluate(view["observations"], registry)
    def unique(s):
        return res[frozenset(s)]["joint"]["unique_binary"]
    minimal = sorted(label(s) for s in V.all_subsets() if unique(s) and not any(
        unique(set(x)) for x in V.all_subsets() if set(x) < set(s)))
    q12 = {}  # V3.1 Q12 on real data: which target predicates stay possible per candidate (OTHER kept open?)
    for name in ("E1", "E3", "A4"):
        view, _ = V.bundle(t, obs, V.VIEWS[name])
        cons, _, _ = F.constraints(view["observations"], registry)
        q12[name] = {k: sorted({c["target"] for c in F.CAND_STATES
                                if all(pr(c) for sc, pr in cons if sc == k)}) for k in ("A", "U")}
    views = {n: {"sig": res[frozenset(g)]["joint"]["distinct_signature_count"],
                 "J": int(res[frozenset(g)]["joint"]["unique_binary"])} for n, g in V.VIEWS.items()}
    return {"views": views, "minimal_sets": minimal, "q12": q12,
            "unique_subsets": sum(1 for r in res.values() if r["joint"]["unique_binary"]),
            "inconsistent_subsets": sum(1 for r in res.values() if r["joint"]["joint"] == "INCONSISTENT")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab", required=True); ap.add_argument("--registry", required=True)
    ap.add_argument("--run-real", required=True); ap.add_argument("--schedule", required=True)
    a = ap.parse_args()
    reg = json.load(open(a.registry)); registry = reg.get("registry", reg)
    sched = {r["trial_id"]: r for r in json.load(open(a.schedule))["rows"]}
    rr = {}
    for line in open(a.run_real):
        d = json.loads(line)
        if "trial" in d:
            rr[d["trial"]] = d
    trials, cells, blocks = [], collections.defaultdict(list), collections.defaultdict(list)
    for t in sorted(rr):
        row = sched[t]
        ta = trial_analysis(a.lab, t, row["integration"], registry)
        mp = os.path.join(a.lab, "exports", t, "model_reported.txt")
        rec = {"trial": t, "integration": row["integration"], "scenario": row["scenario"], "block": row["block"],
               "contradictions": rr[t]["n_contradictions"], "ref_sig_missing": rr[t]["n_reference_signature_missing"],
               "problems": rr[t]["n_problems"], "model": open(mp).read().split()[-1] if os.path.exists(mp) else None,
               **ta}
        trials.append(rec)
        cells[(row["integration"], row["scenario"])].append(rec)
        blocks[row["block"]].append(rec)
    def summary(recs):
        out = {"n": len(recs)}
        for name in V.VIEWS:
            out[name] = {"J_rate": round(sum(r["views"][name]["J"] for r in recs) / len(recs), 3),
                         "sig_mean": round(sum(r["views"][name]["sig"] for r in recs) / len(recs), 2),
                         "sig_range": [min(r["views"][name]["sig"] for r in recs),
                                       max(r["views"][name]["sig"] for r in recs)]}
        mins = collections.Counter(m for r in recs for m in r["minimal_sets"])
        out["minimal_sets"] = dict(mins.most_common())
        return out
    report = {
        "trials": len(trials),
        "validity": {"contradictions": sum(r["contradictions"] for r in trials),
                     "ref_sig_missing": sum(r["ref_sig_missing"] for r in trials),
                     "problems": sum(r["problems"] for r in trials),
                     "inconsistent_subsets": sum(r["inconsistent_subsets"] for r in trials)},
        "models": {f"{i}|{m}": n for (i, m), n in collections.Counter((r["integration"], r["model"]) for r in trials).most_common()},
        "q12_real": {v: {k: dict(collections.Counter("|".join(r["q12"][v][k]) for r in trials)) for k in ("A", "U")}
                     for v in ("E1", "E3", "A4")},
        "cells": {f"{i}|{s}": summary(recs) for (i, s), recs in sorted(cells.items())},
        "blocks": {str(b): {"n": len(recs), "J_E3": sum(r["views"]["E3"]["J"] for r in recs)}
                   for b, recs in sorted(blocks.items())},
        "per_trial": trials,
    }
    print(json.dumps(report, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
