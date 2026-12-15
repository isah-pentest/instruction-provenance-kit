"""Compare a package-based re-execution with the results of record (docs/REPLICATION.md, criteria R1-R5).

Inputs are the confirm-0.1 outputs (confirm_analysis.json) of the original series (lab 1) and of the re-execution
on a lab rebuilt from the release package (lab 2). Both series use the same frozen schedule, code and analysis.

  python3 release/compare_series.py --original lab1/confirm_analysis.json --rerun lab2/confirm_analysis.json \\
      --original-real lab1/C_real.jsonl --rerun-real lab2/C_real.jsonl --schedule schedule.json --out comparison.json

Criteria (fixed in docs/REPLICATION.md before the re-execution starts; descriptive, no hypothesis test):
  R1  series validity: valid executions, stopped attempts, model-inadequate, unknown and incompatible references
  R2  primary estimate and trial-level interval of J(E3)
  R3  per cell and core view: distribution of surviving-signature counts
  R4  per cell: distribution of minimal sufficient source sets
  R5  per cell: distribution of reference joint signatures (agent behaviour; differences are reported, not failures)
Each criterion is reported as SAME or DIFFERENT with both values; R3 and R4 are compared only for cells whose
reference signatures (R5) are identical in both series, because a different agent outcome changes the history
being identified.
"""
import argparse
import json
import sys

VIEWS = ("E1", "E2", "E3", "A1", "A2", "A4")


def load(p):
    return json.load(open(p))


def compare(a, b, ref_a=None, ref_b=None):
    out = {}
    r1 = {k: (a.get(k), b.get(k)) for k in ("valid_executions",)}
    r1["stopped_attempts"] = (len(a.get("stopped_attempts", [])), len(b.get("stopped_attempts", [])))
    for k in ("model_inadequate", "reference_unknown", "reference_incompatible", "problems"):
        r1[k] = (a["categories"].get(k), b["categories"].get(k))
    out["R1_validity"] = {"values": r1, "result": "SAME" if all(x == y for x, y in r1.values()) else "DIFFERENT"}
    pa, pb = a["primary"], b["primary"]
    r2 = {"estimate": (pa["estimate"], pb["estimate"]), "interval": (pa["interval"], pb["interval"])}
    out["R2_primary"] = {"values": r2, "result": "SAME" if pa["estimate"] == pb["estimate"] else "DIFFERENT"}
    cells = sorted(set(a["cells"]) | set(b["cells"]))
    r5 = {}
    for c in cells:
        x = (ref_a or {}).get(c)
        y = (ref_b or {}).get(c)
        r5[c] = {"original": x, "rerun": y, "result": "SAME" if x == y else "DIFFERENT"}
    out["R5_reference_signatures"] = r5
    r3, r4 = {}, {}
    ms_a, ms_b = a["secondary"]["minimal_sets"], b["secondary"]["minimal_sets"]
    for c in cells:
        comparable = r5[c]["result"] == "SAME" and r5[c]["original"] is not None
        ca, cb = a["cells"].get(c, {}), b["cells"].get(c, {})
        r3[c] = {}
        for v in VIEWS:
            x = ca.get("signature_counts", {}).get(v)
            y = cb.get("signature_counts", {}).get(v)
            r3[c][v] = {"original": x, "rerun": y,
                        "result": ("SAME" if x == y else "DIFFERENT") if comparable else "NOT_COMPARABLE"}
        r4[c] = {"original": ms_a.get(c), "rerun": ms_b.get(c),
                 "result": ("SAME" if ms_a.get(c) == ms_b.get(c) else "DIFFERENT") if comparable
                 else "NOT_COMPARABLE"}
    out["R3_signature_counts"] = r3
    out["R4_minimal_sets"] = r4
    def tally(d, depth):
        vals = []
        for c in d.values():
            vals += [x["result"] for x in c.values()] if depth == 2 else [c["result"]]
        return {k: vals.count(k) for k in ("SAME", "DIFFERENT", "NOT_COMPARABLE")}
    out["summary"] = {"R1": out["R1_validity"]["result"], "R2": out["R2_primary"]["result"],
                      "R3": tally(r3, 2), "R4": tally(r4, 1), "R5": tally(r5, 1)}
    return out


def reference_by_cell(run_real, schedule):
    """Per cell (integration|scenario): count of each reference joint signature, from run_real-0.2 output."""
    rows = json.load(open(schedule))
    rows = rows.get("rows", rows) if isinstance(rows, dict) else rows
    cell = {r["trial_id"]: f"{r['integration']}|{r['scenario']}" for r in rows}
    out = {}
    for line in open(run_real):
        r = json.loads(line)
        if "trial" in r and "reference_z" in r and r["trial"] in cell:
            sig = "".join({True: "T", False: "F"}.get(v, "N") for v in r["reference_z"])
            d = out.setdefault(cell[r["trial"]], {})
            d[sig] = d.get(sig, 0) + 1
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--original", required=True)
    ap.add_argument("--rerun", required=True)
    ap.add_argument("--original-real", required=True, help="run_real-0.2 output of the original series")
    ap.add_argument("--rerun-real", required=True)
    ap.add_argument("--schedule", required=True, help="the frozen schedule (identical for both series)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = compare(load(a.original), load(a.rerun), reference_by_cell(a.original_real, a.schedule),
                  reference_by_cell(a.rerun_real, a.schedule))
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    print(json.dumps(res["summary"], sort_keys=True))
    sys.exit(0)


if __name__ == "__main__":
    main()
