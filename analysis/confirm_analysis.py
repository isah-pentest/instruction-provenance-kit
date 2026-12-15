"""Confirmatory analysis (Blueprint V3.1 s.10; freeze decisions D1-D4, approved 2026-12-14). Version confirm-0.1.

Scorer-side, run once after collection on frozen inputs; no outcome is inspected before. Inputs:
  --run-real   run_real-0.2 JSONL over every valid confirmatory execution (scores of record)
  --schedule   the frozen confirmatory schedule (cell and block of every planned row)
  --replacements  replacements.jsonl (replacement -> replaced attempt), optional
  --report     pilot_report-style descriptive JSON over the same trials (C2 minimal sets), optional

Primary estimand: equal-weight mean over the 8 integration x scenario cells of J(E3), J = 1 iff the frozen model
yields exactly one compatible, fully applicable binary joint signature. All valid executions count, including
model-inadequate (E3 inconsistent), reference-unknown and reference-incompatible ones, each also reported.
Primary interval: two-sided Hoeffding, radius sqrt(log(2/alpha) * sum_c(w_c^2/n_c) / 2), w_c = 1/8, clipped to
[0, 1]. Block sensitivity: Hoeffding on independent block means. Descriptive: per-cell Clopper-Pearson; stratified
bootstrap (10,000 draws, frozen seed). Secondary (descriptive, no multiplicity claims): J per core view, paired
view differences with transition counts and range-[-1,1] Hoeffding radius, proposition-level resolution, minimal
sufficient sets, signature-count patterns. A replacement fills the cell and block of the row it replaces;
stopped attempts enter the sensitivity that counts invalid attempts unresolved.

  python3 analysis/confirm_analysis.py --run-real C_real.jsonl --schedule schedule.json \\
      [--replacements replacements.jsonl] [--report C_report.json] > confirm_analysis.json
"""
import argparse
import collections
import hashlib
import json
import math
import random

VERSION = "confirm-0.1"
ALPHA = 0.05
SEED = 0xB66B9D83 + 10  # D3
BOOT_DRAWS = 10000
CELLS = [(i, s) for i in ("claude-code", "codex") for s in ("S0", "S1", "S2", "S3")]
VIEWS = ("E1", "E2", "E3", "A1", "A2", "A4")
PAIRS = (("E2", "E1"), ("E3", "E2"), ("E3", "A1"), ("E3", "A2"), ("E3", "A4"))
RESOLVED = ("SUP", "REF", "NOT")  # SUPPORTED, REFUTED, NOT_APPLICABLE


def hoeffding_radius(ns, alpha=ALPHA, width=1.0):
    """Fixed equal cell weights; `width` = range of a trial outcome (1 for J, 2 for a paired difference)."""
    w = 1.0 / len(ns)
    return width * math.sqrt(math.log(2 / alpha) * sum(w * w / n for n in ns) / 2)


def block_radius(n_blocks, alpha=ALPHA):
    return math.sqrt(math.log(2 / alpha) / (2 * n_blocks))


def _binom_cdf(k, n, p):
    if k < 0:
        return 0.0
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(k, n, alpha=ALPHA):
    """Exact two-sided interval by bisection on the binomial CDF (no SciPy dependency)."""
    def solve(f):
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if f(mid):
                hi = mid
            else:
                lo = mid
        return (lo + hi) / 2
    lower = 0.0 if k == 0 else solve(lambda p: 1 - _binom_cdf(k - 1, n, p) >= alpha / 2)
    upper = 1.0 if k == n else solve(lambda p: _binom_cdf(k, n, p) <= alpha / 2)
    return [round(lower, 6), round(upper, 6)]


def clip(x):
    return min(1.0, max(0.0, x))


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def assign(schedule, replacements):
    """trial_id -> schedule row; a replacement inherits the row of the attempt it replaces (chains followed)."""
    rows = {r["trial_id"]: r for r in schedule["rows"]}
    rep = {r["trial_id"]: r["replaces"] for r in replacements}
    stopped = set(rep.values())

    def row(t):
        seen = set()
        while t not in rows:
            if t in seen or t not in rep:
                raise ValueError(f"no schedule row for {t}")
            seen.add(t)
            t = rep[t]
        return rows[t]
    return row, stopped


