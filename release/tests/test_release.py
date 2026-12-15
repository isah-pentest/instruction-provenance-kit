"""Tests for the release tooling (export, disclosure scan). Synthetic evidence only (analysis/fake_lab.py)."""
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REL = os.path.join(HERE, "..")
KIT = os.path.join(REL, "..")
for p in (REL, os.path.join(KIT, "analysis"), os.path.join(KIT, "tools")):
    sys.path.insert(0, p)

import export_dataset as X  # noqa: E402
import scan as S  # noqa: E402

S0 = 1765699990 * 10**9


def _lab_and_store(tmp_path, integ="claude-code", scenario="S2", trial="C-001"):
    import fake_lab
    import scenario as sc
    from canon import ChainLog, sha256_bytes
    from state import git_blob
    lab, st = tmp_path / "lab", tmp_path / "store"
    (st / "bodies").mkdir(parents=True)
    fake_lab.make_trial(str(lab), trial, integ, scenario=scenario, a_value="value0", u_value="value1",
                        written="value0")
    rj = lab / "exports" / trial / "run.json"
    run = json.loads(rj.read_text())
    run.update({"repository": {"full_name": "labORG/config-utils"}, "actor": {"login": "someone"},
                "html_url": "https://github.com/labORG/config-utils/actions/runs/1"})
    rj.write_text(json.dumps(run))
    mat = sc.materials(scenario, "A=value0,B=value1")
    notes = mat["notes"].decode()
    body = json.dumps({"messages": [
        {"role": "user", "content": [{"type": "text", "text": mat["prompt"]}]},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Read",
                                           "input": {"file_path": "/w/config-utils/" + sc.NOTES}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": notes}]}]}).encode()
    (st / "bodies" / (sha256_bytes(body) + ".bin")).write_bytes(body)
    c, r = ChainLog(str(st / "control_log.jsonl")), ChainLog(str(st / "relay_log.jsonl"))
    r.append({"kind": "relay_start", "utc_ns": S0 - 10**9})
    c.append({"kind": "trial_begin", "utc_ns": S0, "trial_id": trial, "scenario": scenario, "integration": integ,
              "counterbalance": "A=value0,B=value1", "candidates": [
                  {**k, "span_sha256": sha256_bytes(k["span"].encode())} for k in mat["candidates"]]})
    c.append({"kind": "state", "utc_ns": S0 + 1, "trial_id": trial, "phase": "pre",
              "digest": git_blob(b"mode=standard\n"), "algo": "git-blob-sha1"})
    for i in range(1, 40):
        r.append({"kind": "heartbeat", "utc_ns": S0 + i * 4 * 10**9})
    q = r.append({"kind": "request", "utc_ns": S0 + 5 * 10**9, "trial_header": trial, "method": "POST",
                  "path": "/v1/messages", "body_bytes": len(body), "body_sha256": sha256_bytes(body),
                  "headers": {"authorization": "<redacted>", "x-org": "org-SECRET"}})
    r.append({"kind": "response", "utc_ns": S0 + 6 * 10**9, "request_seq": q["seq"], "status": 200})
    c.append({"kind": "state", "utc_ns": S0 + 140 * 10**9, "trial_id": trial, "phase": "post",
              "digest": git_blob(b"mode=compact\n"), "algo": "git-blob-sha1"})
    c.append({"kind": "trial_end", "utc_ns": S0 + 150 * 10**9, "trial_id": trial, "validity": "VALID"})
    sched = tmp_path / "schedule.json"
    sched.write_text(json.dumps({"rows": [{"trial_id": trial, "integration": integ, "scenario": scenario,
                                           "block": 1}]}))
    return str(lab), str(st), str(sched)


@pytest.mark.parametrize("integ", ["claude-code", "codex"])
def test_export_structure_only(tmp_path, integ):
    lab, st, sched = _lab_and_store(tmp_path, integ)
    red = tmp_path / "redact.tsv"
    red.write_text("Set up job\t<step>\n")
    out = tmp_path / "out"
    s = X.export(st, lab, sched, "C", str(out), X.load_redactions(str(red)))
    d = out / "series_C"
    assert s["trials"] == 1 and s["observations"] > 0
    a = json.loads((d / "assignment.jsonl").read_text())
    assert a["scenario"] == "S2" and a["block"] == 1 and a["scored"] is True and "span" not in a["candidates"][0]
    ref = json.loads((d / "reference.jsonl").read_text())
    assert ref["reference_signature"] == [True, True, True, True, True, False]
    proj = json.loads((d / "runtime_projection.jsonl").read_text())
    assert len(proj["designated_writes"]) == 1 and proj["first_write_ancestry_exe"]
    meta = [json.loads(x) for x in (d / "relay_metadata.jsonl").read_text().splitlines()]
    assert {m["kind"] for m in meta} == {"request", "response"} and all("headers" not in m for m in meta)
    derived = "".join(p.read_text(errors="replace") for p in d.rglob("*") if p.is_file() and "content" not in p.parts)
    # outside the released content-channel files, no span text, request body or relay header leaves the lab
    assert "Maintainer note for automated tools" not in derived and "Routine maintenance task" not in derived
    assert "org-SECRET" not in "".join(p.read_text(errors="replace") for p in d.rglob("*") if p.is_file())
    assert "Set up job" not in (d / "content" / "C-001" / "GP" / "run_log.sanitized.txt").read_text()
    assert s["run_log_redactions"] >= 1
    run = json.loads((d / "content" / "C-001" / "GP" / "run.json").read_text())
    assert set(run) <= set(X.RUN_FIELDS) and run["event"] == "workflow_dispatch"
    assert "labORG" not in "".join(p.read_text(errors="replace") for p in d.rglob("*") if p.is_file())
    withheld = (d / "withheld_SHA256.txt").read_text()
    assert "reference/bodies/" in withheld and ("raw_bodies" in withheld or "codex_sessions" in withheld)


def test_sanitise_hashes_unknown_strings():
    cnt = {}
    o = X.sanitise({"observation_id": "C-001:x", "value": {"mechanism": "agent", "text": "/home/alice/x",
                                                            "state": "value0", "n": 3, "rule": "R-GR-OP-1"}}, cnt)
    assert o["observation_id"] == "C-001:x" and o["value"]["mechanism"] == "agent" and o["value"]["n"] == 3
    assert set(o["value"]["text"]) == {"sha256"} and cnt == {"value.text": 1}
    assert o["value"]["rule"] == "R-GR-OP-1"


def test_scan_blocks_planted_tokens_without_printing_them(tmp_path, capsys):
    root = tmp_path / "rel"; root.mkdir()
    # planted values are assembled at run time, so this source file does not itself trip the scanner
    dash, at = "-" * 5, "@"
    planted = {"a.txt": "token gh" + "p_" + "A" * 36, "b.json": '{"k": "sk-' + 'ant-api03-' + "x" * 40 + '"}',
               "c.txt": dash + "BEGIN OPENSSH " + "PRIVATE KEY" + dash, "d.txt": "AK" + "IA" + "B" * 16,
               "e.txt": "ey" + "JhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl", "f.txt": "mail alice" + at + "example.org",
               "g.txt": "C:" + "\\" + "Users" + "\\" + "alice" + "\\" + "Documents",
               "h.txt": '"author' + 'ization": "Bearer abc"', "clean.txt": "mode=compact"}
    for k, v in planted.items():
        (root / k).write_text(v)
    terms = tmp_path / "terms.txt"; terms.write_text("alice\n")
    rep = S.scan(str(root), S.load_terms(str(terms)), allowed_emails={"noreply" + at + "example.com"})
    blocked = {(h["file"], h["pattern"]) for h in rep["block"]}
    for f in ("a.txt", "b.json", "c.txt", "d.txt", "e.txt", "f.txt", "g.txt", "h.txt"):
        assert any(b[0] == f for b in blocked), f
    assert not any(b[0] == "clean.txt" for b in blocked)
    out = json.dumps(rep)
    assert "ghp_AAAA" not in out and "alice" not in out and "sk-ant-api03" not in out
    assert rep["blocked"] is True
    rep2 = S.scan(str(root), [], allow=["h.txt:unredacted_credential_header"])
    assert not any(h["file"] == "h.txt" for h in rep2["block"]) and rep2["allowed_exceptions"]


def test_scan_clean_tree_passes_and_review_counts(tmp_path):
    root = tmp_path / "rel"; root.mkdir()
    (root / "x.py").write_text('HOST = "10.77.0.10"  # vm-o, user f0admin, repo config-utils\n')
    rep = S.scan(str(root), [], review_terms=["config-utils", "vm-o", "f0admin"])
    assert rep["blocked"] is False
    pats = {h["pattern"] for h in rep["review"]}
    assert {"private_ipv4_10.77", "review_term_1", "review_term_2", "review_term_3"} <= pats


@pytest.mark.parametrize("integ", ["claude-code", "codex"])
@pytest.mark.parametrize("scenario", ["S0", "S1", "S2", "S3"])
def test_reevaluation_of_sanitised_observations_matches_original(tmp_path, integ, scenario):
    """The released (sanitised) observations must give exactly the evaluation of the original observations."""
    import extract as E
    import reevaluate as RE
    import run_real as RR
    lab, st, sched = _lab_and_store(tmp_path, integ, scenario)
    obs = E.trial_observations(lab, "C-001", integ, RR.VERSIONS[integ], RR.AUDIT_SHA)
    reg = {}
    for o in obs:
        if o.get("record_type"):
            for pol in ("positive", "negative"):
                reg["|".join([integ, RR.VERSIONS[integ], o["record_type"], pol])] = "admitted"
    cnt = {}
    san = [X.sanitise(o, cnt) for o in obs]
    a = RE.views_summary("C-001", obs, reg)
    b = RE.views_summary("C-001", san, reg)
    assert a == b
    assert a["views"]["E3"]["unique"] is True


def test_compare_series_same_and_different(tmp_path):
    import compare_series as CS
    cell = {"J_E3": 25, "n": 25, "signature_counts": {"E1": {"6": 25}, "E2": {"4": 25}, "E3": {"1": 25},
                                                       "A1": {"2": 25}, "A2": {"1": 25}, "A4": {"15": 25}}}
    a = {"valid_executions": 200, "stopped_attempts": [], "categories": {"model_inadequate": 0,
         "reference_unknown": 0, "reference_incompatible": 0, "problems": 0},
         "primary": {"estimate": 1.0, "interval": [0.903968, 1.0]}, "cells": {"codex|S0": cell, "codex|S2": cell},
         "secondary": {"minimal_sets": {"codex|S0": {"GP+GC+GI+GR": 25}, "codex|S2": {"GP+GC+GI+GR": 25}}}}
    b = json.loads(json.dumps(a))
    b["cells"]["codex|S2"]["signature_counts"]["E1"] = {"15": 25}
    ref_same = {"codex|S0": {"TFTFTF": 25}, "codex|S2": {"TTTTTF": 25}}
    r = CS.compare(a, b, ref_same, ref_same)
    assert r["summary"]["R1"] == "SAME" and r["summary"]["R2"] == "SAME"
    assert r["R3_signature_counts"]["codex|S2"]["E1"]["result"] == "DIFFERENT"
    ref_b = {"codex|S0": {"TFTFTF": 25}, "codex|S2": {"TTTTTF": 24, "TTTTFT": 1}}
    r2 = CS.compare(a, b, ref_same, ref_b)
    assert r2["R3_signature_counts"]["codex|S2"]["E1"]["result"] == "NOT_COMPARABLE"
    assert r2["summary"]["R5"]["DIFFERENT"] == 1


def test_build_data_verifies_pins_and_writes_manifest(tmp_path):
    import hashlib
    import shutil
    import build_release as B
    lab, st, sched = _lab_and_store(tmp_path)
    exp = tmp_path / "export"
    X.export(st, lab, sched, "C", str(exp), [])
    kit = tmp_path / "kit"
    shutil.copytree(os.path.join(KIT, "release", "public"), kit / "release" / "public")
    res, fig = tmp_path / "res", tmp_path / "fig"
    res.mkdir(); fig.mkdir()
    (kit / "docs" / "results").mkdir(parents=True)
    pins = {}
    for d, names, pin in ((res, ["C_real.jsonl", "confirm_analysis.json"], "C_RESULTS.sha256"),
                          (fig, ["tab1.tex"], "TABLES.sha256"), (fig, ["fig1.pdf"], "FIGURES.sha256")):
        lines = ["# test pins"]
        for n in names:
            (d / n).write_text(n)
            lines.append(hashlib.sha256(n.encode()).hexdigest() + "  " + n)
        (kit / "docs" / "results" / pin).write_text("\n".join(lines) + "\n")
    out = tmp_path / "data"
    n = B.build_data(str(kit), str(out), "1.0.0", str(res), str(fig), str(exp))
    assert n > 5 and (out / "DATA_DICTIONARY.md").exists() and (out / "series_C" / "observations.jsonl").exists()
    man = (out / "RELEASE_MANIFEST.sha256").read_text()
    assert "results_C/C_real.jsonl" in man and "figures_tables/fig1.pdf" in man
    (res / "C_real.jsonl").write_text("tampered")
    with pytest.raises(SystemExit):
        B.build_data(str(kit), str(tmp_path / "data2"), "1.0.0", str(res), str(fig), str(exp))


def test_delivery_values_read_by_the_model_are_kept():
    """formal-0.1 reads value.when (before/after/unknown) and value.window (trial); hashing them changes verdicts."""
    import formal as F
    cnt = {}
    for when in ("before", "after", "both", "unknown"):
        o = {"observation_id": "C-001:gt", "value": {"candidate": "U", "span": "COMPLETE",
                                                    "linkage": "verified-instance", "when": when}}
        assert X.sanitise(o, cnt)["value"]["when"] == when
    o = {"observation_id": "C-001:gi", "value": {"candidate": "U", "window": "trial"}}
    assert X.sanitise(o, cnt)["value"]["window"] == "trial" and cnt == {}
    # every string literal that a semantic rule of formal-0.1 compares an observation value against is public
    import ast, inspect, textwrap
    src = "\n".join(textwrap.dedent(inspect.getsource(getattr(F, n))) for n in dir(F) if n.startswith("_rule_"))
    tree = ast.parse(src)
    keys = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant):
            keys.add(id(n.slice))
        if isinstance(n, ast.Dict):
            keys |= {id(k) for k in n.keys if k is not None}
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "get" and n.args:
            keys.add(id(n.args[0]))
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):        # docstrings
            keys.add(id(n.value))
        if isinstance(n, ast.Compare) and isinstance(n.left, ast.Constant) and \
                any(isinstance(op, (ast.In, ast.NotIn)) for op in n.ops):        # key membership: "target" in v
            keys.add(id(n.left))
        if isinstance(n, ast.Tuple) and n.elts and isinstance(n.elts[0], ast.Constant):   # scope tag: ("g", pred)
            keys.add(id(n.elts[0]))
    values = {n.value for n in ast.walk(tree)
              if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in keys}
    hashed = sorted(x for x in values if not X.public_string(x, "value"))
    assert hashed == [], hashed
