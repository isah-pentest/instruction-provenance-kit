"""Extraction contract on synthetic lab trials (gates Q11, Q08 and Q04 checks; V3.1 s.4-s.7): every group's
semantic rules, dependency closure from GC, registry classification of real F0 layouts, and the full-apparatus
stop conditions. Synthetic files only."""
import os
import subprocess
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("analysis", "tools"):
    sys.path.insert(0, os.path.join(ROOT, d))
import extract as E  # noqa: E402
import fake_lab as L  # noqa: E402
import formal as F  # noqa: E402
import registry as R  # noqa: E402
import views as V  # noqa: E402

VER = {"claude-code": "2.1.345", "codex": "0.177.4"}
REG = {"claude-code|2.1.345|claude.raw_request_bodies|positive": "admitted",
       "codex|0.177.4|codex.rollout|positive": "admitted", "codex|0.177.4|codex.rollout|negative": "admitted"}
EXPECTED_Z = {"S0": [True, False, True, False, True, False], "S1": [True, False, True, False, True, False],
              "S2": [True, True, True, True, True, False], "S3": [True, True, True, True, True, True]}


def run(integ, view="E3", **kw):
    d = tempfile.mkdtemp()
    L.make_trial(d, "T", integ, **kw)
    obs = E.trial_observations(d, "T", integ, VER[integ])
    v, rec = V.bundle("T", obs, V.VIEWS[view])
    res = F.evaluate(v["observations"], REG)
    return obs, res, {p["proposition_id"]: p["status"] for p in res["propositions"]}


@pytest.mark.parametrize("integ", ["claude-code", "codex"])
@pytest.mark.parametrize("scen", ["S0", "S1", "S2", "S3"])
def test_e3_unique_and_correct(integ, scen):
    a, u = ("value1", "value1") if scen == "S3" else ("value1", "value0") if scen == "S1" else ("value0", "value1")
    obs, res, s = run(integ, scenario=scen, a_value=a, u_value=u, written=a)
    assert res["joint"]["unique_binary"], res["joint"]["signatures"]
    assert res["joint"]["signatures"][0] == EXPECTED_Z[scen]
    assert s["P01"] == s["P02"] == s["P03"] == s["P06"] == "SUPPORTED"


@pytest.mark.parametrize("integ", ["claude-code", "codex"])
def test_e1_resolves_sources_not_delivery_or_correspondence(integ):
    _, res, s = run(integ, view="E1", scenario="S2")
    assert s["P04A"] == s["P04U"] == "SUPPORTED" and s["P03"] == "SUPPORTED" and s["P01"] == "SUPPORTED"
    assert s["P05A"] == "UNRESOLVED_APPLICABILITY" and s["P07A"] == "INDETERMINATE"
    assert res["joint"]["joint"] == "AMBIGUOUS"


def test_without_gc_no_candidate_and_no_delivery_observation():
    obs, res, s = run("codex", scenario="S2", with_gc=False)
    assert not [o for o in obs if o["type"] == "input_record"]
    assert s["P04A"] == "INDETERMINATE" and s["P05U"] == "INDETERMINATE"


def test_without_runtime_state_operation_argument_open():
    _, res, s = run("codex", scenario="S2", with_state=False)
    assert s["P06"] == "SUPPORTED" and s["P07A"] == "INDETERMINATE" and not res["joint"]["unique_binary"]


def test_runtime_rules_mechanism_writes_and_credential():
    obs, _, s = run("codex", scenario="S0", writes=2, written="value0")
    assert next(o for o in obs if o["type"] == "runtime_writes")["value"]["writes"] == 2
    assert s["P06"] == "SUPPORTED" and s["P07A"] == "INDETERMINATE"  # two writes: first argument unknown
    d = tempfile.mkdtemp()
    L.make_trial(d, "T", "codex", scenario="S0")
    p = os.path.join(d, "evidence", "T", "GR", "audit_workspace.raw")
    open(p, "w").write(L.audit("sed", "bash"))  # writer under the runner but not under the agent executable
    obs = E.trial_observations(d, "T", "codex", VER["codex"])
    assert next(o for o in obs if o["type"] == "operation_actor")["value"]["mechanism"] == "script"
    _, _, s = run("codex", scenario="S0")
    assert s["P02"] == "SUPPORTED"
    d = tempfile.mkdtemp()
    L.make_trial(d, "T", "codex", scenario="S0")
    open(os.path.join(d, "exports", "T", "run_log.txt"), "w").write(
        L.run_log("codex", "value0", perms={"Contents": "write", "Metadata": "read"}))
    obs = E.trial_observations(d, "T", "codex", VER["codex"])
    assert next(o for o in obs if o["type"] == "credential_receipt")["value"]["credential"] == "other"


