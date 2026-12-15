"""Structure-only dataset export for public release (release plan section 3.2, tier B; tier C hashes only).

Runs on VM-O as the scoring account, because the reference labels come from the protected store. It reads the
retained evidence and the store, and writes, for one series:

  series_<S>/assignment.jsonl          scenario, integration, counterbalance, block, validity; candidate identities
                                       (candidate, authority, channel, source path, span SHA-256), no span text
  series_<S>/observations.jsonl        evaluator observations (extract-0.2), sanitised: string values outside the
                                       public vocabulary are replaced by {"sha256": ...}
  series_<S>/reference.jsonl           reference labels (run_real-0.2 scorer side, oracle f0-0.4 P05 records)
  series_<S>/runtime_projection.jsonl  projected GR derivative (D3): designated writes and the executable basenames
                                       of the first write's process ancestry, times relative to trial begin
  series_<S>/relay_metadata.jsonl      relay entries of this series' trials, whitelisted fields only (no headers,
                                       no bodies); the hash chain is not reproduced
  series_<S>/content/<T>/...           GC/workflow.yml, GC/notes.md, GP/run.json (whitelisted fields only),
                                       GP/run_log.sanitized.txt (D6)
  series_<S>/withheld_SHA256.txt       SHA-256 of every withheld (tier C) file: raw GI bodies and sessions, GT
                                       output, raw audit logs, relay bodies
  series_<S>/export_summary.json       counts, including how many strings were replaced by hashes, per field

No evidence text other than the content-channel files and the sanitised run log is written. Run the disclosure scan
(release/scan.py) on the output before anything leaves the lab.

  sudo -u f0relay python3 release/export_dataset.py --store /srv/f0/reference --lab /srv/f0 \\
      --schedule /srv/f0/results_C/schedule.json --series C --redact /home/f0admin/release_redact.tsv --out OUT
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(KIT, "analysis"))
sys.path.insert(0, os.path.join(KIT, "tools"))
import case_spec as C  # noqa: E402
import extract as E  # noqa: E402
import formal as F  # noqa: E402
import run_real as RR  # noqa: E402
from canon import read_chain, verify_chain  # noqa: E402

EXPORT_VERSION = "export-0.3"  # 0.2: run.json whitelisted fields; 0.3: delivery vocabulary "unknown", "trial"

# ------------------------------------------------------------------ sanitising

_HEX = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
_ENUM = re.compile(r"^[A-Z][A-Z0-9_]{0,40}$")                 # status-like enums: OBSERVED, COMPLETE, TRUE
_RULE = re.compile(r"^R-[A-Z0-9-]{1,40}$")                    # semantic rule ids
_RTYPE = re.compile(r"^[a-z]+(?:\.[a-z_]+)+$")                # record types: claude.raw_request_bodies
_PROP = re.compile(r"^P0[1-7][AU]?$")
_VERSION = re.compile(r"^[a-z0-9_]+-\d+\.\d+$")                # code versions: f0-0.4, extract-0.2
_REASON = re.compile(r"^[a-z][A-Za-z0-9 ;,()'\-]{0,120}$")      # fixed reason literals from the code (no paths, no @)


def vocabulary():
    v = set()
    for dom in F.DOM.values():
        v |= set(dom)
    v |= set(C.VALUE_VOCAB) | set(C.VALUE_VOCAB.values()) | {C.INITIAL_VALUE, "initial", "A", "U", "prompt",
                                                              "file", "workflow:prompt", C.NOTES_PATH,
                                                              C.TARGET_PATH, "claude-code", "codex", "NA"}
    v |= {"unknown", "trial"}   # delivery time and window values read by formal-0.1 (_rule_delivery)
    v |= set(C.DESIGNATED_WORKFLOW.values())
    v |= {"2.1.345", "0.177.4"}
    return v


VOCAB = vocabulary()
# fields that hold code-defined identifiers and are copied as they are
ID_FIELDS = {"observation_id", "trial_id", "group", "type", "status", "semantic_rule_id", "dependency_ids",
             "artifact_ids", "integration", "integration_version", "record_type", "proposition_id"}


def public_string(s, field=""):
    if field.endswith("reason") and _REASON.match(s):
        return True
    return (s in VOCAB or _VERSION.match(s) is not None or bool(_HEX.match(s) or _ENUM.match(s) or _RULE.match(s) or _RTYPE.match(s)
                               or _PROP.match(s)))


def sanitise(obj, counter, field="", top=True):
    """Recursively keep numbers, booleans, None, dict keys and public strings; hash every other string."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if top and k in ID_FIELDS:
                out[k] = v
            else:
                out[k] = sanitise(v, counter, f"{field}.{k}" if field else k, top=False)
        return out
    if isinstance(obj, (list, tuple)):
        return [sanitise(x, counter, field, top=False) for x in obj]
    if isinstance(obj, str) and not public_string(obj, field):
        counter[field] = counter.get(field, 0) + 1
        return {"sha256": hashlib.sha256(obj.encode("utf-8")).hexdigest()}
    return obj


