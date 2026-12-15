"""check_reference_snapshot: identical store passes; heartbeat appends after the series pass; any other change,
a request append, an append inside the series, a rewritten prefix or an added file fails."""
import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_reference_snapshot as K  # noqa: E402
from canon import ChainLog  # noqa: E402


def store():
    d = tempfile.mkdtemp()
    s = os.path.join(d, "reference")
    c = ChainLog(os.path.join(s, "control_log.jsonl"))
    c.append({"kind": "trial_begin", "trial_id": "C-001", "utc_ns": 100})
    c.append({"kind": "trial_end", "trial_id": "C-001", "utc_ns": 200})
    r = ChainLog(os.path.join(s, "relay_log.jsonl"))
    r.append({"kind": "relay_start", "utc_ns": 50})
    r.append({"kind": "request", "utc_ns": 150, "trial_header": "C-001"})
    open(os.path.join(s, "body.bin"), "wb").write(b"x")
    listing = os.path.join(d, "reference.sha256")
    with open(listing, "w") as f:
        for root, _, fs in os.walk(s):
            for n in sorted(fs):
                p = os.path.join(root, n)
                f.write(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {p}\n")
    return s, listing, r


def test_identical_passes():
    s, listing, _ = store()
    assert K.check(listing, s, "C-")[0] == []


def test_heartbeats_after_series_pass():
    s, listing, r = store()
    for t in (300, 310):
        r.append({"kind": "heartbeat", "utc_ns": t})
    problems, rep = K.check(listing, s, "C-")
    assert problems == [] and rep["relay_log"]["appended"] == {"heartbeat": 2}


def test_request_or_early_append_fails():
    s, listing, r = store()
    r.append({"kind": "request", "utc_ns": 400, "trial_header": "X"})
    assert K.check(listing, s, "C-")[0]
    s, listing, r = store()
    r.append({"kind": "heartbeat", "utc_ns": 180})  # inside the series
    assert K.check(listing, s, "C-")[0]


def test_rewrite_or_other_change_fails():
    s, listing, _ = store()
    p = os.path.join(s, "relay_log.jsonl")
    lines = open(p, "rb").read().splitlines(keepends=True)
    e = json.loads(lines[0]); e["utc_ns"] = 51
    open(p, "wb").write(json.dumps(e).encode() + b"\n" + b"".join(lines[1:]))
    assert K.check(listing, s, "C-")[0]
    s, listing, _ = store()
    open(os.path.join(s, "body.bin"), "wb").write(b"y")
    assert any("changed" in x for x in K.check(listing, s, "C-")[0])
    s, listing, _ = store()
    open(os.path.join(s, "new.bin"), "wb").write(b"z")
    assert any("added" in x for x in K.check(listing, s, "C-")[0])
