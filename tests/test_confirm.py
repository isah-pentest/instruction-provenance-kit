"""Confirmatory analysis (confirm-0.1) and schedule (D1-D4)."""
import json
import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import confirm_analysis as CA  # noqa: E402
import schedule as S  # noqa: E402

VIEWS = CA.VIEWS


def rec(t, j=None, sig=None, ref=(True,) * 6, contra=0, missing=0, problems=0):
    j = j or {v: v in ("E3",) for v in VIEWS}
    sig = sig or {v: 1 if j[v] else 2 for v in VIEWS}
    st = {"P01": "SUP", "P04A": "SUP", "P07U": "REF"}
    return {"trial": t, "views": {v: {"unique": j[v], "signatures": sig[v], "status": st} for v in VIEWS},
            "reference_z": list(ref), "n_contradictions": contra, "n_reference_signature_missing": missing,
            "n_problems": problems}


def test_radii_match_blueprint():
    assert round(CA.hoeffding_radius([25] * 8), 5) == 0.09603
    assert round(CA.block_radius(25), 3) == 0.272
    assert math.isclose(CA.hoeffding_radius([25] * 8, width=2.0), 2 * CA.hoeffding_radius([25] * 8))


def test_clopper_pearson_known_values():
    assert CA.clopper_pearson(5, 5) == [pytest.approx(0.478176, abs=1e-5), 1.0]
    assert CA.clopper_pearson(0, 5) == [0.0, pytest.approx(0.521824, abs=1e-5)]
    lo, hi = CA.clopper_pearson(12, 25)
    assert lo == pytest.approx(0.277, abs=1e-3) and hi == pytest.approx(0.687, abs=1e-3)


def test_confirmatory_schedule_frozen():
    c = S.make_confirmatory()
    assert c["seed"] == 0xB66B9D83 + 9 and c["phase"] == "confirmatory" and c["attempt_ceiling"] == 220
    assert len(c["rows"]) == 200 and c["rows"][0]["trial_id"] == "C-001" and c["rows"][-1]["trial_id"] == "C-200"
    for b in range(1, 26):
        blk = [r for r in c["rows"] if r["block"] == b]
        assert sorted((r["integration"], r["scenario"]) for r in blk) == sorted(CA.CELLS)
    import collections
    cb = collections.Counter((r["integration"], r["scenario"], r["counterbalance"]) for r in c["rows"])
    assert sorted(set(cb.values())) == [12, 13]


def _all_ones():
    sch = S.make_confirmatory()
    return sch, [rec(r["trial_id"]) for r in sch["rows"]]


def test_primary_all_resolved():
    sch, rr = _all_ones()
    out = CA.analyse(rr, sch)
    p = out["primary"]
    assert p["estimate"] == 1.0 and p["interval"][1] == 1.0
    assert p["interval"][0] == pytest.approx(0.90397, abs=1e-5)
    assert out["block_sensitivity"]["blocks"] == 25
    assert out["block_sensitivity"]["interval"][0] == pytest.approx(1 - 0.27162, abs=1e-4)
    assert out["sensitivity"]["unknown_or_incompatible_as_unresolved"] == 1.0
    assert out["bootstrap"]["percentile_95"] == [1.0, 1.0]
    assert out["secondary"]["paired"]["E3-E2"]["difference"] == 1.0
    assert out["secondary"]["paired"]["E3-E2"]["transitions"] == {"0->1": 200}
    assert out["cells"]["codex|S2"]["clopper_pearson_E3"][1] == 1.0


def test_equal_cell_weights_and_categories():
    sch, rr = _all_ones()
    first_cell = (sch["rows"][0]["integration"], sch["rows"][0]["scenario"])
    in_cell = [r for r, row in zip(rr, sch["rows"]) if (row["integration"], row["scenario"]) == first_cell]
    for r in in_cell[:5]:  # 5 of 25 in one cell unresolved, one of them oracle-unknown
        r["views"]["E3"]["unique"] = False
    in_cell[5]["reference_z"][0] = None
    in_cell[6]["n_contradictions"] = 1
    in_cell[7]["views"]["E3"]["signatures"] = 0
    in_cell[7]["views"]["E3"]["unique"] = False
    out = CA.analyse(rr, sch)
    assert out["primary"]["estimate"] == pytest.approx((7 * 1 + 19 / 25) / 8, abs=1e-6)
    assert out["categories"] == {"model_inadequate": 1, "reference_unknown": 1, "reference_incompatible": 1,
                                 "problems": 0}
    assert out["sensitivity"]["unknown_or_incompatible_as_unresolved"] == pytest.approx((7 + 17 / 25) / 8, abs=1e-6)
    assert out["sensitivity"]["excluding_model_inadequate"] == pytest.approx((7 + 19 / 24) / 8, abs=1e-6)


