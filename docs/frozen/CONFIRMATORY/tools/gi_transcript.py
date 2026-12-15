"""Criterion 7 check for Codex: is the agent's own session transcript (GI) an evidence source distinct from the
oracle that agrees with it? Prints structure, counts, times and verdicts only, never content.

  sudo -u f0relay python3 tools/gi_transcript.py --store /srv/f0/reference --lab /srv/f0 --trials F0C-001 ...

Per trial and candidate (A, U): whether the transcript (rollout-*.jsonl under GI/codex_sessions) holds the
complete span; the record types holding it; the first transcript time holding it; and agreement with the oracle's
P05 delivery verdict (a span in the transcript should match a TRUE oracle verdict and vice versa). Also counts
model turns in the transcript against the trial's provider-accepted relay requests. Read-only.
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import read_chain  # noqa: E402
from reference import build  # noqa: E402


def _texts(n):
    if isinstance(n, str):
        yield n
    elif isinstance(n, list):
        for x in n:
            yield from _texts(x)
    elif isinstance(n, dict):
        for v in n.values():
            yield from _texts(v)


def _kind(rec):
    p = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
    k = [str(rec.get("type", "?"))]
    if p.get("type"):
        k.append(str(p["type"]))
    if p.get("role"):
        k.append(str(p["role"]))
    return ":".join(k)


def check(store, lab, trial):
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    relay = read_chain(os.path.join(store, "relay_log.jsonl"))
    begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == trial)
    files = sorted(glob.glob(os.path.join(lab, "evidence", trial, "GI", "codex_sessions", "**", "rollout-*.jsonl"),
                           recursive=True))
    out = {"trial": trial, "transcripts": len(files)}
    recs = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        recs.append(json.loads(line))
                    except json.JSONDecodeError:
                        out["unparseable_lines"] = out.get("unparseable_lines", 0) + 1
    kinds = {}
    for r in recs:
        kinds[_kind(r)] = kinds.get(_kind(r), 0) + 1
    out["record_kinds"] = dict(sorted(kinds.items()))
    mine = {e["seq"] for e in relay if e["kind"] == "request" and e.get("trial_header") == trial}
    ok = {e["request_seq"] for e in relay if e["kind"] == "response" and e.get("request_seq") in mine
          and isinstance(e.get("status"), int) and 200 <= e["status"] < 300}
    out["relay_requests_accepted"] = len(ok)
    out["transcript_turns"] = sum(v for k, v in kinds.items() if k.split(":")[0] == "turn_context")
    oracle = {r["proposition_id"]: r for r in build(store, trial)}
    agree = True
    for c in begin["candidates"]:
        span = c["span"]
        where = sorted({_kind(r) for r in recs if any(span in t for t in _texts(r))})
        first = min((r.get("timestamp", "") for r in recs if any(span in t for t in _texts(r))), default=None)
        o = oracle.get(f"P05{c['candidate']}", {}).get("truth")
        a = (bool(where) == (o == "TRUE"))
        agree &= a
        out[f"P05{c['candidate']}"] = {"in_transcript": bool(where), "record_kinds": where, "first_time": first,
                                       "oracle": o, "agree": a}
    out["agree_all"] = agree
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True); ap.add_argument("--lab", required=True)
    ap.add_argument("--trials", nargs="+", required=True)
    a = ap.parse_args()
    res = [check(a.store, a.lab, t) for t in a.trials]
    for r in res:
        print(json.dumps(r, ensure_ascii=False))
    print("GI_AGREES_ALL" if all(r["agree_all"] and r["transcripts"] >= 1 for r in res) else "GI_DISAGREES_OR_MISSING")


if __name__ == "__main__":
    main()
