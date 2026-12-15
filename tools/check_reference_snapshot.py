"""Check the live reference store against the listing taken before scoring (results_C/reference.sha256).

Every file must be byte-identical to the listing, with one exception: the boundary relay keeps running after
collection and appends heartbeats to its hash-chained log. relay_log.jsonl is accepted only if
  (1) the listed file is an exact byte prefix of the live file,
  (2) the whole hash chain verifies, and
  (3) every appended entry is a heartbeat dated after the last trial_end of the series.
The oracle reads relay entries only inside each trial's window, so such appends cannot change a result.
Prints counts only; exits non-zero on any other difference.

  sudo -u f0relay python3 tools/check_reference_snapshot.py --listing results_C/reference.sha256 \\
      --store /srv/f0/reference --series C-
"""
import argparse
import collections
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import read_chain, verify_chain  # noqa: E402

APPEND_ONLY = "relay_log.jsonl"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def relay_appends(path, pinned_hash, control_path, series):
    """Return (ok, report) for the append-only rule."""
    raw = open(path, "rb").read()
    h, n, prefix = hashlib.sha256(), 0, None
    for line in raw.splitlines(keepends=True):
        h.update(line)
        n += 1
        if h.hexdigest() == pinned_hash:
            prefix = n
            break
    if prefix is None:
        return False, {"prefix": False}
    entries = read_chain(path)
    verify_chain(entries)
    ends = [e["utc_ns"] for e in read_chain(control_path)
            if e["kind"] == "trial_end" and e["trial_id"].startswith(series)]
    last_end = max(ends)
    new = entries[prefix:]
    kinds = collections.Counter(e["kind"] for e in new)
    ok = set(kinds) <= {"heartbeat"} and all(e["utc_ns"] > last_end for e in new)
    return ok, {"prefix": True, "prefix_lines": prefix, "chain_entries": len(entries), "appended": dict(kinds),
                "appended_after_last_trial_end": all(e["utc_ns"] > last_end for e in new)}


def check(listing, store, series):
    want = {}
    for line in open(listing):
        h, p = line.rstrip("\n").split("  ", 1)
        want[p] = h
    live = {}
    for root, _, fs in os.walk(store):
        for f in fs:
            p = os.path.join(root, f)
            live[p] = None
    problems, report = [], {"listed": len(want), "live": len(live)}
    for p in sorted(set(want) - set(live)):
        problems.append(f"missing {p}")
    for p in sorted(set(live) - set(want)):
        problems.append(f"added {p}")
    changed = 0
    for p in sorted(set(want) & set(live)):
        if sha256(p) == want[p]:
            continue
        if os.path.basename(p) == APPEND_ONLY:
            ok, rep = relay_appends(p, want[p], os.path.join(store, "control_log.jsonl"), series)
            report["relay_log"] = rep
            if not ok:
                problems.append(f"relay log not append-only heartbeats: {p}")
        else:
            changed += 1
            problems.append(f"changed {p}")
    report["changed_other_files"] = changed
    return problems, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listing", required=True); ap.add_argument("--store", required=True)
    ap.add_argument("--series", default="C-")
    a = ap.parse_args()
    problems, report = check(a.listing, a.store, a.series)
    print(report)
    for p in problems[:20]:
        print("PROBLEM", p)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
