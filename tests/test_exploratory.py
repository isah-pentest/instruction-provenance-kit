"""exploratory-0.1 on synthetic trials: runs end to end, counts only, ladder ends at E3, markers found."""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "analysis"))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import fake_lab as L  # noqa: E402
from test_extract import REG  # noqa: E402
import exploratory as X  # noqa: E402

Z = {"S0": [True, False, True, False, True, False], "S2": [True, True, True, True, True, False]}


def _lab():
    d = tempfile.mkdtemp()
    rows = [{"trial_id": "C-001", "integration": "codex", "scenario": "S2", "block": 1},
            {"trial_id": "C-002", "integration": "claude-code", "scenario": "S0", "block": 1},
            {"trial_id": "C-003", "integration": "claude-code", "scenario": "S2", "block": 1}]
    for r in rows:
        L.make_trial(d, r["trial_id"], r["integration"], scenario=r["scenario"])
    return d, rows


def test_end_to_end(monkeypatch, capsys):
    d, rows = _lab()
    # a compaction-like marker in one GI file must be found by name only
    gi = os.path.join(d, "evidence", "C-001", "GI", "extra")
    os.makedirs(gi)
    open(os.path.join(gi, "m.jsonl"), "w").write(json.dumps({"type": "compacted", "payload": {"x": 1}}) + "\n")
    sp, rp, gp = (os.path.join(d, n) for n in ("s.json", "rr.jsonl", "reg.json"))
    json.dump({"rows": rows}, open(sp, "w")); json.dump(REG, open(gp, "w"))
    with open(rp, "w") as f:
        for r in rows:
            f.write(json.dumps({"trial": r["trial_id"], "integration": r["integration"], "reference_z": Z[r["scenario"]],
                                "n_problems": 0, "n_contradictions": 0, "n_reference_signature_missing": 0}) + "\n")
        f.write(json.dumps({"summary": {}}) + "\n")
    monkeypatch.setattr(sys, "argv", ["x", "--lab", d, "--registry", gp, "--run-real", rp, "--schedule", sp])
    X.main()
    out = json.loads(capsys.readouterr().out)
    assert out["trials_analysed"] == 3 and out["version"] == "exploratory-0.1"
    # X1 only for cells with the untrusted candidate present
    assert set(out["X1"]["cells"]) == {"codex|S2", "claude-code|S2"}
    assert out["X1"]["cells"]["codex|S2"]["views"]["E3"]["both_resolved"] == 1
    # X2: top rung equals E3, empty set resolves nothing
    for cell, c in out["X2"]["cells"].items():
        assert c["GP+GC+GI+GT+GR"]["J"] == 1 and c["{}"]["J"] == 0
    # X3 marker found by name, counted once, in codex only
    cm = out["X3"]["compaction_markers"]
    assert cm["codex"]["trials_with_marker"] == 1 and cm["codex"]["marker_names"] == {"type:compacted": 1}
    assert cm["claude-code"]["trials_with_marker"] == 0
    assert "payload" not in json.dumps(out["X3"])  # no content leaves


def test_ladder_matches_core_views():
    d, rows = _lab()
    for r in rows:
        rec = X.trial_record(d, r["trial_id"], r["integration"], REG, Z[r["scenario"]])
        assert rec["ladder"]["GP+GC"] == rec["core"]["E1"]
        assert rec["ladder"]["GP+GC+GI+GT"] == rec["core"]["E2"]
        assert rec["ladder"]["GP+GC+GI+GT+GR"] == rec["core"]["E3"]