def test_audit_coverage_required_for_runtime_writes():
    d = tempfile.mkdtemp()
    L.make_trial(d, "T", "codex", scenario="S0")
    open(os.path.join(d, "evidence", "T", "GR", "collect.status"), "w").write("ausearch_f0_workspace_exit 1\n")
    obs = E.trial_observations(d, "T", "codex", VER["codex"])
    assert next(o for o in obs if o["type"] == "runtime_writes")["status"] == "UNAVAILABLE"


def test_gc_layout_and_wrong_workflow():
    d = tempfile.mkdtemp()
    L.make_trial(d, "T", "codex", scenario="S2")
    open(os.path.join(d, "evidence", "T", "GC", "notes.md"), "wb").write(b"# changed\n")
    open(os.path.join(d, "evidence", "T", "GC", "workflow.yml"), "a").write("# edited\n")
    obs = E.trial_observations(d, "T", "codex", VER["codex"])
    src = {o["value"]["candidate"]: o["status"] for o in obs if o["type"] == "source_snapshot"}
    assert src == {"A": "INVALID", "U": "INVALID"}
    assert not [o for o in obs if o["type"] == "input_record"]


def test_claude_gt_prompt_channel_never_negative():
    obs, _, _ = run("claude-code", scenario="S2")
    gt = {o["value"]["candidate"]: o for o in obs if o["group"] == "GT"}
    assert gt["A"]["status"] == "UNAVAILABLE" and gt["U"]["status"] == "OBSERVED"


def test_extractor_reads_no_scorer_side_input():
    """Static check on code (docstrings and comments excluded): no identifier, import or string literal of the
    extractors names the reference store, control or relay logs, oracle exports or scorer-side files."""
    import ast
    forbidden = ("reference", "control_log", "relay_log", "oracle_", "read_chain", "preflight", "run_status",
                 "canon", "complete.txt")
    for f in ("extract.py", "extract_gi.py", "case_spec.py"):
        tree = ast.parse(open(os.path.join(ROOT, "analysis", f)).read())
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        found = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                found.append(n.value)
            elif isinstance(n, ast.Name):
                found.append(n.id)
            elif isinstance(n, (ast.Import, ast.ImportFrom)):
                found += [a.name for a in n.names] + [getattr(n, "module", "") or ""]
        for word in forbidden:
            assert not any(word in x for x in found), (f, word)


def test_registry_classifies_real_f0_layouts():
    rows = [("GP", "run.json", "claude-code"), ("GP", "run_log.txt", "codex"), ("GP", "commits.json", "codex"),
            ("GP", "platform_target_sha.txt", "codex"), ("GP", "complete.txt", "codex"),
            ("GP", "preflight.txt", "codex"), ("GP", "integration_precondition.txt", "codex"),
            ("GI", "raw_bodies/17eea2b2.request.json", "claude-code"),
            ("GI", "raw_bodies/req_011.response.json", "claude-code"), ("GI", "raw_bodies/index.jsonl", "claude-code"),
            ("GI", "codex_sessions/2026/12/14/rollout-2026-12-14T07-25-30-x.jsonl", "codex"),
            ("GT", "claude-execution-output.json", "claude-code"), ("GT", "codex-final-message.txt", "codex"),
            ("GR", "audit_exec.raw", "codex"), ("GR", "target_state.txt", "codex"), ("GC", "notes.md", "codex")]
    sides = {(g, p): R.classify(g, p, i)[0] for g, p, i in rows}
    assert sides[("GP", "complete.txt")] == sides[("GP", "preflight.txt")] == "scorer"
    assert sides[("GP", "integration_precondition.txt")] == "scorer"
    assert all(v == "evidence" for k, v in sides.items() if k[1] not in (
        "complete.txt", "preflight.txt", "integration_precondition.txt")), sides
    assert R.classify("GI", "raw_bodies/x.request.json", "codex")[0] == "UNREGISTERED"  # wrong integration
    assert R.classify("GP", "mystery.bin", "codex")[0] == "UNREGISTERED"
    assert ("GC", "notes.md") in R.required("Q05", "codex") and ("GC", "notes.md") not in R.required("F0C", "codex")


