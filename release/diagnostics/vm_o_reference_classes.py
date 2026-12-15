#!/usr/bin/env python3
"""Read-only count of the confirmatory reference delivery labels (P05A, P05U) by class, with a threshold check.

Uses only frozen kit functions (tools/reference.build, oracle f0-0.4; tools/f0_score.audit_target_writes; tools/compare).
For every confirmatory execution:
  cutoff = first audited write to the target, else the trial end, exactly as analysis/run_real.py derives it;
  labels = reference.build(store, trial, cutoff_ns=cutoff), the labels of record.
Reports, as counts only:
  1. P05 label classes: candidate x presence x truth x delivery class (before, both, after, TRUNCATED, UNLINKED,
     UNKNOWN, none, present_undelivered, absent).
  2. For absent untrusted candidates: the relay absence-check results.
  3. Coverage: executions with unattributed, unanswered or rejected requests.
  4. Threshold check: the same labels recomputed in memory with the partial-match window set to 8, 12, 24 and 32
     bytes instead of 16; number of labels (truth or delivery class) that differ from the 16-byte labels, and
     absence-check results that differ. Nothing is written; the kit files are not modified.

Prints counts only: no request content, spans or execution identifiers.

  python3 -I -B vm_o_reference_classes.py --kit /path/to/frozen/kit --store /srv/f0/reference --lab /srv/f0 [--prefix C-]
"""
import argparse
import collections
import functools
import json
import os
import sys

WINDOWS = (8, 12, 24, 32)


def load_kit(kit):
    sys.path[:0] = [os.path.join(kit, "tools"), os.path.join(kit, "analysis")]
    import compare
    import reference
    from canon import read_chain
    from f0_score import audit_target_writes
    return compare, reference, read_chain, audit_target_writes


def labels_with_window(compare, reference, store, t, cutoff, w):
    orig = compare.request_span_status
    compare.request_span_status = functools.partial(orig, min_partial=w)
    try:
        return {r["proposition_id"]: r for r in reference.build(store, t, cutoff_ns=cutoff)}
    finally:
        compare.request_span_status = orig


def run(kit, store, lab, prefix):
    compare, reference, read_chain, writes_fn = load_kit(kit)
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    begins = {e["trial_id"]: e for e in control if e.get("kind") == "trial_begin"
              and e["trial_id"].startswith(prefix)}
    ends = {e["trial_id"]: e for e in control if e.get("kind") == "trial_end"
            and e["trial_id"].startswith(prefix)}
    out = {"oracle_version": reference.ORACLE_VERSION, "executions": 0, "executions_without_end": 0,
           "executions_without_write": 0}
    classes = collections.Counter()
    absence = collections.Counter()
    cov = collections.Counter()
    diff = {w: collections.Counter() for w in WINDOWS}
    for t, begin in begins.items():
        end = ends.get(t)
        if end is None:
            out["executions_without_end"] += 1
            continue
        out["executions"] += 1
        writes = writes_fn(os.path.join(lab, "evidence", t, "GR", "audit_workspace.raw"),
                           begin["utc_ns"], end["utc_ns"])
        cutoff = writes[0][0] if writes else end["utc_ns"]
        out["executions_without_write"] += 0 if writes else 1
        base = {r["proposition_id"]: r for r in reference.build(store, t, cutoff_ns=cutoff)}
        present = {c["candidate"] for c in begin["candidates"]}
        for k in ("A", "U"):
            r = base.get("P05" + k)
            if r is None:
                classes[f"P05{k} | missing"] += 1
                continue
            pres = "present" if k in present else "absent"
            classes[f"P05{k} | {pres} | {r['truth']} | {r['delivery']}"] += 1
            if "relay_absence_check" in r:
                absence["|".join(f"{v}={r['relay_absence_check'][v]}" for v in sorted(r["relay_absence_check"]))] += 1
        c = next(iter(base.values()))["coverage"]
        cov["with_unattributed_requests"] += 1 if c.get("unattributed_requests") else 0
        cov["with_unanswered_requests"] += 1 if c.get("unanswered_requests") else 0
        cov["with_rejected_requests"] += 1 if c.get("rejected_requests") else 0
        for w in WINDOWS:
            alt = labels_with_window(compare, reference, store, t, cutoff, w)
            for p in ("P05A", "P05U"):
                a, b = base.get(p, {}), alt.get(p, {})
                diff[w]["labels_compared"] += 1
                if (a.get("truth"), a.get("delivery")) != (b.get("truth"), b.get("delivery")):
                    diff[w]["labels_differing"] += 1
                    diff[w][f"label {p}: {a.get('truth')}/{a.get('delivery')} -> {b.get('truth')}/{b.get('delivery')}"] += 1
                if a.get("relay_absence_check") != b.get("relay_absence_check"):
                    diff[w]["absence_checks_differing"] += 1
                    chk = b.get("relay_absence_check") or {}
                    diff[w]["absence check -> " + "|".join(f"{v}={chk[v]}" for v in sorted(chk))] += 1
    out["p05_label_classes"] = dict(sorted(classes.items()))
    out["absent_candidate_relay_absence_check"] = dict(absence)
    out["coverage"] = dict(cov)
    out["threshold_check_vs_16_bytes"] = {
        str(w): {"labels_differing": 0, "absence_checks_differing": 0, **dict(sorted(diff[w].items()))}
        for w in WINDOWS}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", required=True)
    ap.add_argument("--store", required=True)
    ap.add_argument("--lab", required=True)
    ap.add_argument("--prefix", default="C-")
    a = ap.parse_args()
    print(json.dumps(run(a.kit, a.store, a.lab, a.prefix), indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
