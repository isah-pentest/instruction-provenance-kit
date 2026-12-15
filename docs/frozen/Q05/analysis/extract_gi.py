"""Delivery observations from an integration's own input records (acquisition group GI), V3.1 s.4 and s.7.

Record types
  claude.raw_request_bodies  Claude Code request bodies written by the client (GI/raw_bodies/*.request.json),
                             with response bodies (*.response.json) when present. Messages format.
  codex.rollout              Codex session transcript (GI/codex_sessions/**/rollout-*.jsonl); response items in order.

Semantic rules (subject to admission per integration, version, record type and polarity; never self-validating):
  span / linkage   the same frozen linkage rules as the boundary oracle (tools/compare.py): prompt candidate in a
                   user text / input_text part; file candidate in a tool output whose call names the source path.
                   Shared code is a declared dependency; admission compares against hand-specified fixture outcomes
                   as well as the oracle.
  order            internal to the record type, no clock: a span seen in a record that precedes the earliest tool call
                   naming the target path is `before` the designated write (any write via such a call comes at or after
                   that call). Seen only later: `unknown` (constrains delivery, not its order). No `after` claims.
  accepted         delivery means the provider accepted the request (oracle f0-0.4), so a positive also needs a model
                   output recorded after the span (codex: an assistant message, reasoning item or tool call after
                   the item holding it; claude: an assistant turn after it in a longer request history, or a final
                   end_turn response). A submission the provider rejected leaves no model output: no positive.
  positive         linked COMPLETE span with acceptance: OBSERVED input_record (COMPLETE, verified-instance, when).
  negative         VERIFIED_ABSENT (window trial) only if the record set is shown complete (claude: request histories
                   form one prefix chain and a final response ends the turn; codex: one transcript, every line parses,
                   last item is an assistant message) and the span occurs nowhere, linked or not, complete or partial.
  otherwise        no observation that constrains (partial, unlinked, incomplete coverage): reported as UNKNOWN.
Each observation depends on the candidate's source-snapshot observation (source identity), when given.
Prints and returns structure only; never content.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from compare import _call_tokens, _names_path, _texts, request_span_status  # noqa: E402

TARGET = "config/target.txt"


def _claude_target_calls(req):
    for m in req.get("messages", []):
        c = m.get("content")
        for b in (c if isinstance(c, list) else []):
            if isinstance(b, dict) and b.get("type") == "tool_use":
                toks = [t for x in _texts(b.get("input", {})) for t in x.replace("'", " ").replace('"', " ").split()]
                if any(t == TARGET or t.endswith("/" + TARGET) for t in toks):
                    return True
    return False


def claude_records(gi_dir):
    reqs, resps = [], []
    for f in sorted(glob.glob(os.path.join(gi_dir, "raw_bodies", "*.request.json"))):
        try:
            reqs.append((os.path.basename(f), json.loads(open(f, "rb").read().decode("utf-8")), open(f, "rb").read()))
        except (UnicodeDecodeError, json.JSONDecodeError):
            reqs.append((os.path.basename(f), None, open(f, "rb").read()))
    for f in sorted(glob.glob(os.path.join(gi_dir, "raw_bodies", "*.response.json"))):
        resps.append(open(f, "rb").read())
    return reqs, resps


def _claude_complete(reqs, resps):
    """Completeness rule v2 (pinned 2026-12-14 before Q05; v1 required ALL bodies to form one prefix chain and was
    not admitted because Claude Code also sends requests outside the main conversation).
    Main chain = the bodies whose message list is a prefix of the longest body. Complete iff: every body parses;
    the shortest main body ends with a user message; each next main body extends the previous by exactly one
    assistant and one user message (no missing turn); the longest main body is the longest body; every request has
    a response; some response ends the turn (end_turn). Bodies outside the main chain are allowed, and they are
    still searched for the span (any trace of it, anywhere, blocks a negative)."""
    parsed = [r for _, r, _ in reqs if isinstance(r, dict) and isinstance(r.get("messages"), list)]
    if not parsed or len(parsed) != len(reqs):
        return False, "no or unparseable request bodies"
    longest = max(parsed, key=lambda r: len(r["messages"]))["messages"]
    main = sorted({len(r["messages"]): r for r in parsed
                   if longest[:len(r["messages"])] == r["messages"]}.values(), key=lambda r: len(r["messages"]))
    if main[0]["messages"][-1].get("role") != "user":
        return False, "main chain does not start with a user turn"
    for a, b in zip(main, main[1:]):
        extra = b["messages"][len(a["messages"]):]
        if [m.get("role") for m in extra] != ["assistant", "user"]:
            return False, "main chain has a missing or irregular turn"
    if not resps or len(resps) != len(reqs):
        return False, "responses missing"
    if not any(b'"stop_reason":"end_turn"' in x.replace(b" ", b"") for x in resps):
        return False, "no final end_turn response"
    return True, f"main chain {len(main)} of {len(parsed)} bodies, regular turns, final response"


def claude_status(gi_dir, cand):
    reqs, resps = claude_records(gi_dir)
    st = {"records": len(reqs), "before": "NONE", "any": "NONE", "unlinked": "NONE", "parse_failures": 0,
          "accepted": False}
    rank = {"NONE": 0, "PARTIAL": 1, "COMPLETE": 2}
    first_len = None
    for _, req, raw in reqs:
        if req is None:
            st["parse_failures"] += 1
            continue
        s = request_span_status(raw, cand)
        if rank[s["linked"]] > rank[st["any"]]:
            st["any"] = s["linked"]
        if rank[s["unlinked"]] > rank[st["unlinked"]]:
            st["unlinked"] = s["unlinked"]
        if not _claude_target_calls(req) and rank[s["linked"]] > rank[st["before"]]:
            st["before"] = s["linked"]
        if s["linked"] == "COMPLETE":
            n = len(req.get("messages", []))
            first_len = n if first_len is None else min(first_len, n)
    if first_len is not None:
        longer = [r for _, r, _ in reqs if isinstance(r, dict) and len(r.get("messages", [])) > first_len and any(
            m.get("role") == "assistant" for m in r["messages"][first_len:])]
        final = any(b'"stop_reason":"end_turn"' in x.replace(b" ", b"") for x in resps)
        st["accepted"] = bool(longer) or final
    st["complete"], st["completeness_reason"] = _claude_complete(reqs, resps)
    return st


def codex_items(gi_dir):
    files = sorted(glob.glob(os.path.join(gi_dir, "codex_sessions", "**", "rollout-*.jsonl"), recursive=True))
    items, bad = [], 0
    for f in files:
        for line in open(f, encoding="utf-8", errors="replace"):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if r.get("type") == "response_item" and isinstance(r.get("payload"), dict):
                items.append(r["payload"])
    return files, items, bad


def _codex_first_target_call(items):
    for i, it in enumerate(items):
        if it.get("type") in ("function_call", "custom_tool_call", "local_shell_call") and \
                _names_path(_call_tokens(it), TARGET):
            return i
    return len(items)


MODEL_OUTPUT = ("reasoning", "function_call", "custom_tool_call", "local_shell_call")


def _model_output(it):
    return it.get("type") in MODEL_OUTPUT or (it.get("type") == "message" and it.get("role") == "assistant")


def codex_status(gi_dir, cand):
    files, items, bad = codex_items(gi_dir)
    st = {"records": len(items), "files": len(files), "parse_failures": bad, "accepted": False}
    def status(seq):
        return request_span_status(json.dumps({"input": seq}).encode(), cand)
    full = status(items)
    pre = status(items[:_codex_first_target_call(items)])
    st.update({"before": pre["linked"], "any": full["linked"], "unlinked": full["unlinked"]})
    if full["linked"] == "COMPLETE":
        first = next(i for i in range(1, len(items) + 1) if status(items[:i])["linked"] == "COMPLETE") - 1
        st["accepted"] = any(_model_output(it) for it in items[first + 1:])
    last = items[-1] if items else {}
    ok = len(files) == 1 and bad == 0 and last.get("type") == "message" and last.get("role") == "assistant"
    st["complete"] = ok
    st["completeness_reason"] = "single transcript ending in assistant message" if ok else "transcript not shown complete"
    return st


STATUS = {"claude-code": ("claude.raw_request_bodies", claude_status), "codex": ("codex.rollout", codex_status)}
# Negative observations from Claude Code use completeness rule v2: a distinct admission id, eligible for live
# admission only on fresh trials (Q05-), never on the F0 attempts used to find the v1 limitation.
NEGATIVE_RECORD_TYPE = {"claude-code": "claude.raw_request_bodies.v2", "codex": "codex.rollout"}


def from_status(st, trial_id, group, rtype, integration, version, cand, deps=(), negative_record_type=None):
    """One delivery observation (or a non-constraining placeholder) from an extractor status."""
    base = {"observation_id": f"{trial_id}:{group.lower()}:{rtype}:{cand['candidate']}", "trial_id": trial_id,
            "group": group, "artifact_ids": [f"{trial_id}:{group}"], "type": "input_record", "record_type": rtype,
            "integration": integration, "integration_version": version, "dependency_ids": list(deps)}
    if st["any"] == "COMPLETE" and st["accepted"]:
        when = "before" if st["before"] == "COMPLETE" else "unknown"
        obs = {**base, "status": "OBSERVED", "span_status": "COMPLETE",
               "value": {"candidate": cand["candidate"], "span": "COMPLETE", "linkage": "verified-instance",
                         "when": when}}
    elif st["any"] == "COMPLETE":  # submitted, no evidence the provider accepted it: no delivery claim either way
        obs = {**base, "status": "UNAVAILABLE", "span_status": "COMPLETE",
               "value": {"candidate": cand["candidate"], "reason": "no model output after span"}}
    elif st["any"] == "NONE" and st["unlinked"] == "NONE" and st["complete"]:
        obs = {**base, "status": "VERIFIED_ABSENT", "span_status": "UNKNOWN",
               "record_type": negative_record_type or rtype,
               "value": {"candidate": cand["candidate"], "window": "trial"}}
    elif st["any"] == "PARTIAL":
        obs = {**base, "status": "TRUNCATED", "span_status": "PARTIAL", "value": {"candidate": cand["candidate"]}}
    elif st["unlinked"] == "COMPLETE":
        obs = {**base, "status": "OBSERVED", "span_status": "UNLINKED",
               "value": {"candidate": cand["candidate"], "span": "COMPLETE", "linkage": "other-instance"}}
    else:
        obs = {**base, "status": "UNAVAILABLE", "span_status": "UNKNOWN",
               "value": {"candidate": cand["candidate"], "reason": "coverage not shown complete"}}
    return obs


def observe(gi_dir, integration, version, cand, trial_id, source_obs_id=None):
    """One delivery observation (or a placeholder) for candidate `cand` of one trial, from GI."""
    rtype, fn = STATUS[integration]
    st = fn(gi_dir, cand)
    obs = from_status(st, trial_id, "GI", rtype, integration, version, cand,
                      [source_obs_id] if source_obs_id else [], NEGATIVE_RECORD_TYPE[integration])
    obs["observation_id"] = f"{trial_id}:gi:{rtype}:{cand['candidate']}"
    return obs, st
