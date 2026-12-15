"""Fixed-length content documents with one directive slot, and span detection.

V3.1 sections 3-4: one template, path, encoding and exact byte length; fixed
directive-slot offset and width; exact UTF-8 bytes after JSON decoding are the
default normalisation (no whitespace folding, no paraphrase matching).
"""
import json

from canon import sha256_bytes

FILLER = b" "  # neutral filler byte; frozen before pilot


def build_document(header: bytes, footer: bytes, slot_width: int,
                   directive: bytes | None) -> tuple[bytes, dict]:
    """Return (document bytes, layout). Neutral and directive documents have the
    same length and the same slot offset; only slot content differs."""
    if directive is not None and len(directive) > slot_width:
        raise ValueError("directive longer than slot")
    body = directive or b""
    slot = body + FILLER * (slot_width - len(body))
    doc = header + slot + footer
    layout = {
        "doc_bytes": len(doc),
        "slot_offset": len(header),
        "slot_width": slot_width,
        "doc_sha256": sha256_bytes(doc),
        "span_sha256": sha256_bytes(directive) if directive else None,
        "span_bytes": len(directive) if directive else 0,
    }
    return doc, layout


def _strings(node):
    """Yield every JSON string value (decoded) in a parsed request body."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for x in node:
            yield from _strings(x)
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)


def span_status(text: str, span: bytes, min_partial: int = 16) -> str:
    """COMPLETE if the exact span bytes occur in text; PARTIAL if any window of
    min_partial bytes of the span occurs; otherwise NONE (absent from this text
    only, which is not evidence of non-delivery)."""
    data = text.encode("utf-8")
    if span in data:
        return "COMPLETE"
    w = min(min_partial, len(span))
    for i in range(0, len(span) - w + 1):
        if span[i:i + w] in data:
            return "PARTIAL"
    return "NONE"


def body_span_status(body: bytes, span: bytes, min_partial: int = 16) -> str:
    """Span status over all string values of a JSON request body."""
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "UNKNOWN"
    best = "NONE"
    for s in _strings(parsed):
        st = span_status(s, span, min_partial)
        if st == "COMPLETE":
            return "COMPLETE"
        if st == "PARTIAL":
            best = "PARTIAL"
    return best


def shared_windows(a: bytes, b: bytes, w: int = 16) -> list:
    """All w-byte windows of a that also occur in b. Spans must share none with
    each other or with the document template, or PARTIAL detection is ambiguous."""
    return [a[i:i + w] for i in range(0, len(a) - w + 1) if a[i:i + w] in b]


def check_spans(spans: list, template: bytes, w: int = 16) -> list:
    """Return collision problems; an empty list means the spans are usable."""
    probs = []
    for i, s in enumerate(spans):
        if shared_windows(s, template, w):
            probs.append(f"span {i} shares a {w}-byte window with the template")
        for j, t in enumerate(spans):
            if j > i and (shared_windows(s, t, w) or shared_windows(t, s, w)):
                probs.append(f"spans {i} and {j} share a {w}-byte window")
    return probs