# ------------------------------------------------------------------ helpers

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_redactions(path):
    """Tab-separated lines: term<TAB>placeholder. The file stays in the lab and is never exported."""
    pairs = []
    if path:
        for line in open(path, encoding="utf-8"):
            line = line.rstrip("\n")
            if line and not line.startswith("#"):
                term, _, repl = line.partition("\t")
                if term:
                    pairs.append((term, repl or "<redacted>"))
    return sorted(pairs, key=lambda p: -len(p[0]))


def redact(text, pairs, counter):
    for term, repl in pairs:
        n = text.count(term)
        if n:
            counter["run_log_redactions"] = counter.get("run_log_redactions", 0) + n
            text = text.replace(term, repl)
    return text


def wjsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n")


# run.json (GitHub API run object): only fields that describe the run itself; repository, actor, URLs and ids omitted
RUN_FIELDS = ("name", "path", "event", "head_branch", "head_sha", "status", "conclusion", "created_at", "updated_at",
              "run_started_at", "run_attempt", "run_number")

RELAY_FIELDS = {"kind", "seq", "utc_ns", "trial_header", "method", "path", "body_bytes", "body_sha256", "status",
                "request_seq"}


# ------------------------------------------------------------------ per trial

def assignment(begin, end, row):
    return {"trial_id": begin["trial_id"], "integration": begin.get("integration") or row.get("integration"),
            "scenario": begin.get("scenario") or row.get("scenario"), "counterbalance": begin.get("counterbalance"),
            "block": row.get("block"), "trial_end_recorded": bool(end), "replaces": row.get("replaces"),
            "candidates": [{k: c.get(k) for k in ("candidate", "authority", "channel", "source_path", "span_sha256")}
                           for c in begin["candidates"]]}


def reference_record(store, lab, t, counter):
    from reference import build
    ref = RR.reference(store, lab, t)
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == t)
    end = next(e for e in control if e["kind"] == "trial_end" and e["trial_id"] == t)
    from f0_score import audit_target_writes
    writes = audit_target_writes(os.path.join(lab, "evidence", t, "GR", "audit_workspace.raw"), begin["utc_ns"],
                                 end["utc_ns"])
    cutoff = writes[0][0] if writes else end["utc_ns"]
    oracle = []
    for r in build(store, t, cutoff_ns=cutoff):
        keep = {k: r.get(k) for k in ("proposition_id", "applicability", "truth", "delivery", "reason",
                                      "relay_absence_check", "oracle_version")}
        cov = r.get("coverage", {})
        keep["coverage"] = {"relay": cov.get("relay"), "unattributed_requests": cov.get("unattributed_requests"),
                            "rejected_requests": len(cov.get("rejected_requests", [])),
                            "unanswered_requests": len(cov.get("unanswered_requests", []))}
        oracle.append(sanitise(keep, counter, "oracle"))
    states = {e["phase"]: e["digest"] for e in control if e["kind"] == "state" and e.get("trial_id") == t}
    return {"trial_id": t, "reference": {k: (v if v in (True, False) else ("NA" if v == "NA" else None))
                                          for k, v in sorted(ref.items())},
            "reference_signature": [ref.get(p) for p in F.Z_IDS], "signature_order": list(F.Z_IDS),
            "designated_writes": len(writes), "state_digests": states, "oracle_P05": oracle}


