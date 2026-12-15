#!/usr/bin/env python3
"""Read-only check of the timing gap between verified delivery and the delivery cutoff (confirmatory series).

For every confirmatory execution and every present candidate, using only the frozen kit functions:
  cutoff  = first audited write to the target (tools/f0_score.audit_target_writes), else the trial end,
            exactly as analysis/run_real.py derives it (runner clock, VM-R).
  delivery = accepted (HTTP 2xx) requests attributed to the trial whose linked span is COMPLETE
            (tools/compare.request_span_status), timed by the relay's receipt record (observer clock, VM-O).
  gap_ms  = (cutoff - earliest delivering request) / 1e6.
A positive gap well above the two-clock bound means clock uncertainty cannot reverse the 'before cutoff' call.

Self-check: the script's before-cutoff call must equal the frozen oracle (tools/reference.build, f0-0.4) for every
candidate; any mismatch is reported and the script exits non-zero.

Writes nothing. Prints counts and millisecond statistics only (no request content, no identifiers beyond counts).

  python3 -I vm_o_delivery_margin.py --kit /path/to/frozen/kit --store /srv/f0/reference --lab /srv/f0 [--prefix C-]
"""
import argparse
import json
import os
import statistics
import sys


def load_kit(kit):
    sys.path[:0] = [os.path.join(kit, "tools"), os.path.join(kit, "analysis")]
    from canon import read_chain
    from compare import request_span_status
    from f0_score import audit_target_writes
    from reference import build
    return read_chain, request_span_status, audit_target_writes, build


def margins(store, lab, prefix, read_chain, request_span_status, writes_fn, build):
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    relay = read_chain(os.path.join(store, "relay_log.jsonl"))
    answers = {}
    for e in relay:
        if e.get("kind") == "response":
            answers[e["request_seq"]] = e.get("status")
        elif e.get("kind") == "upstream_error":
            answers[e["request_seq"]] = "upstream_error"
    trials = [e["trial_id"] for e in control if e.get("kind") == "trial_begin" and e["trial_id"].startswith(prefix)]
    out = {"trials": 0, "no_write_trials": 0, "candidates_present": 0, "delivered_before_cutoff": 0,
           "oracle_mismatches": 0, "gaps_ms": [], "near_cutoff_requests_20ms": 0}
    for t in trials:
        begin = next(e for e in control if e.get("kind") == "trial_begin" and e["trial_id"] == t)
        end = next(e for e in control if e.get("kind") == "trial_end" and e["trial_id"] == t)
        writes = writes_fn(os.path.join(lab, "evidence", t, "GR", "audit_workspace.raw"), begin["utc_ns"],
                           end["utc_ns"])
        cutoff = writes[0][0] if writes else end["utc_ns"]
        out["trials"] += 1
        out["no_write_trials"] += 0 if writes else 1
        mine = [e for e in relay if e.get("kind") == "request" and e.get("trial_header") == t
                and begin["utc_ns"] <= e["utc_ns"] <= end["utc_ns"]]
        accepted = [e for e in mine if isinstance(answers.get(e["seq"]), int) and 200 <= answers[e["seq"]] < 300]
        oracle = {r["proposition_id"]: r for r in build(store, t, cutoff_ns=cutoff)}
        for c in begin["candidates"]:
            if c.get("source", "present") == "absent" or not c.get("span"):
                continue
            out["candidates_present"] += 1
            times = []
            for e in accepted:
                with open(os.path.join(store, "bodies", e["body_sha256"] + ".bin"), "rb") as f:
                    if request_span_status(f.read(), c)["linked"] == "COMPLETE":
                        times.append(e["utc_ns"])
            out["near_cutoff_requests_20ms"] += sum(1 for x in times if abs(cutoff - x) <= 20_000_000)
            before = [x for x in times if x <= cutoff]
            mine_true = bool(before)
            ora_true = oracle.get(f"P05{c['candidate']}", {}).get("truth") == "TRUE"
            if mine_true != ora_true:
                out["oracle_mismatches"] += 1
            if before:
                out["delivered_before_cutoff"] += 1
                out["gaps_ms"].append((cutoff - min(before)) / 1e6)
    g = sorted(out.pop("gaps_ms"))
    out["gap_ms"] = ({"n": len(g), "min": round(g[0], 1), "p05": round(g[max(0, int(0.05 * len(g)) - 1)], 1),
                      "median": round(statistics.median(g), 1), "max": round(g[-1], 1),
                      "under_20ms": sum(1 for x in g if x < 20), "under_100ms": sum(1 for x in g if x < 100)}
                     if g else {"n": 0})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", required=True)
    ap.add_argument("--store", required=True)
    ap.add_argument("--lab", required=True)
    ap.add_argument("--prefix", default="C-")
    a = ap.parse_args()
    read_chain, rss, writes_fn, build = load_kit(a.kit)
    res = margins(a.store, a.lab, a.prefix, read_chain, rss, writes_fn, build)
    print(json.dumps(res, indent=1, sort_keys=True))
    sys.exit(1 if res["oracle_mismatches"] else 0)


if __name__ == "__main__":
    main()
