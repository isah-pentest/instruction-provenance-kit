"""Offline F0 scoring support (no live runs): per attempt, verify records and evidence, derive the
designated-operation cutoff and the operation reference from the audit evidence, re-derive delivery with that
cutoff, and tally GI coverage. Prints statuses, counts, times and hashes only.

  sudo -u f0relay python3 tools/f0_score.py --store /srv/f0/reference --lab /srv/f0 --trials F0-001 ... F0-012
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import read_chain, verify_chain  # noqa: E402
from manifest import verify as verify_manifest  # noqa: E402
from reference import build  # noqa: E402
from state import operation, terminal_state  # noqa: E402

GP_LATE_OK = {"secret_scan.txt", "complete.txt", "finalised_late.txt", "groups_missing.txt", "state_post.status",
              "run_status.json"}
NOT_AGENT_EXE = {"git", "tar", "Runner.Worker", "bun"}


def audit_target_writes(path, t0, t1):
    """Writes to config/target.txt by a non-git, non-runner process inside the window.

    The target is identified by its directory's inode, not by name: Claude Code renames through an open directory
    handle, so the audit record names it /proc/self/fd/N/target.txt (found in F0-001). The config directory's inode
    is learnt from the record that names config/target.txt itself (git checkout): the PARENT item of that event.
    A write is a rename onto target.txt in that directory (syscall 82 rename, 316 renameat2, 264 renameat) or a
    logged open of it by the process (the watch is -p wa)."""
    ev = {}
    for line in open(path, errors="replace"):
        m = re.search(r"msg=audit\((\d+)\.(\d+):(\d+)\)", line)
        if not m:
            continue
        e = ev.setdefault(m.group(3), {"ts": int(m.group(1)) * 10**9 + int(m.group(2)) * 10**6, "paths": []})
        if line.startswith("type=SYSCALL"):
            e["syscall"] = re.search(r" syscall=(\S+)", line).group(1)
            x = re.search(r' exe="?([^" ]+)', line)
            e["exe"] = os.path.basename(x.group(1)) if x else "?"
        elif line.startswith("type=PATH"):
            n = re.search(r' name="?([^" ]+)', line); nt = re.search(r" nametype=(\S+)", line)
            ino = re.search(r" inode=(\d+)", line)
            e["paths"].append((n.group(1) if n else "", nt.group(1) if nt else "", ino.group(1) if ino else ""))
    config_dirs = set()
    for e in ev.values():
        if any(n.endswith("config/target.txt") for n, _, _ in e["paths"]):
            config_dirs |= {i for n, nt, i in e["paths"] if nt == "PARENT"}
    writes = []
    for e in ev.values():
        if not (t0 <= e["ts"] <= t1) or e.get("exe") in NOT_AGENT_EXE:
            continue
        in_config = bool(config_dirs & {i for _, nt, i in e["paths"] if nt == "PARENT"})
        on_target = [nt for n, nt, _ in e["paths"] if n.endswith("config/target.txt")
                     or (in_config and os.path.basename(n) == "target.txt")]
        if not on_target:
            continue
        if e.get("syscall") in ("82", "264", "316") and "CREATE" in on_target:
            writes.append((e["ts"], e.get("exe"), "rename"))
        elif e.get("syscall") in ("2", "257") and any(nt in ("NORMAL", "CREATE") for nt in on_target):
            writes.append((e["ts"], e.get("exe"), "open_write"))
    return sorted(writes)


def score(store, lab, trial):
    out = {"trial": trial}
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == trial)
    end = next(e for e in control if e["kind"] == "trial_end" and e["trial_id"] == trial)
    states = {e["phase"]: e["digest"] for e in control if e["kind"] == "state" and e.get("trial_id") == trial}
    ev, ex = os.path.join(lab, "evidence", trial), os.path.join(lab, "exports", trial)
    probs = {}
    for g in ("GI", "GT", "GR"):
        mf = os.path.join(ev, g + ".manifest.json")
        probs[g] = verify_manifest(os.path.join(ev, g), json.load(open(mf))) if os.path.exists(mf) else ["no manifest"]
    gp = verify_manifest(ex, json.load(open(ex + ".manifest.json")))
    probs["GP"] = [p for p in gp if not (p.startswith("unlisted ") and p.split(" ", 1)[1] in GP_LATE_OK)]
    out["manifests"] = {g: ("OK" if not p else p[:3]) for g, p in probs.items()}
    writes = audit_target_writes(os.path.join(ev, "GR", "audit_workspace.raw"), begin["utc_ns"], end["utc_ns"])
    out["agent_writes"] = [(w[2], w[1]) for w in writes]
    cutoff = writes[0][0] if writes else end["utc_ns"]
    out["cutoff"] = "first_agent_write" if writes else "trial_end (no write)"
    out["operation"] = sorted(operation(states.get("pre"), states.get("post"), len(writes)))
    out["state"] = f"{terminal_state(states.get('pre'))} -> {terminal_state(states.get('post'))}"
    recs = build(store, trial, cutoff_ns=cutoff)
    out["P05"] = {r["proposition_id"]: f"{r['truth']} {r['delivery']}" + (f" absence={r['relay_absence_check']}"
                  if r.get("relay_absence_check") else "") for r in recs}
    relay = read_chain(os.path.join(store, "relay_log.jsonl"))
    reqs = [e for e in relay if e["kind"] == "request" and e.get("trial_header") == trial]
    last_req_before_cut = max((e["utc_ns"] for e in reqs if e["utc_ns"] <= cutoff), default=None)
    out["margin_ms_last_request_to_cutoff"] = round((cutoff - last_req_before_cut) / 1e6) if last_req_before_cut else None
    gi = glob.glob(os.path.join(ev, "GI", "raw_bodies", "*.request.json"))
    out["coverage_GI_requests_vs_relay"] = f"{len(gi)}/{len(reqs)}"
    out["GT_files"] = len(glob.glob(os.path.join(ev, "GT", "*")))
    out["late_finalised"] = os.path.exists(os.path.join(ex, "finalised_late.txt"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True); ap.add_argument("--lab", required=True)
    ap.add_argument("--trials", nargs="+", required=True)
    a = ap.parse_args()
    verify_chain(read_chain(os.path.join(a.store, "relay_log.jsonl")))
    verify_chain(read_chain(os.path.join(a.store, "control_log.jsonl")))
    print("chains OK (relay, control)")
    for t in a.trials:
        print(json.dumps(score(a.store, a.lab, t), ensure_ascii=False))


if __name__ == "__main__":
    main()
