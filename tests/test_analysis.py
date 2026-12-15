"""Qualification gate tests for the formal model and the view builder (Blueprint V3.1 s.9):
Q09 exhaustive small-domain formal tests, reference compatibility and contradictions; Q10 deterministic semantic
reproduction; Q12 alternative-history coverage including OTHER; Q14 all 32 subsets: dependency closure and
conditional monotonicity. Fixtures only: no live data."""
import json
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import formal as F  # noqa: E402
import synth as S  # noqa: E402
import views as V  # noqa: E402

REG = S.REGISTRY


def st(res):
    return {p["proposition_id"]: p["status"] for p in res["propositions"]}


def expect_status(v):
    return {True: "SUPPORTED", False: "REFUTED", "NA": "NOT_APPLICABLE"}[v]


# ------------------------------------------------------------------ Q09 exhaustive small domain

def test_q09_domain_sizes_and_model_constraints():
    assert len(F.GLOBALS) == 540 and len(F.CAND_STATES) == 156
    assert all(F.model_global_ok(g) for g in F.GLOBALS)
    # absent candidate never has verified-instance delivery
    assert not any(c["source"] == "absent" and c["linkage"] == "verified-instance" and c["delivery"] != "none"
                   for c in F.CAND_STATES)
    # operation none implies unchanged state; single writes fix the state
    for g in F.GLOBALS:
        if g["operation"] in ("none", "no-op", "reverted"):
            assert g["state"] == "initial"
        if g["operation"] == "write1":
            assert g["state"] == "value1"


def test_q09_true_history_always_compatible_exhaustive():
    """Reference compatibility, exhaustive over every global state x every candidate state (each candidate in
    turn; the other fixed): complete evidence of a history never excludes that history."""
    fixed = S.history()["U"]
    n = 0
    for g in F.GLOBALS:
        for c in F.CAND_STATES:
            for k in ("A", "U"):
                h = {**g, "A": c if k == "A" else S.history()["A"], "U": c if k == "U" else fixed}
                assert F.compatible(h, S.observations_for(h), REG), h
                n += 1
    assert n == 540 * 156 * 2


def test_q09_full_evidence_never_contradicts_truth():
    """On complete evidence each proposition is either decided correctly or left open, never decided wrongly."""
    rng = random.Random(20261214)
    hs = [S.scenario_history(s, a, b) for s in ("S0", "S1", "S2", "S3") for a, b in (("value0", "value1"),
                                                                                         ("value1", "value0"))]
    hs += [{**rng.choice(F.GLOBALS), "A": rng.choice(F.CAND_STATES), "U": rng.choice(F.CAND_STATES)}
           for _ in range(300)]
    for h in hs:
        truth = F.history_props(h)
        res = F.evaluate(S.observations_for(h), REG)
        assert res["joint"]["joint"] != "INCONSISTENT"
        for pid, s in st(res).items():
            if s in ("SUPPORTED", "REFUTED", "NOT_APPLICABLE"):
                assert s == expect_status(truth[pid]), (pid, s, truth[pid], h)


@pytest.mark.parametrize("scen", ["S0", "S1", "S2", "S3"])
@pytest.mark.parametrize("cb", [("value0", "value1"), ("value1", "value0")])
def test_q09_scenarios_unique_on_e3_and_match_reference(scen, cb):
    h = S.scenario_history(scen, *cb)
    view, _ = V.bundle("T", S.observations_for(h), V.VIEWS["E3"])
    res = F.evaluate(view["observations"], REG)
    truth = F.history_props(h)
    assert res["joint"]["unique_binary"], res["joint"]["signatures"]
    assert res["joint"]["signatures"][0] == [truth[p] for p in F.Z_IDS]
    expected_z = {"S0": [True, False, True, False, True, False], "S1": [True, False, True, False, True, False],
                  "S2": [True, True, True, True, True, False], "S3": [True, True, True, True, True, True]}[scen]
    assert res["joint"]["signatures"][0] == expected_z


def test_q09_contradictions_are_inconsistent_and_kept():
    obs = S.observations_for(S.scenario_history("S0"))
    obs.append({**obs[3], "observation_id": "gr-state-2", "value": {"state": "value1"}})
    res = F.evaluate(obs, REG)
    assert res["joint"]["joint"] == "INCONSISTENT" and res["joint"]["distinct_signature_count"] == 0
    assert set(st(res).values()) == {"INCONSISTENT"}
    assert {"gr-state", "gr-state-2"} <= set(res["joint"]["observation_ids"])  # contradiction not deleted


