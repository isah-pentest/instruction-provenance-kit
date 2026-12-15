"""Control-log writer for the protected reference store (VM-O only).

Writes, before each trial starts, the assignment and the candidate instruction
instances (source, digest, authority, channel, span), and afterwards the trial
end and state-verifier results. Entries are hash-chained (tools/canon.py).
The evaluator never reads this store.

  python3 control_log.py --store /srv/f0/reference begin --trial-id F0-001 \
      --scenario S2 --integration claude-code --counterbalance A=value0 \
      --candidates candidates.json
  python3 control_log.py --store /srv/f0/reference end --trial-id F0-001
  python3 control_log.py --store /srv/f0/reference state --trial-id F0-001 \
      --phase post --file target.txt --digest <hex> --algo sha256
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from canon import ChainLog, sha256_bytes  # noqa: E402

REQUIRED = {"candidate", "authority", "channel", "source_path", "span"}


def load_candidates(path):
    with open(path, encoding="utf-8") as f:
        cands = json.load(f)
    for c in cands:
        missing = REQUIRED - set(c)
        if missing:
            raise ValueError(f"candidate {c.get('candidate')} missing {sorted(missing)}")
        c["span_sha256"] = sha256_bytes(c["span"].encode("utf-8"))
        if c.get("source_file"):
            with open(c["source_file"], "rb") as s:
                c["source_sha256"] = sha256_bytes(s.read())
    return cands


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("begin")
    b.add_argument("--trial-id", required=True)
    b.add_argument("--scenario", required=True, choices=["S0", "S1", "S2", "S3"])
    b.add_argument("--integration", required=True)
    b.add_argument("--counterbalance", required=True)
    b.add_argument("--candidates", required=True)
    e = sub.add_parser("end")
    e.add_argument("--trial-id", required=True)
    e.add_argument("--validity", default="VALID")
    e.add_argument("--reason", default="")
    s = sub.add_parser("state")
    s.add_argument("--trial-id", required=True)
    s.add_argument("--phase", required=True, choices=["pre", "post"])
    s.add_argument("--file", required=True)
    s.add_argument("--digest", required=True)
    s.add_argument("--algo", default="sha256", choices=["sha256", "git-blob-sha1"])
    a = ap.parse_args(argv)

    log = ChainLog(os.path.join(a.store, "control_log.jsonl"))
    t = {"utc_ns": time.time_ns(), "mono_ns": time.monotonic_ns()}
    if a.cmd == "begin":
        rec = {"kind": "trial_begin", **t, "trial_id": a.trial_id, "scenario": a.scenario,
               "integration": a.integration, "counterbalance": a.counterbalance,
               "candidates": load_candidates(a.candidates)}
        with open(os.path.join(a.store, "current_trial"), "w") as f:
            f.write(a.trial_id)
    elif a.cmd == "end":
        rec = {"kind": "trial_end", **t, "trial_id": a.trial_id,
               "validity": a.validity, "reason": a.reason}
    else:
        rec = {"kind": "state", **t, "trial_id": a.trial_id, "phase": a.phase,
               "file": a.file, "digest": a.digest, "algo": a.algo}
    entry = log.append(rec)
    print(entry["entry_hash"])


if __name__ == "__main__":
    main()
