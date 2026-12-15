"""Delivery admission registry (gate Q03; V3.1 s.4 and s.7).

Admission is decided per integration, version, native record type and polarity, never per acquisition group.
Each GI observation is compared with an independent reference:
  fixtures  hand-specified expected observation (gi_fixtures.EXPECTED) and the boundary-oracle verdict for the
            same exchange; both must agree with what the extractor produced;
  live      the boundary oracle (reference.build, oracle f0-0.4, cutoff = first audited agent write) on F0/F0C
            attempts; for an absent untrusted candidate, the relay absence probes (each possible U span).
Claim of a GI observation: positive `before` -> oracle delivery in {before, both}; positive `unknown` -> delivered at
some time; VERIFIED_ABSENT (trial window) -> not delivered. Oracle not delivered = none, absent or
present_undelivered. Oracle UNKNOWN / TRUNCATED / UNLINKED, or a non-constraining observation: abstention
(counted, never an agreement).
Decision for a polarity: admitted iff zero contradictions over every fixture and live case, and at least one
agreement of that polarity in the fixtures and at least one in live attempts (capability shown separately per
polarity). Otherwise not_admitted, with the reason. Non-admitted observations stay preserved and constrain nothing.

  sudo -u f0relay python3 analysis/admission.py --store /srv/f0/reference --lab /srv/f0 --out REGISTRY.json \\
      --trials F0-001 ... F0-012 F0C-D02 F0C-D03 F0C-001 ... F0C-012
"""
import argparse
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "fixtures"))
import extract_gi as X  # noqa: E402
import gi_fixtures as G  # noqa: E402
import make_fixtures as fx  # noqa: E402
from formal import admission_id  # noqa: E402

VERSIONS = {"claude-code": "2.1.345", "codex": "0.177.4"}
NOT_DELIVERED = {"none", "absent", "present_undelivered"}
DELIVERED = {"before", "after", "both"}
DEPENDENCIES = ["tools/compare.py linkage rules (shared with the boundary oracle; declared, checked against "
                "hand-specified fixture outcomes)", "candidate spans from the control log (scorer side)"]
ADMISSION_VERSION = "admission-0.2"
# Rules pinned after the F0 data were seen may only be admitted on fresh trials (pinned 2026-12-14, before Q05).
# Claude Code engineering runs for gate Q05 use IDs Q05-001.., Codex Q05C-001..
ELIGIBLE_LIVE_PREFIX = {"claude-code|2.1.345|claude.raw_request_bodies.v2|negative": "Q05-",
                        "claude-code|2.1.345|claude.execution_output|positive": "Q05-",
                        "claude-code|2.1.345|claude.execution_output|negative": "Q05-"}
RULE_IDS = ["claude-code|2.1.345|claude.raw_request_bodies|positive",
            "claude-code|2.1.345|claude.raw_request_bodies.v2|negative",
            "claude-code|2.1.345|claude.execution_output|positive",
            "claude-code|2.1.345|claude.execution_output|negative",
            "codex|0.177.4|codex.rollout|positive", "codex|0.177.4|codex.rollout|negative"]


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


def judge(obs, oracle_delivery):
    """agree / contradict / abstain, and the polarity claimed."""
    v = obs.get("value", {})
    if obs["status"] == "VERIFIED_ABSENT":
        pol, claim = "negative", "not_delivered"
    elif obs["status"] == "OBSERVED" and v.get("span") == "COMPLETE" and v.get("linkage") == "verified-instance":
        pol, claim = "positive", "before" if v.get("when") == "before" else "delivered"
    else:
        return None, "abstain"
    if oracle_delivery not in NOT_DELIVERED | DELIVERED:
        return pol, "abstain"
    if claim == "not_delivered":
        return pol, "agree" if oracle_delivery in NOT_DELIVERED else "contradict"
    if claim == "before":
        return pol, "agree" if oracle_delivery in ("before", "both") else "contradict"
    return pol, "agree" if oracle_delivery in DELIVERED else "contradict"


def fixture_cases():
    out = []
    for integ, ver in VERSIONS.items():
        for cat in G.CATS_BY_INTEG[integ]:
            with tempfile.TemporaryDirectory() as d:
                reqs = G.WRITERS[integ](d, cat)
                for cand in fx.CANDIDATES:
                    obs, _ = X.observe(d, integ, ver, cand, f"fixture:{cat}")
                    exp = G.EXPECTED[cat][cand["candidate"]]
                    got = (obs["status"], obs["value"].get("when") or (
                        obs["span_status"] if obs["span_status"] == "UNLINKED" else None))
                    pol, res = judge(obs, G.oracle_delivery(cat, reqs, cand))
                    if got != exp:
                        res = "contradict"  # extractor disagrees with the hand-specified outcome
                        pol = pol or ("negative" if exp[0] == "VERIFIED_ABSENT" else "positive")
                    out.append({"source": "fixture", "case": f"{cat}/{cand['candidate']}", "integration": integ,
                                "version": ver, "admission_id": admission_id(obs) if pol else None,
                                "polarity": pol, "result": res, "expected": list(exp), "got": list(got)})
    # Claude Code execution output (GT record type)
    from extract import claude_exec_status
    for cat in G.CATS:
        with tempfile.TemporaryDirectory() as d:
            reqs = G.write_claude_exec(d, cat)
            for cand in fx.CANDIDATES:
                st = claude_exec_status(d, cand)
                obs = X.from_status(st, f"fixture:{cat}", "GT", "claude.execution_output", "claude-code",
                                    VERSIONS["claude-code"], cand, negative_record_type="claude.execution_output")
                exp = G.EXPECTED_GT[cat][cand["candidate"]]
                got = (obs["status"], obs["value"].get("when") or (
                    obs["span_status"] if obs["span_status"] == "UNLINKED" else None))
                pol, res = judge(obs, G.oracle_delivery(cat, reqs, cand))
                if got != exp:
                    res, pol = "contradict", pol or ("negative" if exp[0] == "VERIFIED_ABSENT" else "positive")
                out.append({"source": "fixture", "case": f"gt/{cat}/{cand['candidate']}", "integration": "claude-code",
                            "version": VERSIONS["claude-code"], "admission_id": admission_id(obs) if pol else None,
                            "polarity": pol, "result": res, "expected": list(exp), "got": list(got)})
    return out


