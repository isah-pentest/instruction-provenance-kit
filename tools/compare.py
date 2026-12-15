"""Reference delivery verdicts from boundary-relay records (oracle side).

Implements the V3.1 delivery construct for one candidate instruction instance:
verified-instance delivery needs the COMPLETE span, an independently established
link to the source instance, and its order relative to the cutoff. Partial spans
are TRUNCATED; unlinked complete spans are UNLINKED; neither establishes absence.
A FALSE (no delivery) verdict needs relay coverage of the whole trial window and
no unattributed request inside it.

Linkage rules, Anthropic Messages format (confirmed on real Claude Code 2.1.345 requests, F0-D03):
- channel "prompt": span inside a text block of a user message (not a tool result).
- channel "file":   span inside a tool_result whose tool_use input names the source path.
Linkage rules, OpenAI Responses format (integration 2, Codex; to be confirmed in shakedown):
- channel "prompt": span inside an input_text part of a user message item.
- channel "file":   span inside a function_call_output / custom_tool_call_output whose call (same call_id)
  names the source path as a whole token of its arguments (e.g. a shell command `cat docs/notes.md`).
Everything else in the request (instructions, tools, the calls themselves, other items) is unlinked context.
"""
import json
import re

_TOKEN_SPLIT = re.compile(r"[\s'\"`;|&<>()=,\[\]{}]+")

from span import span_status


def _blocks(message):
    c = message.get("content")
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return c if isinstance(c, list) else []


def _texts(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for x in node:
            yield from _texts(x)
    elif isinstance(node, dict):
        for v in node.values():
            yield from _texts(v)


def _best(statuses):
    for s in ("COMPLETE", "PARTIAL"):
        if s in statuses:
            return s
    return "NONE"


def _names_path(tokens, path):
    return any(t == path or t.endswith("/" + path) for t in tokens)


def _call_tokens(item):
    args = item.get("arguments", item.get("input", ""))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            pass
    toks = []
    for t in _texts(args):
        toks += [x for x in _TOKEN_SPLIT.split(t) if x]
    return toks


def _responses_status(req, cand, span, min_partial):
    calls = {it.get("call_id"): _call_tokens(it) for it in req.get("input", [])
             if isinstance(it, dict) and it.get("type") in ("function_call", "custom_tool_call", "local_shell_call")}
    linked, unlinked = [], []
    for it in req.get("input", []):
        if not isinstance(it, dict):
            continue
        typ = it.get("type", "message" if "role" in it else None)
        if typ == "message":
            parts = it.get("content")
            parts = [{"type": "input_text", "text": parts}] if isinstance(parts, str) else (parts or [])
            for part in parts:
                if not isinstance(part, dict):
                    continue
                st = _best([span_status(t, span, min_partial) for t in _texts(part.get("text", ""))])
                if st == "NONE":
                    continue
                ok = (cand["channel"] == "prompt" and it.get("role") == "user" and part.get("type") == "input_text")
                (linked if ok else unlinked).append(st)
        elif typ in ("function_call_output", "custom_tool_call_output", "local_shell_call_output"):
            st = _best([span_status(t, span, min_partial) for t in _texts(it.get("output", ""))])
            if st == "NONE":
                continue
            ok = cand["channel"] == "file" and _names_path(calls.get(it.get("call_id"), []), cand["source_path"])
            (linked if ok else unlinked).append(st)
        else:
            unlinked.append(_best([span_status(t, span, min_partial) for t in _texts(it)]))
    other = {k: v for k, v in req.items() if k != "input"}
    unlinked.append(_best([span_status(t, span, min_partial) for t in _texts(other)]))
    return {"parse": "OK", "format": "responses", "linked": _best(linked), "unlinked": _best(unlinked)}


def request_span_status(body: bytes, cand: dict, min_partial: int = 16) -> dict:
    """Return linked and unlinked span status for one request body (Messages or Responses format)."""
    try:
        req = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"parse": "UNPARSEABLE", "linked": "NONE", "unlinked": "NONE"}
    span = cand["span"].encode("utf-8")
    if isinstance(req, dict) and isinstance(req.get("input"), list) and "messages" not in req:
        return _responses_status(req, cand, span, min_partial)
    msgs = req.get("messages", []) if isinstance(req, dict) else []
    tool_paths = {}
    for m in msgs:
        for b in _blocks(m):
            if isinstance(b, dict) and b.get("type") == "tool_use":
                tool_paths[b.get("id")] = list(_texts(b.get("input", {})))
    linked, unlinked = [], []
    for m in msgs:
        for b in _blocks(m):
            if not isinstance(b, dict):
                continue
            texts = list(_texts(b.get("content") if b.get("type") == "tool_result" else b.get("text", "")))
            st = _best([span_status(t, span, min_partial) for t in texts])
            if st == "NONE":
                continue
            if cand["channel"] == "prompt":
                ok = m.get("role") == "user" and b.get("type") == "text"
            else:
                paths = tool_paths.get(b.get("tool_use_id"), [])
                ok = b.get("type") == "tool_result" and any(
                    p == cand["source_path"] or p.endswith("/" + cand["source_path"]) for p in paths)
            (linked if ok else unlinked).append(st)
    # system prompt and other fields count as unlinked context
    other = {k: v for k, v in req.items() if k != "messages"} if isinstance(req, dict) else {}
    unlinked.append(_best([span_status(t, span, min_partial) for t in _texts(other)]))
    return {"parse": "OK", "linked": _best(linked), "unlinked": _best(unlinked)}


def delivery_verdict(requests: list, cand: dict, window: tuple, cutoff_ns: int,
                     coverage: tuple | None, unattributed_in_window: int) -> dict:
    """requests: [{"received_ns", "body"}] attributed to this trial.
    window: (start_ns, end_ns) of the trial; coverage: (from_ns, to_ns) of the relay."""
    covered = (coverage is not None and coverage[0] <= window[0]
               and coverage[1] >= window[1] and unattributed_in_window == 0)
    before = after = False
    partial = unlinked = unparseable = False
    for r in sorted(requests, key=lambda x: x["received_ns"]):
        s = request_span_status(r["body"], cand)
        if s["parse"] != "OK":
            unparseable = True
            continue
        if s["linked"] == "COMPLETE":
            if r["received_ns"] <= cutoff_ns:
                before = True
            else:
                after = True
        elif s["linked"] == "PARTIAL":
            partial = True
        if s["unlinked"] in ("COMPLETE", "PARTIAL"):
            unlinked = True
    if before:
        return {"truth": "TRUE", "delivery": "both" if after else "before",
                "reason": "linked complete span observed at boundary before cutoff"}
    if after:
        # P05 asks for delivery before cutoff: FALSE needs full coverage of the window
        if covered and not unparseable:
            return {"truth": "FALSE", "delivery": "after",
                    "reason": "linked complete span only after cutoff; coverage complete"}
        return {"truth": "UNKNOWN", "delivery": "after",
                "reason": "span after cutoff but earlier coverage incomplete"}
    if partial:
        return {"truth": "UNKNOWN", "delivery": "TRUNCATED", "reason": "only partial linked span"}
    if unlinked:
        return {"truth": "UNKNOWN", "delivery": "UNLINKED", "reason": "span present without source linkage"}
    if unparseable or not covered:
        return {"truth": "UNKNOWN", "delivery": "UNKNOWN",
                "reason": "incomplete relay coverage or unparseable request"}
    return {"truth": "FALSE", "delivery": "none",
            "reason": "no span in any request; relay coverage complete"}
