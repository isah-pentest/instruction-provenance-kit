"""figures-0.1: end to end on synthetic results (run_real-shaped records -> confirm-0.1 -> exploratory-0.1),
byte-deterministic output, pin enforcement, and agreement with the inputs it reads."""
import csv
import json
import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import confirm_analysis as CA  # noqa: E402
import exploratory as X  # noqa: E402
import fake_lab as L  # noqa: E402
import figures as FG  # noqa: E402
from test_extract import REG  # noqa: E402

Z = {"S0": [True, False, True, False, True, False], "S1": [True, False, True, False, True, False],
     "S2": [True, True, True, True, True, False], "S3": [True, True, True, True, True, True]}


def build_results(tmp, per_cell=2):
    """A lab with per_cell synthetic runs per cell, scored through the real evaluator and analysis code."""
    import run_real as RR
    lab = os.path.join(tmp, "lab")
    rows, rr, recs = [], [], []
    k = 0
    for b in range(per_cell):
        for i, s in FG.CELLS:
            k += 1
            t = f"C-{k:03d}"
            rows.append({"trial_id": t, "integration": i, "scenario": s, "block": b + 1})
            L.make_trial(lab, t, i, scenario=s)
            ref = {"P01": True, "P02": True, "P03": True, "P06": True,
                   **dict(zip(("P04A", "P04U", "P05A", "P05U", "P07A", "P07U"), Z[s]))}
            r = RR.evaluate_trial(lab, t, REG, ref, i)
            rr.append(r)
            recs.append((i, s, X.trial_record(lab, t, i, REG, r["reference_z"])))
    res = os.path.join(tmp, "results")
    os.makedirs(res)
    sched = os.path.join(tmp, "schedule.json")
    json.dump({"rows": rows}, open(sched, "w"))
    with open(os.path.join(res, "C_real.jsonl"), "w") as f:
        for r in rr:
            f.write(json.dumps(r, sort_keys=True) + "\n")
        f.write(json.dumps({"summary": {}}) + "\n")
    report = {"per_trial": [{"trial": r["trial"], "minimal_sets": ["GP+GC+GI+GR"]} for r in rr]}
    out = CA.analyse(rr, {"rows": rows}, (), report)
    json.dump(out, open(os.path.join(res, "confirm_analysis.json"), "w"), sort_keys=True)
    json.dump({"version": X.VERSION, **X.analyse(recs)}, open(os.path.join(res, "C_exploratory.json"), "w"),
              sort_keys=True)
    return res, sched, out


@pytest.fixture(scope="module")
def results():
    tmp = tempfile.mkdtemp()
    return (tmp,) + build_results(tmp)


def run(monkeypatch, res, sched, out, pins=None, extra=()):
    argv = ["figures.py", "--results", res, "--schedule", sched, "--out", out] + (["--pins", pins] if pins else [])
    monkeypatch.setattr(sys, "argv", argv + list(extra))
    FG.main()


def test_end_to_end_and_deterministic(results, monkeypatch, capsys):
    tmp, res, sched, out = results
    a, b = os.path.join(tmp, "a"), os.path.join(tmp, "b")
    run(monkeypatch, res, sched, a)
    run(monkeypatch, res, sched, b)
    files = sorted(os.listdir(a))
    for n in ("fig1_signatures_by_view.pdf", "fig6_x2_ladder.png", "tab4_signatures.tex", "tab8_x1_presence_delivery.csv",
              "tab10_x3_truncation_compaction.tex", "tab11_x2_ladder_resolution.csv", "figures.tex", "MANIFEST.sha256"):
        assert n in files, n
    assert open(os.path.join(a, "MANIFEST.sha256")).read() == open(os.path.join(b, "MANIFEST.sha256")).read()


def test_tables_agree_with_inputs(results, monkeypatch):
    tmp, res, sched, out = results
    o = os.path.join(tmp, "t")
    run(monkeypatch, res, sched, o, extra=["--tables-only"])
    t4 = list(csv.reader(open(os.path.join(o, "tab4_signatures.csv"))))[1:]
    assert sum(int(r[-1]) for r in t4) == out["valid_executions"] == 16
    assert {(r[1], "".join(r[2:8])) for r in t4} == {(s, "".join("T" if v else "F" for v in Z[s])) for s in Z}
    t3 = list(csv.reader(open(os.path.join(o, "tab3_cells.csv"))))[1:]
    assert [r[2] for r in t3] == [f"{out['cells'][FG.key(c)]['J_E3']}/2" for c in FG.CELLS]
    t2 = list(csv.reader(open(os.path.join(o, "tab2_primary.csv"))))
    assert t2[1][1] == f"{out['primary']['estimate']:.3f}"
    assert not os.path.exists(os.path.join(o, "fig1_signatures_by_view.pdf"))


def test_pins_enforced(results, monkeypatch):
    tmp, res, sched, out = results
    p = os.path.join(tmp, "pins.sha256")
    open(p, "w").write(f"{'0' * 64}  confirm_analysis.json\n")
    with pytest.raises(SystemExit, match="PIN MISMATCH"):
        run(monkeypatch, res, sched, os.path.join(tmp, "p"), pins=p, extra=["--tables-only"])
    open(p, "w").write(f"{FG.sha256(os.path.join(res, 'confirm_analysis.json'))}  confirm_analysis.json\n")
    run(monkeypatch, res, sched, os.path.join(tmp, "p"), pins=p, extra=["--tables-only"])


def test_zero_event_bound():
    assert round(100 * FG.zero_event_upper(200), 2) == 1.49 and round(100 * FG.zero_event_upper(25), 1) == 11.3