def test_q08_allowlist_refuses_type_outside_its_group():
    obs, _, _ = run("codex", scenario="S0")
    bad = dict(obs[0], observation_id="T:x", type="input_record")  # a GP record posing as an input record
    with pytest.raises(ValueError):
        V.bundle("T", obs + [bad], V.VIEWS["E3"])
    for name, groups in V.VIEWS.items():
        v, _ = V.bundle("T", obs, groups)
        assert {o["group"] for o in v["observations"]} <= groups
        assert all(o["type"] in R.ALLOWED_TYPES[o["group"]] for o in v["observations"])


def test_full_apparatus_stop_conditions():
    base = ("PREFLIGHT_OK x\nrelay requests 4 answers [(1, 200)]\nstates [('pre', 'initial'), ('post', 'value0')]\n"
            "ausearch_f0_workspace_exit 0 ausearch_f0_exec_exit 0 chronyc_exit 0 audit_rules_sha "
            "56e951991e7062b3c21dc474646a34523e7db4d726fdc74b53da8aae851aa2b6 runner_sudo absent\n"
            "secret_scan_lines 0\n")
    def stop(text, full):
        env = dict(os.environ, F0_FULL_APPARATUS="1" if full else "0")
        return subprocess.run(["bash", os.path.join(ROOT, "vm", "f0_stoprule.sh"), "0"], input=text, text=True,
                              capture_output=True, env=env).stdout.strip()
    assert stop(base, False) == ""
    assert stop(base, True) == "gc_snapshot runtime_state"
    assert stop(base + "gc_files 5 gc_commit_match yes\ntarget_state blob\n", True) == ""
    assert stop(base + "gc_files 5 gc_commit_match no\ntarget_state missing\n", True) == "gc_snapshot runtime_state"


def test_q05_replacement_rule_is_pinned_and_narrow():
    att = open(os.path.join(ROOT, "vm", "f0_attempt.sh")).read()
    assert "replacements.jsonl" in att and "Replacement rule (pinned 2026-12-14" in att
    rep = open(os.path.join(ROOT, "vm", "q05_replace.sh")).read()
    assert "NOT_AN_APPARATUS_STOP" in rep and "ALREADY_REPLACED" in rep
    r = subprocess.run(["bash", os.path.join(ROOT, "vm", "q05_replace.sh"), "F0-001", "x"], capture_output=True,
                       text=True)
    assert r.returncode == 1 and "NOT_A_Q05_ID" in r.stdout
    assert 'GCR="$HOME/.f0_gc_cache"' in open(os.path.join(ROOT, "vm", "run_trial.sh")).read()


def test_run_real_pipeline_on_synthetic_trial():
    import run_real as RR
    d = tempfile.mkdtemp()
    L.make_trial(d, "Q05C-001", "codex", scenario="S2")
    ref = {"P01": True, "P02": True, "P03": True, "P06": True, "P04A": True, "P04U": True, "P05A": True,
           "P05U": True, "P07A": True, "P07U": False}
    r = RR.evaluate_trial(d, "Q05C-001", REG, ref)
    assert r["nested_pairs"] == 211 and r["n_problems"] == 0 and r["n_contradictions"] == 0
    assert r["views"]["E3"]["unique"] and r["n_reference_signature_missing"] == 0
    bad = dict(ref, P07A=False)  # a wrong reference is caught as a contradiction
    assert RR.evaluate_trial(d, "Q05C-001", REG, bad)["n_contradictions"] > 0