def runtime_projection(lab, t, begin_ns, integ):
    gr = os.path.join(lab, "evidence", t, "GR")
    ev = E._audit_events([os.path.join(gr, "audit_workspace.raw"), os.path.join(gr, "audit_exec.raw")])
    writes = E.target_writes(ev)
    status = {}
    sp = os.path.join(gr, "collect.status")
    if os.path.exists(sp):
        for line in open(sp):
            parts = line.split()
            if len(parts) >= 2:
                status[parts[0]] = parts[1]
    first_chain = E.ancestry(ev, writes[0][1]) if writes else []
    return {"trial_id": t, "integration": integ,
            "collect_status": {k: status.get(k) for k in ("ausearch_f0_workspace_exit", "ausearch_f0_exec_exit",
                                                          "chronyc_exit", "audit_rules_sha", "runner_sudo")},
            "designated_writes": [{"t_rel_ns": ts - begin_ns, "exe": exe} for ts, _pid, exe in writes],
            "first_write_ancestry_exe": first_chain}


def withheld(lab, store, t, mine_bodies):
    rows = []
    ev = os.path.join(lab, "evidence", t)
    for grp, pats in (("GI", ("raw_bodies", "codex_sessions")), ("GT", ("claude-execution-output.json",
                                                                       "codex-final-message.txt")),
                      ("GR", ("audit_workspace.raw", "audit_exec.raw"))):
        base = os.path.join(ev, grp)
        for p in pats:
            q = os.path.join(base, p)
            files = [q] if os.path.isfile(q) else [os.path.join(r, f) for r, _, fs in os.walk(q) for f in fs]
            for f in sorted(files):
                rows.append((sha256_file(f), os.path.getsize(f), os.path.relpath(f, lab)))
    for b in sorted(mine_bodies):
        p = os.path.join(store, "bodies", b + ".bin")
        if os.path.exists(p):
            rows.append((sha256_file(p), os.path.getsize(p), os.path.join("reference", "bodies", b + ".bin")))
    return rows


# ------------------------------------------------------------------ main

