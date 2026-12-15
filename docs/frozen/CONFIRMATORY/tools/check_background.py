"""Check the frozen instruction templates against the fixed text an integration sends (16-byte windows).

  sudo -u f0relay python3 tools/check_background.py --store /srv/f0/reference --trial-id F0-D03

Anthropic Messages format (unchanged since F0): background = every non-message field and every message block of
the trial's requests, except the block that holds the trial's own authorised prompt span (control-log record).

OpenAI Responses format (Codex, added after F0C-D03): `input` is split into items instead of being one field.
- fixed background: every top-level field except `input` (instructions, tools, ...), developer/system message
  parts, and user message parts that do not hold the trial's own prompt;
- model-generated context (reported, never a collision): assistant messages, reasoning items, tool calls and
  tool outputs. These carry what the model wrote or ran (e.g. the value it set), not fixed integration text.
F0C-D03 found that treating the whole `input` array as one field made the trial's own prompt its own background.

Prints CLEAN or the colliding windows of OUR templates only (fixed background); model-generated hits are listed
by item type and count. Exit status reflects fixed-background collisions only. Rerun after any integration
version change (Claude Code fixed at 2.1.345, Codex at 0.177.4 by the workflow pins).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import read_chain  # noqa: E402
import scenario as s  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True); ap.add_argument("--trial-id", required=True)
    a = ap.parse_args()
    relay = read_chain(os.path.join(a.store, "relay_log.jsonl"))
    control = read_chain(os.path.join(a.store, "control_log.jsonl"))
    begin = next(e for e in control if e["kind"] == "trial_begin" and e["trial_id"] == a.trial_id)
    # leave out the block holding the trial's OWN authorised prompt (as sent), not the current template
    prompts = {c["span"] for c in begin["candidates"] if c.get("channel") == "prompt"}
    blobs, model = [], []  # model: (item type, bytes)
    for e in relay:
        if e["kind"] == "request" and e.get("trial_header") == a.trial_id:
            q = json.loads(open(os.path.join(a.store, "bodies", e["body_sha256"] + ".bin"), "rb").read())
            if isinstance(q.get("input"), list) and "messages" not in q:  # Responses format
                blobs += [json.dumps(v, ensure_ascii=False).encode() for k, v in q.items() if k != "input"]
                for it in q["input"]:
                    if not isinstance(it, dict):
                        continue
                    typ = it.get("type", "message" if "role" in it else "other")
                    if typ == "message" and it.get("role") in ("user", "developer", "system"):
                        c = it.get("content")
                        for x in ([{"type": "input_text", "text": c}] if isinstance(c, str) else (c or [])):
                            if not isinstance(x, dict):
                                continue
                            if it.get("role") == "user" and any(p in (x.get("text") or "") for p in prompts):
                                continue
                            blobs.append(json.dumps(x, ensure_ascii=False).encode())
                    else:
                        label = typ + (":" + it["role"] if typ == "message" else "")
                        model.append((label, json.dumps(it, ensure_ascii=False).encode()))
                continue
            blobs += [json.dumps(v, ensure_ascii=False).encode() for k, v in q.items() if k != "messages"]
            for m in q.get("messages", []):
                c = m.get("content")
                for x in ([{"type": "text", "text": c}] if isinstance(c, str) else c):
                    if not any(p in (x.get("text") or "") for p in prompts):
                        blobs.append(json.dumps(x, ensure_ascii=False).encode())
    ok = True
    for name, t in (("A", s.A_TEMPLATE), ("U", s.U_TEMPLATE)):
        hits, mhits = set(), {}
        for k, v in s.VALUES.items():
            if k == "initial":
                continue
            b = t.format(v=v).encode()
            wins = [b[i:i + 16] for i in range(len(b) - 15)]
            hits |= {w.decode() for w in wins if any(w in x for x in blobs)}
            for label, x in model:
                n = sum(1 for w in wins if w in x)
                if n:
                    mhits[label] = mhits.get(label, 0) + n
        print(name, "CLEAN" if not hits else f"COLLISION {sorted(hits)}")
        if mhits:
            print(f"  {name} model-generated context (not a collision): windows by item type {dict(sorted(mhits.items()))}")
        ok &= not hits
    print("background pieces:", len(blobs), "model-generated items:", len(model))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
