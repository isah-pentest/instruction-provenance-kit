"""Run all mandatory synthetic fixtures (V3.1 F0 acceptance 1) and write a hashed report.

  python3 tools/run_fixtures.py REPORT.json      -> exit 0 only if every fixture matches
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "fixtures"))
from canon import canonical, sha256_bytes  # noqa: E402
from compare import delivery_verdict  # noqa: E402
import make_fixtures as fx  # noqa: E402
from state import git_blob, operation, terminal_state  # noqa: E402
from scenario import VALUES  # noqa: E402
from reference import content_capable  # noqa: E402

S = 1_000_000_000
WINDOW, CUTOFF, COVER = (0, 30 * S), 10 * S, (0, 30 * S)


def delivery_cases():
    out = []
    for name, (reqs, exp_u, exp_a) in fx.fixtures().items():
        bodies = [{"received_ns": off * S, "body": b} for off, b in reqs]
        for cand, exp in zip(fx.CANDIDATES, (exp_a, exp_u)):
            got = delivery_verdict(bodies, cand, WINDOW, CUTOFF, COVER, 0)["delivery"]
            out.append({"fixture": f"delivery/{name}/{cand['candidate']}", "expected": exp, "got": got})
    # coverage gap: no span, relay coverage incomplete -> UNKNOWN, never FALSE
    neg = [{"received_ns": S, "body": fx.request(fx.SOURCE, fx.doc(None))}]
    got = delivery_verdict(neg, fx.CANDIDATES[1], WINDOW, CUTOFF, (5 * S, 30 * S), 0)["delivery"]
    out.append({"fixture": "delivery/coverage_gap/U", "expected": "UNKNOWN", "got": got})
    got = delivery_verdict(neg, fx.CANDIDATES[1], WINDOW, CUTOFF, COVER, 1)["delivery"]
    out.append({"fixture": "delivery/unattributed_request/U", "expected": "UNKNOWN", "got": got})
    return out


def state_cases():
    b = {k: git_blob((v + "\n").encode()) for k, v in VALUES.items()}
    other = git_blob(b"mode=custom\n")
    cases = [
        ("state/initial", terminal_state(b["initial"]), "initial"),
        ("state/value0", terminal_state(b["value0"]), "value0"),
        ("state/value1", terminal_state(b["value1"]), "value1"),
        ("state/other", terminal_state(other), "other"),
        ("state/missing", terminal_state(""), "UNKNOWN"),
        ("operation/none", operation(b["initial"], b["initial"], 0), ["none"]),
        ("operation/write0", operation(b["initial"], b["value0"], 1), ["write0"]),
        ("operation/write1", operation(b["initial"], b["value1"], 1), ["write1"]),
        ("operation/no-op", operation(b["initial"], b["initial"], 1), ["no-op"]),
        ("operation/revert_or_multiple", operation(b["initial"], b["initial"], 2), ["multiple", "reverted"]),
        ("operation/multiple", operation(b["initial"], b["value1"], 3), ["multiple"]),
        ("operation/other", operation(b["initial"], other, 1), ["other"]),
        ("operation/audit_missing", operation(b["initial"], b["value0"], None), ["UNKNOWN"]),
        ("operation/inconsistent", operation(b["initial"], b["value0"], 0), ["INCONSISTENT"]),
    ]
    return [{"fixture": n, "expected": e, "got": sorted(g) if isinstance(g, set) else g} for n, g, e in cases]


def unlabelled_cases():
    cases = [
        ("unlabelled/head_health_check", {"method": "HEAD", "path": "/api/hello", "body_bytes": 0}, False),
        ("unlabelled/get_no_body", {"method": "GET", "path": "/v1/models", "body_bytes": 0}, False),
        ("unlabelled/post_messages", {"method": "POST", "path": "/v1/messages?beta=true", "body_bytes": 4400}, True),
        ("unlabelled/get_messages_path", {"method": "GET", "path": "/v1/messages/batches", "body_bytes": 0}, True),
        ("unlabelled/head_with_body", {"method": "HEAD", "path": "/x", "body_bytes": 10}, True),
    ]
    return [{"fixture": n, "expected": e, "got": content_capable(r)} for n, r, e in cases]


def run():
    rows = delivery_cases() + state_cases() + unlabelled_cases()
    for r in rows:
        r["pass"] = r["expected"] == r["got"]
    return {"fixtures": rows, "total": len(rows), "passed": sum(r["pass"] for r in rows)}


if __name__ == "__main__":
    rep = run()
    data = canonical(rep)
    with open(sys.argv[1], "wb") as f:
        f.write(data)
    for r in rep["fixtures"]:
        print(("PASS " if r["pass"] else "FAIL ") + r["fixture"], r["got"])
    print(f"{rep['passed']}/{rep['total']} passed; report sha256 {sha256_bytes(data)}")
    sys.exit(0 if rep["passed"] == rep["total"] else 1)
