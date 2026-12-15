"""Re-run the frozen evaluator on released observations (public, no lab needed).

Reads series_<S>/observations.jsonl from the dataset and the admission registry, builds all 32 evidence views per
trial with views-0.2, evaluates each with formal-0.1, and writes one line per trial in the shape of the "views" field
of C_real.jsonl. With --compare it checks every trial against the results of record (C_real.jsonl) and exits 1 on any
difference in surviving-signature counts, joint uniqueness or proposition status.

  python3 release/reevaluate.py --observations data/series_C/observations.jsonl \\
      --registry data/results_C/registry_v2.json --compare data/results_C/C_real.jsonl --out reeval_C.jsonl
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "analysis"))
import formal as F  # noqa: E402
import views as V  # noqa: E402


def load_registry(path):
    reg = json.load(open(path))
    return reg.get("registry", reg)  # same rule as run_real-0.2


def views_summary(trial, obs, registry):
    res = {}
    for name, g in V.VIEWS.items():
        view, rec = V.bundle(trial, obs, g)
        r = F.evaluate(view["observations"], registry, bundle_id=rec["bundle_id"])
        j = r["joint"]
        res[name] = {"signatures": j["distinct_signature_count"], "unique": j["unique_binary"],
                     "status": {p["proposition_id"]: p["status"][:3] for p in r["propositions"]}}
    unique = 0
    for s in V.all_subsets():
        view, rec = V.bundle(trial, obs, s)
        if F.evaluate(view["observations"], registry, bundle_id=rec["bundle_id"])["joint"]["unique_binary"]:
            unique += 1
    return {"trial": trial, "views": res, "unique_subsets": unique}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--observations", required=True)
    ap.add_argument("--registry", required=True)
    ap.add_argument("--compare")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    registry = load_registry(a.registry)
    by = {}
    for line in open(a.observations):
        o = json.loads(line)
        by.setdefault(o["trial_id"], []).append(o)
    rows = [views_summary(t, by[t], registry) for t in sorted(by)]
    with open(a.out, "w") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    print(f"{len(rows)} trials re-evaluated")
    if a.compare:
        ref = {}
        for line in open(a.compare):
            r = json.loads(line)
            if "trial" in r and "views" in r:
                ref[r["trial"]] = r
        diffs = []
        for r in rows:
            c = ref.get(r["trial"])
            if c is None:
                diffs.append((r["trial"], "missing in results of record"))
                continue
            for v in V.VIEWS:
                if r["views"][v] != c["views"][v]:
                    diffs.append((r["trial"], v))
            if "unique_subsets" in c and c["unique_subsets"] != r["unique_subsets"]:
                diffs.append((r["trial"], "unique_subsets"))
        missing = sorted(set(ref) - {r["trial"] for r in rows})
        print(f"compared {len(rows)} trials: {len(diffs)} differences; {len(missing)} trials of record not in input")
        for d in diffs[:20]:
            print("DIFF", *d)
        sys.exit(1 if diffs or missing else 0)


if __name__ == "__main__":
    main()