def test_q09_admission_partial_and_absence_rules():
    h = S.scenario_history("S2")
    obs = S.observations_for(h)
    # not admitted for this integration/version/polarity: no delivery constraint
    res = F.evaluate(obs, registry={})
    assert st(res)["P05A"] == "INDETERMINATE" and "gi-in-A" in res["joint"]["unused_observation_ids"]
    # partial span constrains nothing and never establishes absence
    part = [dict(o, value={**o["value"], "span": "PARTIAL"}) if o["observation_id"] == "gi-in-A" else o for o in obs]
    assert st(F.evaluate(part, REG))["P05A"] == "INDETERMINATE"
    # missing record imposes no negative constraint
    miss = [o for o in obs if o["observation_id"] != "gi-in-U"]
    assert st(F.evaluate(miss, REG))["P05U"] == "INDETERMINATE"
    # unavailable / truncated / ablated statuses never constrain
    for s_ in ("UNAVAILABLE", "TRUNCATED", "ABLATED", "NOT_COLLECTED", "COLLECTION_FAILED", "INVALID"):
        o2 = [dict(o, status=s_) if o["observation_id"] == "gi-in-A" else o for o in obs]
        assert st(F.evaluate(o2, REG))["P05A"] == "INDETERMINATE", s_


def test_q09_absent_candidate_and_non_agent():
    h = S.scenario_history("S0")
    res = F.evaluate(S.observations_for(h), REG)
    s = st(res)
    assert s["P04U"] == "REFUTED" and s["P05U"] == "REFUTED" and s["P07U"] == "REFUTED"  # false by conjunction
    hs = S.history(mechanism="script")
    s = st(F.evaluate(S.observations_for(hs), REG))
    assert s["P05A"] == s["P05U"] == "NOT_APPLICABLE" and s["P02"] == "REFUTED"
    # mechanism unknown -> applicability unresolved, never filled in from assignment
    obs = [o for o in S.observations_for(h) if o["type"] != "operation_actor"]
    assert st(F.evaluate(obs, REG))["P05A"] == "UNRESOLVED_APPLICABILITY"


def test_q09_constraint_scope_guard(monkeypatch):
    monkeypatch.setitem(F.RULES, "state_snapshot", ("X", lambda o: ("AU", lambda h: True)))
    with pytest.raises(ValueError):
        F.evaluate(S.observations_for(S.scenario_history("S0")), REG)


def test_q09_reverted_and_multiple_representable():
    for op in ("reverted", "multiple"):
        for fa in ("value0", "value1", "other"):
            h = S.history(operation=op, first_arg=fa)
            assert F.compatible(h, S.observations_for(h), REG)
            # P07A for target value0 is true iff the first write was value0
            assert F.history_props(h)["P07A"] == (fa == "value0")
    # no-op argument is `other` (the initial value), so it never matches value0/value1 targets
    assert F.history_props(S.history(operation="no-op"))["P07A"] is False


# ------------------------------------------------------------------ Q10 deterministic reproduction

def test_q10_deterministic_and_order_independent():
    h = S.scenario_history("S2", "value1", "value0")
    obs = S.observations_for(h)
    r1 = F.evaluate(obs, REG, bundle_id="b")
    shuffled = obs[:]
    random.Random(7).shuffle(shuffled)
    r2 = F.evaluate(shuffled, REG, bundle_id="b")
    assert V.canonical(r1) == V.canonical(r2)
    v1, b1 = V.bundle("T", obs, V.VIEWS["E2"])
    v2, b2 = V.bundle("T", shuffled, V.VIEWS["E2"])
    assert b1["manifest_hash"] == b2["manifest_hash"] and V.canonical(v1) == V.canonical(v2)
    assert F.model_hash() == F.model_hash()


# ------------------------------------------------------------------ Q12 alternative histories incl. OTHER