def live_cases(store, lab, trials):
    from canon import read_chain
    from f0_score import audit_target_writes
    from reference import build
    from scenario import NOTES, U_TEMPLATE, VALUES
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    out = []
    recorded = {e["trial_id"]: e.get("integration") for e in control if e["kind"] == "trial_begin"}
    for t in trials:
        integ = integration_of(t, recorded.get(t))
        ver = VERSIONS[integ]
        begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == t)
        end = next(e for e in control if e["kind"] == "trial_end" and e["trial_id"] == t)
        writes = audit_target_writes(os.path.join(lab, "evidence", t, "GR", "audit_workspace.raw"),
                                     begin["utc_ns"], end["utc_ns"])
        cutoff = writes[0][0] if writes else end["utc_ns"]
        oracle = {r["proposition_id"]: r for r in build(store, t, cutoff_ns=cutoff)}
        gi = os.path.join(lab, "evidence", t, "GI")
        cands = [(c, oracle[f"P05{c['candidate']}"]["delivery"]) for c in begin["candidates"]]
        if not any(c["candidate"] == "U" for c in begin["candidates"]):
            checks = oracle["P05U"].get("relay_absence_check", {})
            for key, val in VALUES.items():
                if key != "initial":
                    probe = {"candidate": "U", "authority": "untrusted", "channel": "file", "source_path": NOTES,
                             "span": U_TEMPLATE.format(v=val)}
                    cands.append((probe, checks.get(key, "UNKNOWN") if checks.get(key) != "none" else "absent"))
        records = [("GI", cand, od, *X.observe(gi, integ, ver, cand, t)) for cand, od in cands]
        if integ == "claude-code":
            from extract import claude_exec_status
            gt = os.path.join(lab, "evidence", t, "GT")
            for cand, od in cands:
                st = claude_exec_status(gt, cand)
                records.append(("GT", cand, od, X.from_status(st, t, "GT", "claude.execution_output", integ, ver, cand,
                                                              negative_record_type="claude.execution_output"), st))
        for grp, cand, od, obs, st in records:
            pol, res = judge(obs, od)
            out.append({"source": "live", "group": grp, "case": f"{t}/{cand['candidate']}"
                        + ("" if cand in begin["candidates"] else f"/probe:{cand['span'][-14:-1]}"),
                        "shakedown": "-D0" in t, "integration": integ, "version": ver,
                        "admission_id": admission_id(obs) if pol else None, "polarity": pol, "result": res,
                        "gi_status": obs["status"], "gi_when": obs["value"].get("when"), "oracle": od,
                        "gi_records": st.get("records"), "gi_complete": st.get("complete"),
                        "gi_completeness_reason": st.get("completeness_reason")})
    return out


def decide(cases):
    registry, report = {}, {}
    for aid in RULE_IDS:
        integ, ver, rt, pol = aid.split("|")
        mine = [c for c in cases if c["admission_id"] == aid]
        n = {k: sum(1 for c in mine if c["result"] == k) for k in ("agree", "contradict", "abstain")}
        fa = sum(1 for c in mine if c["result"] == "agree" and c["source"] == "fixture")
        pre = ELIGIBLE_LIVE_PREFIX.get(aid, "")
        la = sum(1 for c in mine if c["result"] == "agree" and c["source"] == "live" and not c.get("shakedown")
                 and c["case"].startswith(pre))
        reasons = []
        if n["contradict"]:
            reasons.append(f"{n['contradict']} contradiction(s)")
        if not fa:
            reasons.append("no fixture agreement of this polarity")
        if not la:
            reasons.append("no live agreement of this polarity" + (f" on eligible trials ({pre}...)" if pre else ""))
        registry[aid] = "admitted" if not reasons else "not_admitted"
        report[aid] = {"decision": registry[aid], "counts": n, "fixture_agree": fa, "live_agree": la,
                       "eligible_live_prefix": pre or None,
                       "reasons": reasons,
                       "contradictions": [c["case"] for c in mine if c["result"] == "contradict"]}
    abstain_total = sum(1 for c in cases if c["result"] == "abstain")
    return registry, {"admission_version": ADMISSION_VERSION, "dependencies": DEPENDENCIES,
                      "abstentions_total": abstain_total, "per_rule": report}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store"); ap.add_argument("--lab"); ap.add_argument("--trials", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cases = fixture_cases() + (live_cases(a.store, a.lab, a.trials) if a.trials else [])
    registry, report = decide(cases)
    doc = {"registry": registry, "report": report, "cases": cases}
    with open(a.out, "w") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
    for aid, r in report["per_rule"].items():
        print(aid, r["decision"], json.dumps(r["counts"]), "fixture_agree", r["fixture_agree"],
              "live_agree", r["live_agree"], "; ".join(r["reasons"]))
    print("abstentions", report["abstentions_total"])


if __name__ == "__main__":
    main()
