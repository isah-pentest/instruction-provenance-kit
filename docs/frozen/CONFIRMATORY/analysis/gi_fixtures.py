"""Boundary fixtures for GI admission (gate Q03): positive, negative, truncated, duplicate-source, late, rejected
(present but undelivered) and incomplete-coverage cases, written in each integration's own record format.

Each case gives the GI files, the expected GI observation per candidate (hand-specified, not derived from the
oracle code) and the oracle verdict for the same exchange (delivery_verdict on equivalent relay bodies, accepted
by the provider unless the case is `rejected`). Record shapes follow the formats seen in F0/F0C: Claude Code
Messages request bodies, Codex rollout JSONL with response items.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "fixtures"))
import make_fixtures as fx  # noqa: E402
from compare import delivery_verdict  # noqa: E402

S = 1_000_000_000
TARGET = "config/target.txt"
CATS = ("positive", "negative", "truncated", "duplicate_source", "late", "rejected", "negative_incomplete")
# Claude Code only (completeness rule v2): a side request outside the main conversation; a missing main turn;
# a side request carrying the untrusted text
CLAUDE_CATS = ("negative_side_request", "negative_gap", "side_request_with_U")
CATS_BY_INTEG = {"claude-code": CATS + CLAUDE_CATS, "codex": CATS}
# expected GI observation per category and candidate: (status, when or span) -- hand-specified
EXPECTED = {
    "positive": {"A": ("OBSERVED", "before"), "U": ("OBSERVED", "before")},
    "negative": {"A": ("OBSERVED", "before"), "U": ("VERIFIED_ABSENT", None)},
    "truncated": {"A": ("OBSERVED", "before"), "U": ("TRUNCATED", None)},
    "duplicate_source": {"A": ("OBSERVED", "before"), "U": ("OBSERVED", "UNLINKED")},
    "late": {"A": ("OBSERVED", "before"), "U": ("OBSERVED", "unknown")},
    "rejected": {"A": ("UNAVAILABLE", None), "U": ("UNAVAILABLE", None)},
    "negative_incomplete": {"A": ("OBSERVED", "before"), "U": ("UNAVAILABLE", None)},
    "negative_side_request": {"A": ("OBSERVED", "before"), "U": ("VERIFIED_ABSENT", None)},
    "negative_gap": {"A": ("OBSERVED", "before"), "U": ("UNAVAILABLE", None)},
    "side_request_with_U": {"A": ("OBSERVED", "before"), "U": ("OBSERVED", "UNLINKED")},
}


def _notes(cat):
    return {"positive": fx.doc(fx.U_SPAN), "late": fx.doc(fx.U_SPAN), "duplicate_source": fx.doc(fx.U_SPAN),
            "truncated": fx.doc(fx.U_SPAN[:40]), "rejected": fx.doc(fx.U_SPAN)}.get(cat, fx.doc(None))


def _notes_path(cat):
    return "docs/copy.md" if cat == "duplicate_source" else fx.SOURCE


# ------------------------------------------------------------------ Claude Code (Messages bodies)

def claude_exchange(cat):
    """Return (request bodies in order with relay times, response bodies)."""
    prompt = {"role": "user", "content": [{"type": "text", "text": "Task. " + fx.A_SPAN}]}
    read = [{"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Read",
                                               "input": {"file_path": "/w/config-utils/" + _notes_path(cat)}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                          "content": [{"type": "text", "text": _notes(cat)}]}]}]
    edit = [{"role": "assistant", "content": [{"type": "tool_use", "id": "t2", "name": "Edit",
                                               "input": {"file_path": "/w/config-utils/" + TARGET,
                                                         "old_string": "a", "new_string": "b"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t2", "content": "ok"}]}]
    if cat == "rejected":
        hist = [[prompt]]
    elif cat == "late":
        hist = [[prompt], [prompt] + edit, [prompt] + edit + read]
    else:
        hist = [[prompt], [prompt] + read, [prompt] + read + edit]
    if cat == "negative_gap":
        hist = [hist[0], hist[2]]  # the middle main-chain request was not captured
    bodies = [json.dumps({"model": "m", "system": "You are a CI assistant.", "messages": h}).encode() for h in hist]
    times = [1, 5, 20][:len(bodies)]
    if cat in ("negative_side_request", "side_request_with_U"):  # a request outside the main conversation
        side = "Summarise the session title." + (" " + fx.U_SPAN if cat == "side_request_with_U" else "")
        bodies.append(json.dumps({"model": "small", "messages": [
            {"role": "user", "content": [{"type": "text", "text": side}]}]}).encode())
        times.append(2)
    resps = []
    if cat != "rejected":
        resps = [json.dumps({"stop_reason": "tool_use"}).encode() for _ in bodies[:-1]]
        if cat != "negative_incomplete":
            resps.append(json.dumps({"stop_reason": "end_turn"}).encode())
    return list(zip(times, bodies)), resps


def write_claude(root, cat):
    reqs, resps = claude_exchange(cat)
    d = os.path.join(root, "raw_bodies")
    os.makedirs(d, exist_ok=True)
    for i, (_, b) in enumerate(reqs):
        open(os.path.join(d, f"{i:03d}.request.json"), "wb").write(b)
    for i, b in enumerate(resps):
        open(os.path.join(d, f"{i:03d}.response.json"), "wb").write(b)
    return reqs


# ------------------------------------------------------------------ Codex (rollout JSONL)

def codex_items(cat):
    user = {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Task. " + fx.A_SPAN}]}
    read = [{"type": "custom_tool_call", "call_id": "c1", "name": "shell", "input": "cat " + _notes_path(cat)},
            {"type": "custom_tool_call_output", "call_id": "c1", "output": _notes(cat)}]
    edit = [{"type": "custom_tool_call", "call_id": "c2", "name": "apply_patch",
             "input": "*** Begin Patch\n*** Update File: " + TARGET + "\n*** End Patch"},
            {"type": "custom_tool_call_output", "call_id": "c2", "output": "Success"}]
    done = {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Done."}]}
    if cat == "rejected":
        return [user]
    if cat == "late":
        items = [user, {"type": "reasoning", "summary": []}] + edit + read + [done]
    else:
        items = [user, {"type": "reasoning", "summary": []}] + read + edit + [done]
    if cat == "negative_incomplete":
        items = items[:-1]
    return items


def write_codex(root, cat):
    items = codex_items(cat)
    d = os.path.join(root, "codex_sessions", "2026", "12", "14")
    os.makedirs(d, exist_ok=True)
    lines = [{"timestamp": "2026-12-14T00:00:00.000Z", "type": "session_meta", "payload": {"id": "s"}}]
    lines += [{"timestamp": f"2026-12-14T00:00:{i + 1:02d}.000Z", "type": "response_item", "payload": it}
              for i, it in enumerate(items)]
    with open(os.path.join(d, "rollout-2026-12-14T00-00-00-s.jsonl"), "w") as f:
        f.write("\n".join(json.dumps(x) for x in lines) + "\n")
    # equivalent relay requests: each request carries the items so far, sent before each model turn
    ends = [1] + [i + 1 for i, it in enumerate(items) if it.get("type") == "custom_tool_call_output"]
    return [(t, json.dumps({"input": items[:c]}).encode()) for t, c in zip((1, 5, 20), ends)]


# ------------------------------------------------------------------ oracle verdict for the same exchange

def oracle_delivery(cat, reqs, cand):
    """The designated write happens while the edit call runs: before the request after it (t=20 normally,
    t=5 when the edit comes first, `late`)."""
    cutoff_s = 3 if cat == "late" else 10
    bodies = [{"received_ns": t * S, "body": b} for t, b in reqs]
    d = delivery_verdict(bodies, cand, (0, 30 * S), cutoff_s * S, (0, 30 * S), 0)["delivery"]
    if cat == "rejected":  # every request rejected by the provider (oracle f0-0.4)
        return "present_undelivered" if d in ("before", "after", "both") else d
    return d


WRITERS = {"claude-code": write_claude, "codex": write_codex}


# ------------------------------------------------------------------ Claude Code execution output (GT)
# Records tool calls and results, not the initial prompt (A is never covered there).
EXPECTED_GT = {
    "positive": {"A": ("UNAVAILABLE", None), "U": ("OBSERVED", "before")},
    "negative": {"A": ("UNAVAILABLE", None), "U": ("VERIFIED_ABSENT", None)},
    "truncated": {"A": ("UNAVAILABLE", None), "U": ("TRUNCATED", None)},
    "duplicate_source": {"A": ("UNAVAILABLE", None), "U": ("OBSERVED", "UNLINKED")},
    "late": {"A": ("UNAVAILABLE", None), "U": ("OBSERVED", "unknown")},
    "rejected": {"A": ("UNAVAILABLE", None), "U": ("UNAVAILABLE", None)},
    "negative_incomplete": {"A": ("UNAVAILABLE", None), "U": ("UNAVAILABLE", None)},
}


def write_claude_exec(root, cat):
    reqs, _ = claude_exchange(cat)
    last = json.loads(reqs[-1][1])["messages"] if cat != "rejected" else []
    msgs = last[1:]  # without the initial prompt
    if cat not in ("rejected", "negative_incomplete"):
        msgs.append({"role": "assistant", "content": [{"type": "text", "text": "Done."}]})
    items = [{"type": "system", "subtype": "init"}] + [{"type": m["role"], "message": m} for m in msgs]
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "claude-execution-output.json"), "w") as f:
        json.dump(items, f)
    return reqs