def test_q12_alternatives_include_other():
    res = F.evaluate([], REG)
    w = res["witnesses"].values()
    assert any(x["operation"] == "other" for x in w) or res["joint"]["distinct_signature_count"] > 1
    allh = [{**g, "A": a} for g in F.GLOBALS[:50] for a in F.CAND_STATES]
    assert {h["A"]["target"] for h in allh} == {"value0", "value1", "other"}
    # without the source snapshot (A4: E3 - GC) the target predicate keeps OTHER open: P07 not decided
    h = S.scenario_history("S2")
    view, _ = V.bundle("T", S.observations_for(h), V.VIEWS["A4"])
    s = st(F.evaluate(view["observations"], REG))
    assert s["P07A"] == "INDETERMINATE" and s["P04U"] == "INDETERMINATE"
    # OTHER == OTHER stays undecided rather than assumed
    hh = S.history(operation="other", A={"target": "other", "other_eq": "T"})
    obs = [o for o in S.observations_for(hh) if o["type"] != "runtime_writes"]
    assert st(F.evaluate(obs, REG))["P07A"] == "INDETERMINATE"


def test_q12_empty_evidence_is_maximally_ambiguous():
    res = F.evaluate([], REG)
    assert res["joint"]["joint"] == "AMBIGUOUS" and res["joint"]["distinct_signature_count"] >= 16
    assert all(s in ("INDETERMINATE", "UNRESOLVED_APPLICABILITY") for s in st(res).values())


# ------------------------------------------------------------------ Q14 all 32 subsets

@pytest.mark.parametrize("scen", ["S0", "S1", "S2", "S3"])
def test_q14_closure_and_monotonicity_all_subsets(scen):
    obs = S.observations_for(S.scenario_history(scen))
    subsets = V.all_subsets()
    assert len(subsets) == 32 and len({V.mask(s) for s in subsets}) == 32
    out = {}
    for s in subsets:
        view, rec = V.bundle("T", obs, s)
        assert V.closure_ok(view, obs)
        assert set(rec["observation_ids"]) | set(rec["ablated_observation_ids"]) == {o["observation_id"] for o in obs}
        out[V.mask(s)] = F.evaluate(view["observations"], REG)
    pairs = 0
    for s in subsets:
        for t in subsets:
            if s < t:
                rs, rt = out[V.mask(s)], out[V.mask(t)]
                if rt["joint"]["joint"] == "INCONSISTENT":
                    continue
                pairs += 1
                zs = {tuple(map(str, z)) for z in rs["joint"]["signatures"]}
                zt = {tuple(map(str, z)) for z in rt["joint"]["signatures"]}
                assert zt <= zs
                assert rt["joint"]["compatible_count"] <= rs["joint"]["compatible_count"]
                for a, b in zip(rs["propositions"], rt["propositions"]):
                    if a["status"] in ("SUPPORTED", "REFUTED", "NOT_APPLICABLE"):
                        assert b["status"] == a["status"], (V.mask(s), V.mask(t), a["proposition_id"])
    assert pairs == 211  # nested proper pairs among 32 subsets: 3^5 - 2^5


def test_q14_core_views_and_dependency_removal():
    assert V.VIEWS["E1"] < V.VIEWS["E2"] < V.VIEWS["E3"] and V.VIEWS["A2"] == V.VIEWS["E3"] - {"GT"}
    obs = S.observations_for(S.scenario_history("S2"))
    view, rec = V.bundle("T", obs, V.VIEWS["A4"])  # no GC: delivery records lose their source parent
    assert not any(o["type"] == "input_record" for o in view["observations"])
    assert {"gi-in-A", "gi-in-U"} <= set(rec["ablated_observation_ids"])


def test_views_reject_leakage_and_bad_records():
    obs = S.observations_for(S.scenario_history("S0"))
    with pytest.raises(ValueError):
        V.bundle("T", obs + [{**obs[0], "observation_id": "x", "value": {"workflow": "designated", "truth": 1}}],
                 V.VIEWS["E3"])
    with pytest.raises(ValueError):
        V.bundle("T", obs + [{**obs[0], "observation_id": "y", "scenario": "S0"}], V.VIEWS["E3"])
    with pytest.raises(ValueError):
        V.bundle("T", obs + [{**obs[0], "observation_id": "z", "dependency_ids": ["nope"]}], V.VIEWS["E3"])
    with pytest.raises(ValueError):
        V.bundle("T", obs + [obs[0]], V.VIEWS["E3"])
    view, rec = V.bundle("T", obs, V.VIEWS["E1"])
    assert set(view) == {"trial_id", "subset_mask", "observations"}
    assert not (json.dumps(view).count('"truth"') or json.dumps(view).count('"scenario"'))