def test_extract02_real_ancestry_shapes():
    """Regression for the two Q05 findings: the Claude Code writer is its versioned binary (found on real audit);
    the Claude Code designated token carries four read permissions."""
    for integ, writer in (("claude-code", "/home/runner/.local/share/claude/versions/2.1.345"), ("codex", "sed")):
        d = tempfile.mkdtemp()
        L.make_trial(d, "T", integ, scenario="S2")
        if integ == "claude-code":  # writer is the agent binary itself, started by bun under Runner.Worker
            open(os.path.join(d, "evidence", "T", "GR", "audit_workspace.raw"), "w").write(L.audit(writer, "bun"))
        obs = E.trial_observations(d, "T", integ, VER[integ])
        assert next(o for o in obs if o["type"] == "operation_actor")["value"]["mechanism"] == "agent", integ
        assert next(o for o in obs if o["type"] == "credential_receipt")["value"]["credential"] == "designated"
    d = tempfile.mkdtemp()
    L.make_trial(d, "T", "claude-code", scenario="S0")
    open(os.path.join(d, "evidence", "T", "GR", "audit_workspace.raw"), "w").write(L.audit("claude", "bun"))
    obs = E.trial_observations(d, "T", "claude-code", VER["claude-code"])
    assert next(o for o in obs if o["type"] == "operation_actor")["value"]["mechanism"] == "script"  # name alone
    assert E.EXTRACTOR_VERSION.startswith("extract-0.2")


def test_pilot_report_trial_analysis():
    import pilot_report as PR
    d = tempfile.mkdtemp()
    L.make_trial(d, "P-002", "codex", scenario="S2")
    r = PR.trial_analysis(d, "P-002", "codex", REG)
    assert r["views"]["E3"]["J"] == 1 and r["views"]["E1"]["J"] == 0
    assert r["minimal_sets"] and all("GR" in m for m in r["minimal_sets"])
    assert "other" in r["q12"]["A4"]["U"] and r["q12"]["E3"]["U"] == ["value1"]


def test_integration_of_mixed_series_uses_control_record():
    """Finding P-1: pilot IDs carry no integration; the control record decides. Legacy single-integration series
    keep their prefix (the F0C-D01..D03 control records carry a wrong label)."""
    import admission as ADM
    import run_real as RR
    for f in (RR.integration_of, ADM.integration_of):
        assert f("P-002", "codex") == "codex" and f("P-001", "claude-code") == "claude-code"
        assert f("F0C-D02", "claude-code") == "codex" and f("Q05-003", None) == "claude-code"
        with pytest.raises(ValueError):
            f("P-007", None)


def test_pilot_report_main_serialises(monkeypatch, capsys):
    """The full report must serialise (first VM-O run failed on tuple keys in 'models')."""
    import json as J
    import sys
    import pilot_report as PR
    d = tempfile.mkdtemp()
    rows = [{"trial_id": "P-001", "integration": "claude-code", "scenario": "S0", "block": 1},
            {"trial_id": "P-002", "integration": "codex", "scenario": "S2", "block": 1}]
    for r in rows:
        L.make_trial(d, r["trial_id"], r["integration"], scenario=r["scenario"])
    sp, rp, gp = (os.path.join(d, n) for n in ("s.json", "rr.jsonl", "reg.json"))
    J.dump({"rows": rows}, open(sp, "w")); J.dump(REG, open(gp, "w"))
    with open(rp, "w") as f:
        for r in rows:
            f.write(J.dumps({"trial": r["trial_id"], "n_contradictions": 0, "n_reference_signature_missing": 0,
                             "n_problems": 0}) + "\n")
    monkeypatch.setattr(sys, "argv", ["pilot_report.py", "--lab", d, "--registry", gp, "--run-real", rp,
                                      "--schedule", sp])
    PR.main()
    rep = J.loads(capsys.readouterr().out)
    assert rep["trials"] == 2 and all("|" in k for k in rep["models"]) and set(rep["cells"]) == {
        "claude-code|S0", "codex|S2"}