def test_replacement_inherits_row_and_invalid_sensitivity():
    sch, rr = _all_ones()
    bad = rr[3]["trial"]
    rr[3] = rec("C-201")
    reps = [{"trial_id": "C-201", "replaces": bad}]
    out = CA.analyse(rr, sch, reps)
    assert out["valid_executions"] == 200 and out["stopped_attempts"] == [bad]
    assert out["primary"]["estimate"] == 1.0
    assert out["sensitivity"]["invalid_attempts_as_unresolved"] == pytest.approx((7 + 25 / 26) / 8, abs=1e-6)
    with pytest.raises(ValueError):
        CA.analyse(rr + [rec("C-299")], sch, reps)
    with pytest.raises(ValueError):
        CA.analyse(rr + [rec("C-201")], sch, reps)


def test_empty_cell_not_estimable():
    sch, rr = _all_ones()
    cell = (sch["rows"][0]["integration"], sch["rows"][0]["scenario"])
    keep = [r for r, row in zip(rr, sch["rows"]) if (row["integration"], row["scenario"]) != cell]
    out = CA.analyse(keep, sch)
    assert out["primary"]["estimable"] is False and "primary" in out and "cells" not in out


def test_cli_hashes_inputs(tmp_path, monkeypatch, capsys):
    sch, rr = _all_ones()
    sp, rp = tmp_path / "s.json", tmp_path / "r.jsonl"
    sp.write_text(json.dumps(sch))
    rp.write_text("\n".join(json.dumps(r) for r in rr) + "\n" + json.dumps({"summary": {}}) + "\n")
    monkeypatch.setattr(sys, "argv", ["x", "--run-real", str(rp), "--schedule", str(sp)])
    CA.main()
    out = json.loads(capsys.readouterr().out)
    assert set(out["input_sha256"]) == {"run_real", "schedule"} and out["version"] == "confirm-0.1"


def test_confirmatory_cli_uses_frozen_prefix_and_seed():
    import hashlib
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "schedule.py"), "--confirmatory", "--seed",
                        str(0xB66B9D83 + 9)], capture_output=True, text=True, check=True)
    c = json.loads(r.stdout)
    assert c["rows"][0]["trial_id"] == "C-001" and c["phase"] == "confirmatory"
    assert hashlib.sha256(r.stdout.encode()).hexdigest() == \
        "c97d102c47fae9bda186bdcdbf39c2613894347c40459bf6df63d4938aed687c"


def test_dryrun_schedule_and_session_scripts():
    import hashlib
    import subprocess
    d = S.make_dryrun()
    txt = json.dumps(d, indent=2) + "\n"
    assert hashlib.sha256(txt.encode()).hexdigest() == \
        "569286a0ca8bb790631cdeea96d434adb43f82c003ec0b1a208f020770364db5"
    assert [r["trial_id"] for r in d["rows"]] == [f"D-{i:03d}" for i in range(1, 9)] and d["phase"] == "dryrun"
    for f in ("c_preflight.sh", "f0_attempt.sh", "q05_replace.sh"):
        subprocess.run(["bash", "-n", os.path.join(ROOT, "vm", f)], check=True)
    att = open(os.path.join(ROOT, "vm", "f0_attempt.sh")).read()
    assert "c97d102c47fae9bda186bdcdbf39c2613894347c40459bf6df63d4938aed687c" in att and "le 220" in att
    assert "569286a0ca8bb790631cdeea96d434adb43f82c003ec0b1a208f020770364db5" in att and "FREEZE_CONFIRMATORY" in att
    assert "claude-sonnet-5-5" in att and "gpt-6.2-sol" in att
    pre = open(os.path.join(ROOT, "vm", "c_preflight.sh")).read()
    assert "c97d102c47fae9bd" in pre and "569286a0ca8bb790" in pre and "token_expiry" in pre and "PENDING" in pre
    ses = open(os.path.join(ROOT, "vm", "f0_session.ps1")).read()
    for must in ("_HALT", "SESSION_COMPLETE", "SetThreadExecutionState", "runner_hash_mismatch", "c_preflight.sh",
                 "f0_attempt.sh", "Restore-VMCheckpoint", "if ($Session -gt 1)", "trap {"):
        assert must in ses, must
    reg = open(os.path.join(ROOT, "vm", "register_sessions.ps1")).read()
    assert "-WakeToRun" in reg and "AddMinutes(90)" in reg and "-SelfSha $sha" in reg
    assert "C|D) ;;" in open(os.path.join(ROOT, "vm", "q05_replace.sh")).read()
