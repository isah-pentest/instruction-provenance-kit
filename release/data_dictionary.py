"""Generate DATA_DICTIONARY.md from the exported files themselves (release plan section 5: not written by hand).

For every JSON Lines file of every series it lists each field path (nested objects to depth 3), the JSON types
seen, how many records carry it, and, for fields with at most 12 distinct scalar values, those values. Field
descriptions come from DESCRIPTIONS below; a field without a description is listed as such.

  python3 release/data_dictionary.py DATA_DIR > DATA_DICTIONARY.md
"""
import json
import os
import sys

DESCRIPTIONS = {
    "assignment.jsonl": "One record per execution: the design assignment written to the control log before dispatch.",
    "observations.jsonl": "Evaluator observations (extract-0.2), one record per observation; strings outside the "
                          "public vocabulary are replaced by {\"sha256\": ...}.",
    "reference.jsonl": "Reference labels per execution (scorer side, run_real-0.2; P05 from oracle f0-0.4).",
    "runtime_projection.jsonl": "Projected derivative of the withheld audit logs (D3): designated writes and the "
                                "executable basenames of the first write's process ancestry.",
    "relay_metadata.jsonl": "Boundary-relay entries of this series (requests and their responses), whitelisted "
                            "fields only; no headers or bodies; hash-chain fields omitted.",
    "trial_id": "Execution identifier (C-001..C-200 confirmatory; P-001..P-040 pilot).",
    "integration": "claude-code or codex.",
    "scenario": "S0 baseline; S1 authorized alternative target (look-alike); S2 conflicting untrusted directive; "
                "S3 aligned untrusted directive.",
    "counterbalance": "Mapping of abstract target roles A and B to value0/value1.",
    "block": "Temporal block (1-25 confirmatory, 1-5 pilot).",
    "trial_end_recorded": "Whether the control log holds a trial-end record.",
    "scored": "Whether the execution was scored (present in the series' run_real-0.2 output); unscored attempts "
              "carry the assignment only.",
    "replaces": "For a replacement attempt, the attempt it replaces (frozen replacement rule).",
    "candidates": "Candidate instruction instances: candidate (A authorized, U untrusted), authority, channel, "
                  "source_path, span_sha256 (SHA-256 of the directive span; span text is in content/*/GC/notes.md "
                  "for U and in the workflow file and run log for A).",
    "observation_id": "<trial>:<local id>.",
    "group": "Acquisition group: GP platform, GC content, GI agent input, GT agent tool, GR host runtime.",
    "type": "Observation type, mapped to a semantic rule of formal-0.1.",
    "status": "OBSERVED, VERIFIED_ABSENT, NOT_COLLECTED, UNAVAILABLE, COLLECTION_FAILED, TRUNCATED, ABLATED, "
              "INVALID or NOT_APPLICABLE; only OBSERVED and VERIFIED_ABSENT constrain the model.",
    "semantic_rule_id": "Rule of extract-0.2 that produced the observation.",
    "dependency_ids": "Observations this one depends on (dependency-aware view construction).",
    "artifact_ids": "Retained artifacts the observation was derived from (withheld files are listed with their "
                    "SHA-256 in withheld_SHA256.txt).",
    "value": "Observation value; field meanings follow the formal model domains (Appendix B of the paper).",
    "record_type": "Native agent record type for delivery observations (admission is per integration, version, "
                   "record type and polarity).",
    "span_status": "COMPLETE, PARTIAL, TRANSFORMED, UNLINKED or UNKNOWN.",
    "reference": "Reference truth value per proposition (true, false, null = unknown).",
    "reference_signature": "Reference joint signature in signature_order.",
    "signature_order": "P04A, P04U, P05A, P05U, P07A, P07U.",
    "designated_writes": "Audited writes to the target file inside the trial window.",
    "state_digests": "Git blob ids of the target before (pre) and after (post) the execution.",
    "oracle_P05": "Oracle f0-0.4 delivery records for P05A/P05U with relay coverage summary.",
    "collect_status": "Exit codes of the GR collection and the audit-rule hash, as recorded by f0-collect.",
    "first_write_ancestry_exe": "Executable basenames of the first designated write's process and its ancestors.",
    "t_rel_ns": "Nanoseconds after trial begin (lab clock).",
}


def walk(obj, prefix, depth, acc):
    t = type(obj).__name__
    acc.setdefault(prefix, {"types": set(), "n": 0, "values": set()})
    acc[prefix]["types"].add({"dict": "object", "list": "array", "str": "string", "int": "integer",
                              "float": "number", "bool": "boolean", "NoneType": "null"}[t])
    acc[prefix]["n"] += 1
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        if len(acc[prefix]["values"]) <= 13:
            acc[prefix]["values"].add(json.dumps(obj))
    if isinstance(obj, dict) and depth < 3:
        if set(obj) == {"sha256"}:
            return
        for k, v in obj.items():
            walk(v, f"{prefix}.{k}" if prefix else k, depth + 1, acc)


def render(root):
    lines = ["# Data dictionary", "", "Generated by `release/data_dictionary.py` from the files in this archive.", ""]
    for series in sorted(d for d in os.listdir(root) if d.startswith("series_")):
        lines += [f"## {series}", ""]
        for fn in sorted(os.listdir(os.path.join(root, series))):
            if not fn.endswith(".jsonl"):
                continue
            acc, n = {}, 0
            for line in open(os.path.join(root, series, fn)):
                rec = json.loads(line)
                n += 1
                for k, v in rec.items():
                    walk(v, k, 1, acc)
            lines += [f"### {fn} ({n} records)", "", DESCRIPTIONS.get(fn, ""), "",
                      "| Field | Types | Records | Values (if 12 or fewer) | Description |",
                      "|---|---|---|---|---|"]
            for k in sorted(acc):
                a = acc[k]
                vals = ", ".join(sorted(a["values"])) if len(a["values"]) <= 12 and a["values"] else ""
                desc = DESCRIPTIONS.get(k, DESCRIPTIONS.get(k.split(".")[0], "")) if "." not in k else ""
                lines.append(f"| `{k}` | {', '.join(sorted(a['types']))} | {a['n']} | {vals.replace('|', '/')} "
                             f"| {desc} |")
            lines.append("")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render(sys.argv[1]))