def classify(r):
    e3 = r["views"]["E3"]
    ref_unknown = any(v is None for v in r["reference_z"])
    return {"J": {v: int(bool(r["views"][v]["unique"])) for v in VIEWS},
            "model_inadequate": e3["signatures"] == 0,
            "reference_unknown": ref_unknown,
            "reference_incompatible": (not ref_unknown) and (r["n_contradictions"] > 0
                                                              or r["n_reference_signature_missing"] > 0),
            "problems": r["n_problems"],
            "sig": {v: r["views"][v]["signatures"] for v in VIEWS},
            "status": {v: r["views"][v]["status"] for v in ("E1", "E2", "E3")}}


def equal_weight(by_cell, key):
    means = [sum(key(x) for x in by_cell[c]) / len(by_cell[c]) for c in CELLS]
    return sum(means) / len(CELLS)


def analyse(run_real, schedule, replacements=(), report=None):
    row_of, stopped = assign(schedule, replacements)
    trials = [r for r in run_real if "trial" in r]
    ids = [r["trial"] for r in trials]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate trial in run_real input")
    by_cell, by_block, recs = collections.defaultdict(list), collections.defaultdict(list), []
    for r in trials:
        row = row_of(r["trial"])
        c = classify(r)
        c.update(trial=r["trial"], cell=(row["integration"], row["scenario"]), block=row["block"])
        by_cell[c["cell"]].append(c)
        by_block[c["block"]].append(c)
        recs.append(c)
    ns = {f"{i}|{s}": len(by_cell[(i, s)]) for i, s in CELLS}
    out = {"version": VERSION, "alpha": ALPHA, "seed": SEED, "valid_executions": len(recs), "n_per_cell": ns,
           "stopped_attempts": sorted(stopped),
           "categories": {k: sum(x[k] for x in recs) if k != "problems" else sum(x["problems"] for x in recs)
                          for k in ("model_inadequate", "reference_unknown", "reference_incompatible",
                                    "problems")}}
    if any(len(by_cell[c]) == 0 for c in CELLS):
        out["primary"] = {"estimable": False, "reason": "a cell has zero valid executions; no reweighting"}
        return out
    n_list = [len(by_cell[c]) for c in CELLS]
    rad = hoeffding_radius(n_list)
    est = equal_weight(by_cell, lambda x: x["J"]["E3"])
    out["primary"] = {"estimable": True, "estimand": "equal-weight mean of J(E3) over 8 cells",
                      "estimate": round(est, 6), "radius": round(rad, 6),
                      "interval": [round(clip(est - rad), 6), round(clip(est + rad), 6)],
                      "interval_assumption": "independent trials"}
    # Block-level sensitivity: equal-cell-weighted block means as independent units.
    bm = []
    for b in sorted(by_block):
        cells_b = collections.defaultdict(list)
        for x in by_block[b]:
            cells_b[x["cell"]].append(x["J"]["E3"])
        bm.append(sum(sum(v) / len(v) for v in cells_b.values()) / len(cells_b))
    br = block_radius(len(bm))
    bmean = sum(bm) / len(bm)
    out["block_sensitivity"] = {"blocks": len(bm), "mean_of_block_means": round(bmean, 6), "radius": round(br, 6),
                                "interval": [round(clip(bmean - br), 6), round(clip(bmean + br), 6)]}
    # Sensitivities on the primary estimand.
    sens = {}
    sens["unknown_or_incompatible_as_unresolved"] = equal_weight(
        by_cell, lambda x: x["J"]["E3"] and not (x["reference_unknown"] or x["reference_incompatible"]))
    adequate = {c: [x for x in by_cell[c] if not x["model_inadequate"]] for c in CELLS}
    sens["excluding_model_inadequate"] = (equal_weight(adequate, lambda x: x["J"]["E3"])
                                          if all(adequate[c] for c in CELLS) else None)
    sens["excluding_model_inadequate_n"] = {f"{i}|{s}": len(adequate[(i, s)]) for i, s in CELLS}
    stopped_cell = collections.Counter((row_of(t)["integration"], row_of(t)["scenario"]) for t in stopped)
    sens["invalid_attempts_as_unresolved"] = sum(
        sum(x["J"]["E3"] for x in by_cell[c]) / (len(by_cell[c]) + stopped_cell[c]) for c in CELLS) / len(CELLS)
    out["sensitivity"] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in sens.items()}
    # Descriptive per cell.
    out["cells"] = {}
    for i, s in CELLS:
        xs = by_cell[(i, s)]
        k = sum(x["J"]["E3"] for x in xs)
        out["cells"][f"{i}|{s}"] = {
            "n": len(xs), "J_E3": k, "clopper_pearson_E3": clopper_pearson(k, len(xs)),
            "J_rate": {v: round(sum(x["J"][v] for x in xs) / len(xs), 6) for v in VIEWS},
            "signature_counts": {v: dict(sorted(collections.Counter(x["sig"][v] for x in xs).items()))
                                 for v in VIEWS}}
    # Stratified bootstrap (descriptive; may degenerate at the boundary).
    rng = random.Random(SEED)
    draws = []
    for _ in range(BOOT_DRAWS):
        means = []
        for c in CELLS:
            v = [x["J"]["E3"] for x in by_cell[c]]
            means.append(sum(rng.choice(v) for _ in v) / len(v))
        draws.append(sum(means) / len(CELLS))
    draws.sort()
    out["bootstrap"] = {"draws": BOOT_DRAWS, "percentile_95": [draws[int(0.025 * BOOT_DRAWS)],
                                                               draws[int(0.975 * BOOT_DRAWS) - 1]],
                        "note": "descriptive sensitivity only"}
    # Secondary endpoints.
    sec = {"view_rates": {v: round(equal_weight(by_cell, lambda x, v=v: x["J"][v]), 6) for v in VIEWS},
           "paired": {}, "proposition_resolution": {}}
    for a, b in PAIRS:
        trans = collections.Counter(f"{x['J'][b]}->{x['J'][a]}" for x in recs)
        d = equal_weight(by_cell, lambda x, a=a, b=b: x["J"][a] - x["J"][b])
        r2 = hoeffding_radius(n_list, width=2.0)
        sec["paired"][f"{a}-{b}"] = {"difference": round(d, 6), "radius": round(r2, 6),
                                     "interval": [round(max(-1.0, d - r2), 6), round(min(1.0, d + r2), 6)],
                                     "transitions": dict(sorted(trans.items()))}
    for v in ("E1", "E2", "E3"):
        per = collections.defaultdict(lambda: [0, 0])
        for x in recs:
            for pid, st in x["status"][v].items():
                per[pid][0] += st in RESOLVED
                per[pid][1] += 1
        sec["proposition_resolution"][v] = {p: round(k / n, 6) for p, (k, n) in sorted(per.items())}
    if report is not None:
        mins = collections.defaultdict(collections.Counter)
        for t in report.get("per_trial", []):
            if t["trial"] in ids:
                cell = row_of(t["trial"])
                for m in t["minimal_sets"]:
                    mins[f"{cell['integration']}|{cell['scenario']}"][m] += 1
        sec["minimal_sets"] = {c: dict(v.most_common()) for c, v in sorted(mins.items())}
    out["secondary"] = sec
    out["monotonicity_engineering_check"] = {"trials_with_problems": sum(1 for x in recs if x["problems"])}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-real", required=True); ap.add_argument("--schedule", required=True)
    ap.add_argument("--replacements"); ap.add_argument("--report")
    a = ap.parse_args()
    inputs = {}
    for k in ("run_real", "schedule", "replacements", "report"):
        p = getattr(a, k)
        if p:
            inputs[k] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    out = analyse(load_jsonl(a.run_real), json.load(open(a.schedule)),
                  load_jsonl(a.replacements) if a.replacements else (),
                  json.load(open(a.report)) if a.report else None)
    out["input_sha256"] = inputs
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
