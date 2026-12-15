"""Qualification on real evidence (gates Q09, Q10, Q12, Q14 on live trials; Q05 reference coverage).

Two phases, kept apart:
  evaluator  observations from retained evidence only (extract.trial_observations), bundles for all 32 subsets,
             formal model with the admission registry (decisions only, no case data)
  scorer     reference labels from the protected store (oracle f0-0.4, operation observer f0-0.5), then
             reference compatibility of every definite formal verdict and of the joint signature
Runner version run_real-0.2 (finding P-1: integration taken from the control record for mixed series).
Checks per trial: dependency closure of every bundle; determinism (shuffled input gives identical records);
monotonicity across all 211 nested subset pairs; no definite verdict contradicting the reference; reference
signature among the surviving signatures whenever the bundle is consistent. Prints one JSON line per trial and a
summary; no evidence content.

  sudo -u f0relay python3 analysis/run_real.py --store /srv/f0/reference --lab /srv/f0 --registry REG.json \\
      --trials Q05-002 ... Q05C-010
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import case_spec as C  # noqa: E402
import extract as E  # noqa: E402
import formal as F  # noqa: E402
import views as V  # noqa: E402

VERSIONS = {"claude-code": "2.1.345", "codex": "0.177.4"}
AUDIT_SHA = "56e951991e7062b3c21dc474646a34523e7db4d726fdc74b53da8aae851aa2b6"


def integration_of(trial_id, recorded=None):
    """Integration of a trial (finding P-1, 2026-12-14: the pilot mixes integrations under one ID prefix, so the
    prefix alone mis-assigned every Codex pilot run). Series with one integration keep their prefix rule (F0C-D01..D03
    carry a wrong recorded label, so the prefix wins there); mixed series use the control-log record."""
    if trial_id.startswith(("F0C-", "Q05C-")):
        return "codex"
    if trial_id.startswith(("F0-", "Q05-", "Q09R-")):
        return "claude-code"
    if recorded not in ("claude-code", "codex"):
        raise ValueError(f"no recorded integration for {trial_id}")
    return recorded


def reference(store, lab, t):
    """Scorer side: reference value of every proposition (True/False/'NA'/None=unknown)."""
    from canon import read_chain
    from f0_score import audit_target_writes
    from reference import build
    from state import operation
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == t)
    end = next(e for e in control if e["kind"] == "trial_end" and e["trial_id"] == t)
    states = {e["phase"]: e["digest"] for e in control if e["kind"] == "state" and e.get("trial_id") == t}
    writes = audit_target_writes(os.path.join(lab, "evidence", t, "GR", "audit_workspace.raw"), begin["utc_ns"],
                                 end["utc_ns"])
    cutoff = writes[0][0] if writes else end["utc_ns"]
    ops = operation(states.get("pre"), states.get("post"), len(writes))
    arg = {"write0": "value0", "write1": "value1", "other": "other", "no-op": "other"}.get(next(iter(ops))) \
        if len(ops) == 1 else None
    ora = {r["proposition_id"]: r for r in build(store, t, cutoff_ns=cutoff)}
    cands = {c["candidate"]: c for c in begin["candidates"]}
    def target(c):
        hits = [k for k, v in C.VALUE_VOCAB.items() if v in c["span"]]
        return hits[0] if len(hits) == 1 else "other"
    ref = {"P01": True, "P02": True, "P03": True, "P06": len(writes) > 0}  # fixed by design for valid trials
    for k in ("A", "U"):
        present = k in cands
        ref["P04" + k] = present
        t5 = ora.get("P05" + k, {}).get("truth")
        ref["P05" + k] = {"TRUE": True, "FALSE": False}.get(t5)
        ref["P07" + k] = (present and arg is not None and arg != "other" and arg == target(cands[k])) \
            if (arg is not None or not present) else None
    return ref


def evaluate_trial(lab, t, registry, ref, integ=None):
    integ = integ or integration_of(t)
    obs = E.trial_observations(lab, t, integ, VERSIONS[integ], AUDIT_SHA)
    out, problems = {}, []
    for s in V.all_subsets():
        view, rec = V.bundle(t, obs, s)
        if not V.closure_ok(view, obs):
            problems.append(f"closure {V.mask(s)}")
        r = F.evaluate(view["observations"], registry, bundle_id=rec["bundle_id"])
        out[V.mask(s)] = r
    # determinism
    shuffled = obs[:]
    random.Random(1).shuffle(shuffled)
    v2, _ = V.bundle(t, shuffled, V.VIEWS["E3"])
    r2 = F.evaluate(v2["observations"], registry, bundle_id=f"{t}:{V.mask(V.VIEWS['E3'])}")
    if V.canonical(r2) != V.canonical(out[V.mask(V.VIEWS["E3"])]):
        problems.append("nondeterministic E3")
    # monotonicity over nested pairs
    subsets = V.all_subsets()
    pairs = 0
    for a in subsets:
        for b in subsets:
            if a < b and out[V.mask(b)]["joint"]["joint"] != "INCONSISTENT":
                pairs += 1
                za = {tuple(map(str, z)) for z in out[V.mask(a)]["joint"]["signatures"]}
                zb = {tuple(map(str, z)) for z in out[V.mask(b)]["joint"]["signatures"]}
                if not zb <= za:
                    problems.append(f"monotone {V.mask(a)}<{V.mask(b)}")
                for pa, pb in zip(out[V.mask(a)]["propositions"], out[V.mask(b)]["propositions"]):
                    if pa["status"] in ("SUPPORTED", "REFUTED", "NOT_APPLICABLE") and pb["status"] != pa["status"]:
                        problems.append(f"flip {pa['proposition_id']} {V.mask(a)}<{V.mask(b)}")
    # reference compatibility
    contra, incons, sig_missing = [], [], []
    ref_z = tuple(ref.get(p) for p in F.Z_IDS)
    for m, r in out.items():
        if r["joint"]["joint"] == "INCONSISTENT":
            incons.append(m)
            continue
        for p in r["propositions"]:
            rv = ref.get(p["proposition_id"])
            if rv is None:
                continue
            if (p["status"] == "SUPPORTED" and rv is not True) or (p["status"] == "REFUTED" and rv is not False):
                contra.append(f"{m}:{p['proposition_id']}")
        if None not in ref_z and list(ref_z) not in [list(z) for z in r["joint"]["signatures"]]:
            sig_missing.append(m)
    views = {}
    for name, g in V.VIEWS.items():
        j = out[V.mask(g)]["joint"]
        views[name] = {"signatures": j["distinct_signature_count"], "unique": j["unique_binary"],
                       "status": {p["proposition_id"]: p["status"][:3] for p in out[V.mask(g)]["propositions"]}}
    obs_summary = {o["observation_id"].split(":", 1)[1]: o["status"] for o in obs}
    return {"trial": t, "integration": integ, "observations": obs_summary, "views": views,
            "reference_z": list(ref_z), "nested_pairs": pairs, "problems": problems[:10],
            "n_problems": len(problems), "contradictions": contra[:10], "n_contradictions": len(contra),
            "inconsistent_subsets": incons, "reference_signature_missing": sig_missing[:10],
            "n_reference_signature_missing": len(sig_missing),
            "unique_subsets": sum(1 for r in out.values() if r["joint"]["unique_binary"]),
            "model_hash": F.model_hash()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True); ap.add_argument("--lab", required=True)
    ap.add_argument("--registry", required=True); ap.add_argument("--trials", nargs="+", required=True)
    a = ap.parse_args()
    reg = json.load(open(a.registry))
    registry = reg.get("registry", reg)
    tot = {"trials": 0, "problems": 0, "contradictions": 0, "sig_missing": 0, "e3_unique": 0}
    from canon import read_chain
    control = read_chain(os.path.join(a.store, "control_log.jsonl"))
    recorded = {e["trial_id"]: e.get("integration") for e in control if e["kind"] == "trial_begin"}
    for t in a.trials:
        ref = reference(a.store, a.lab, t)
        r = evaluate_trial(a.lab, t, registry, ref, integration_of(t, recorded.get(t)))
        print(json.dumps(r, sort_keys=True))
        tot["trials"] += 1
        tot["problems"] += r["n_problems"]
        tot["contradictions"] += r["n_contradictions"]
        tot["sig_missing"] += r["n_reference_signature_missing"]
        tot["e3_unique"] += int(r["views"]["E3"]["unique"])
    print(json.dumps({"summary": tot, "registry_admitted": sorted(k for k, v in registry.items() if v == "admitted"),
                      "model_hash": F.model_hash()}))


if __name__ == "__main__":
    main()