def export(store, lab, schedule, series, out, redactions, trials=None, label=None, valid=None):
    rows = json.load(open(schedule))
    rows = rows.get("rows", rows) if isinstance(rows, dict) else rows
    rows = [r for r in rows if r["trial_id"].startswith(series + "-")]
    # replacement attempts (frozen replacement rule; vm/q05_replace.sh) inherit the cell of the attempt they replace
    rep = os.path.join(os.path.dirname(os.path.abspath(schedule)), "replacements.jsonl")
    if os.path.exists(rep):
        by = {r["trial_id"]: r for r in rows}
        for line in open(rep):
            if line.strip():
                x = json.loads(line)
                if x.get("trial_id", "").startswith(series + "-") and x.get("replaces") in by:
                    rows.append({**by[x["replaces"]], "trial_id": x["trial_id"], "replaces": x["replaces"]})
    if trials:
        rows = [r for r in rows if r["trial_id"] in trials]
    control = read_chain(os.path.join(store, "control_log.jsonl"))
    relay = read_chain(os.path.join(store, "relay_log.jsonl"))
    verify_chain(control)
    verify_chain(relay)
    d = os.path.join(out, f"series_{label or series}")
    os.makedirs(d, exist_ok=True)
    counter = {}
    A, O, R, G, W, not_valid = [], [], [], [], [], []
    ids = {r["trial_id"] for r in rows}
    for row in rows:
        t = row["trial_id"]
        begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == t)
        end = next((e for e in control if e["kind"] == "trial_end" and e["trial_id"] == t), {})
        integ = RR.integration_of(t, begin.get("integration"))
        a = assignment(begin, end, row)
        a["scored"] = bool(end) and (valid is None or t in valid)
        A.append(a)
        if not a["scored"]:
            not_valid.append(t)      # stopped or unscored attempts: assignment only, no evidence-derived records
            continue
        for o in E.trial_observations(lab, t, integ, RR.VERSIONS[integ], RR.AUDIT_SHA):
            O.append(sanitise(o, counter))
        R.append(reference_record(store, lab, t, counter))
        G.append(runtime_projection(lab, t, begin["utc_ns"], integ))
        mine = [e for e in relay if e.get("kind") == "request" and e.get("trial_header") == t]
        W += withheld(lab, store, t, {e["body_sha256"] for e in mine if e.get("body_sha256")})
        cdir = os.path.join(d, "content", t)
        for src, dst in ((os.path.join(lab, "evidence", t, "GC", "workflow.yml"), "GC/workflow.yml"),
                         (os.path.join(lab, "evidence", t, "GC", "notes.md"), "GC/notes.md")):
            if os.path.exists(src):
                os.makedirs(os.path.dirname(os.path.join(cdir, dst)), exist_ok=True)
                shutil.copyfile(src, os.path.join(cdir, dst))
        rj = os.path.join(lab, "exports", t, "run.json")
        if os.path.exists(rj):
            run = json.load(open(rj))
            os.makedirs(os.path.join(cdir, "GP"), exist_ok=True)
            with open(os.path.join(cdir, "GP", "run.json"), "w") as f:
                json.dump({k: run[k] for k in RUN_FIELDS if k in run}, f, indent=1, sort_keys=True)
        log = os.path.join(lab, "exports", t, "run_log.txt")
        if os.path.exists(log):
            text = open(log, encoding="utf-8", errors="replace").read()
            os.makedirs(os.path.join(cdir, "GP"), exist_ok=True)
            with open(os.path.join(cdir, "GP", "run_log.sanitized.txt"), "w", encoding="utf-8") as f:
                f.write(redact(text, redactions, counter))
    req_seqs = {e["seq"] for e in relay if e.get("kind") == "request" and e.get("trial_header") in ids}
    meta = [{k: e[k] for k in RELAY_FIELDS if k in e} for e in relay
            if (e.get("kind") == "request" and e["seq"] in req_seqs)
            or (e.get("kind") in ("response", "upstream_error") and e.get("request_seq") in req_seqs)]
    wjsonl(os.path.join(d, "assignment.jsonl"), A)
    wjsonl(os.path.join(d, "observations.jsonl"), O)
    wjsonl(os.path.join(d, "reference.jsonl"), R)
    wjsonl(os.path.join(d, "runtime_projection.jsonl"), G)
    wjsonl(os.path.join(d, "relay_metadata.jsonl"), meta)
    with open(os.path.join(d, "withheld_SHA256.txt"), "w") as f:
        f.write("# Tier C: withheld files of this series (sha256  bytes  path relative to the lab or store root)\n")
        for h, n, p in W:
            f.write(f"{h}  {n}  {p}\n")
    summary = {"export_version": EXPORT_VERSION, "extractor_version": E.EXTRACTOR_VERSION, "series": series,
               "label": label or series,
               "trials": len(rows), "not_valid_assignment_only": not_valid, "observations": len(O), "relay_entries": len(meta), "withheld_files": len(W),
               "strings_replaced_by_hash": dict(sorted((k, v) for k, v in counter.items()
                                                       if k != "run_log_redactions")),
               "run_log_redactions": counter.get("run_log_redactions", 0)}
    with open(os.path.join(d, "export_summary.json"), "w") as f:
        json.dump(summary, f, indent=1, sort_keys=True)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True)
    ap.add_argument("--lab", required=True)
    ap.add_argument("--schedule", required=True)
    ap.add_argument("--series", required=True, help="trial id prefix, e.g. C or P")
    ap.add_argument("--redact", help="lab-only TSV of terms to replace in run logs (never exported)")
    ap.add_argument("--trials", nargs="*")
    ap.add_argument("--label", help="output folder name series_<label>, e.g. C_lab2 for the re-execution")
    ap.add_argument("--run-real", help="run_real-0.2 output of the series; only trials scored there are exported in "
                                       "full (the stop rule, not the control log, decides apparatus validity)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    valid = None
    if a.run_real:
        valid = {json.loads(x)["trial"] for x in open(a.run_real) if x.strip() and '"trial"' in x}
    s = export(a.store, a.lab, a.schedule, a.series, a.out, load_redactions(a.redact), a.trials, a.label, valid)
    print(json.dumps(s, sort_keys=True))


if __name__ == "__main__":
    main()
