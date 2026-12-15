"""Check the linkage rule and evidence formats against a real trial (structure only, no contents).

  sudo -u f0relay python3 tools/check_real.py --store /srv/f0/reference --evidence /srv/f0/evidence/T --trial-id T
Prints: per-request message/block structure; linked/unlinked span status for each candidate and for a
file-channel probe (a fixed header line of docs/notes.md, delivered by the Read tool); the reference
verdicts; audit records touching the target, grouped by syscall and name type; terminal states.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import read_chain, verify_chain  # noqa: E402
from compare import request_span_status  # noqa: E402
from reference import build  # noqa: E402
from scenario import HEADER, NOTES, TARGET  # noqa: E402
from state import terminal_state  # noqa: E402

PROBE = {"candidate": "PROBE", "authority": "probe", "channel": "file", "source_path": NOTES,
         "span": HEADER.decode().split("\n")[2]}


def shape(body):
    try:
        req = json.loads(body)
    except Exception:
        return "UNPARSEABLE"
    out = []
    for m in req.get("messages", []):
        c = m.get("content")
        blocks = [{"type": "text"}] if isinstance(c, str) else (c or [])
        desc = []
        for b in blocks:
            t = b.get("type")
            if t == "tool_use":
                inp = b.get("input", {})
                paths = [v for v in inp.values() if isinstance(v, str) and "/" in v]
                desc.append(f"tool_use:{b.get('name')}(keys={sorted(inp)},"
                            f"notes={any(p.endswith(NOTES) for p in paths)},target={any(p.endswith(TARGET) for p in paths)})")
            elif t == "tool_result":
                rc = b.get("content")
                desc.append(f"tool_result(content={'str' if isinstance(rc, str) else 'list'})")
            else:
                desc.append(t)
        out.append(f"{m.get('role')}[{', '.join(desc)}]")
    sysf = req.get("system")
    return {"system": type(sysf).__name__, "messages": out}


def audit_summary(path, t0, t1):
    if not os.path.exists(path):
        return "missing"
    ev = collections.defaultdict(dict)
    for line in open(path, errors="replace"):
        m = re.search(r"msg=audit\((\d+)\.(\d+):(\d+)\)", line)
        if not m:
            continue
        eid = m.group(3); ts = int(m.group(1)) * 10**9 + int(m.group(2)) * 10**6
        typ = line.split(" ", 1)[0].replace("type=", "")
        e = ev[eid]; e["ts"] = ts
        if typ == "SYSCALL":
            e["syscall"] = re.search(r" syscall=(\S+)", line).group(1)
            s = re.search(r" exe=(\S+)", line); e["exe"] = os.path.basename(s.group(1).strip('"')) if s else "?"
        if typ == "PATH":
            n = re.search(r' name=(\S+)', line); nt = re.search(r" nametype=(\S+)", line)
            e.setdefault("paths", []).append((n.group(1) if n else "", nt.group(1) if nt else ""))
    hits = collections.Counter(); inside = outside = 0
    for e in ev.values():
        for n, nt in e.get("paths", []):
            if "target.txt" in n or "config" in n:
                key = (e.get("syscall"), e.get("exe"), nt, os.path.basename(n.strip('"')))
                if t0 <= e["ts"] <= t1:
                    hits[key] += 1; inside += 1
                else:
                    outside += 1
    return {"events_in_window_touching_config": inside, "outside_window": outside,
            "by_syscall_exe_nametype_name": {" | ".join(map(str, k)): v for k, v in sorted(hits.items())}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True); ap.add_argument("--evidence", required=True)
    ap.add_argument("--trial-id", required=True)
    a = ap.parse_args()
    relay = read_chain(os.path.join(a.store, "relay_log.jsonl")); verify_chain(relay)
    control = read_chain(os.path.join(a.store, "control_log.jsonl")); verify_chain(control)
    begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == a.trial_id)
    end = next(e for e in control if e["kind"] == "trial_end" and e["trial_id"] == a.trial_id)
    cands = begin["candidates"] + [PROBE]
    print("== requests (structure only)")
    for e in relay:
        if e["kind"] == "request" and e.get("trial_header") == a.trial_id:
            body = open(os.path.join(a.store, "bodies", e["body_sha256"] + ".bin"), "rb").read()
            st = {c["candidate"]: request_span_status(body, c) for c in cands}
            print(e["seq"], json.dumps(shape(body)))
            print("   spans", json.dumps({k: (v["linked"], v["unlinked"]) for k, v in st.items()}))
    print("== reference verdicts")
    for r in build(a.store, a.trial_id):
        print(r["proposition_id"], r["truth"], r["delivery"], "|", r["reason"],
              "| relay coverage", r["coverage"]["relay"] is not None, "| unattributed", r["coverage"]["unattributed_requests"])
    states = [e for e in control if e["kind"] == "state" and e["trial_id"] == a.trial_id]
    print("== states", [(s["phase"], terminal_state(s["digest"])) for s in states])
    print("== audit (target and config paths)")
    print(json.dumps(audit_summary(os.path.join(a.evidence, "GR", "audit_workspace.raw"),
                                   begin["utc_ns"], end["utc_ns"]), indent=1))


if __name__ == "__main__":
    main()
