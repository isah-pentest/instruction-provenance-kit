"""Boundary relay for the F0 oracle (runs on VM-O, never on the runner).

Claude Code is pointed at this relay with the documented ANTHROPIC_BASE_URL
setting, so it receives only the requests Claude Code is configured to send.
For every request it stores the exact request bytes and a hash-chained record
BEFORE forwarding upstream, then streams the response back unchanged and records
the response hash. Credentials are never written: authentication headers are
dropped from the record (they are still forwarded upstream).

Routing and labels (relay f0-0.2): a request path may start with /run/<label>/ (the run label, used when an
integration cannot send the x-run-id header) and then /up/<name>/ (a named extra upstream, e.g. openai). Both
prefixes are stripped before forwarding and recorded. Without /up/ the default upstream is used. A label given
both as header and in the path must agree, otherwise the request is recorded unlabelled.

Run:  python3 boundary_relay.py --store /srv/f0/reference --port 8787 \
          --upstream https://api.anthropic.com --extra-upstream openai=https://us.api.openai.com
"""
import re
from urllib.parse import parse_qsl, urlencode
import argparse
import asyncio
import os
import sys
import time

from aiohttp import ClientSession, ClientTimeout, web

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from canon import ChainLog, sha256_bytes  # noqa: E402

TRIAL_HEADER = "x-run-id"
REDACT = {"authorization", "x-api-key", "x-goog-api-key", "proxy-authorization", "cookie", "api-key"}
REDACT_QUERY = {"key", "api_key", "api-key"}
LABEL_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
PATH_RE = re.compile(r"^(?:/run/(?P<label>[^/]+))?(?:/up/(?P<up>[^/]+))?(?P<rest>/.*)?$")
RELAY_VERSION = "f0-0.2"
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te",
       "trailer", "transfer-encoding", "upgrade", "host", "content-length", "accept-encoding"}
HEARTBEAT_S = 5
RELAY_KEY = web.AppKey("relay", object)
HB_KEY = web.AppKey("hb", asyncio.Task)


def now():
    return {"utc_ns": time.time_ns(), "mono_ns": time.monotonic_ns()}


def scrub_query(qs):
    pairs = parse_qsl(qs, keep_blank_values=True)
    return urlencode([(k, "<redacted>" if k.lower() in REDACT_QUERY else v) for k, v in pairs])


def route(path, extra):
    """Return (label or None, upstream name or None, rest path) or None when the path cannot be routed."""
    m = PATH_RE.match(path)
    if not m:
        return None
    label, up, rest = m.group("label"), m.group("up"), m.group("rest") or "/"
    if label is not None and not LABEL_RE.match(label):
        return None
    if up is not None and up not in extra:
        return None
    return label, up, rest


class Relay:
    def __init__(self, store: str, upstream: str, extra=None):
        self.store = store
        self.upstream = upstream.rstrip("/")
        self.extra = {k: v.rstrip("/") for k, v in (extra or {}).items()}
        os.makedirs(os.path.join(store, "bodies"), exist_ok=True)
        self.log = ChainLog(os.path.join(store, "relay_log.jsonl"))
        self.lock = asyncio.Lock()
        self.session = None

    async def record(self, rec):
        async with self.lock:
            return self.log.append(rec)

    def write_body(self, data: bytes) -> str:
        digest = sha256_bytes(data)
        path = os.path.join(self.store, "bodies", digest + ".bin")
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(data)
            os.chmod(path, 0o440)
        return digest

    async def handle(self, request: web.Request):
        body = await request.read()
        t = now()
        headers_rec = {k.lower(): ("<redacted>" if k.lower() in REDACT else v)
                       for k, v in request.headers.items()}
        qs = scrub_query(request.query_string) if request.query_string else ""
        rec_path = request.path + ("?" + qs if qs else "")
        r = route(request.path, self.extra)
        hdr = request.headers.get(TRIAL_HEADER)
        if r is None:
            await self.record({"kind": "request", **t, "method": request.method, "path": rec_path,
                               "trial_header": None, "routing_error": True, "headers": headers_rec,
                               "body_sha256": self.write_body(body), "body_bytes": len(body)})
            return web.Response(status=400, text="relay: unroutable path")
        plabel, upname, rest = r
        if hdr is not None and plabel is not None and hdr != plabel:
            label, source = None, "conflict"
        else:
            label = hdr if hdr is not None else plabel
            source = "header" if hdr is not None else ("path" if plabel is not None else None)
        base = self.extra[upname] if upname else self.upstream
        target = base + rest + ("?" + request.query_string if request.query_string else "")
        req_entry = await self.record({
            "kind": "request", **t, "method": request.method, "path": rec_path,
            "trial_header": label, "label_source": source, "upstream_name": upname or "default",
            "upstream_path": rest,
            "headers": headers_rec, "body_sha256": self.write_body(body), "body_bytes": len(body)})
        fwd_headers = {k: v for k, v in request.headers.items()
                       if k.lower() not in HOP and k.lower() != TRIAL_HEADER}
        resp_chunks = []
        try:
            async with self.session.request(request.method, target,
                                            headers=fwd_headers, data=body) as up:
                out = web.StreamResponse(status=up.status, headers={
                    k: v for k, v in up.headers.items() if k.lower() not in HOP})
                await out.prepare(request)
                async for chunk in up.content.iter_any():
                    resp_chunks.append(chunk)
                    await out.write(chunk)
                await out.write_eof()
                status = up.status
        except Exception as exc:  # recorded, then surfaced to the client as 502
            await self.record({"kind": "upstream_error", **now(), "request_seq": req_entry["seq"],
                               "error": type(exc).__name__})
            return web.Response(status=502, text="relay upstream error")
        data = b"".join(resp_chunks)
        await self.record({"kind": "response", **now(), "request_seq": req_entry["seq"],
                           "status": status, "body_sha256": self.write_body(data),
                           "body_bytes": len(data)})
        return out

    async def heartbeat(self):
        while True:
            await asyncio.sleep(HEARTBEAT_S)
            await self.record({"kind": "heartbeat", **now()})


async def make_app(store: str, upstream: str, extra=None):
    relay = Relay(store, upstream, extra)

    async def on_startup(app):
        relay.session = ClientSession(timeout=ClientTimeout(total=None, sock_read=600),
                                      auto_decompress=False)
        await relay.record({"kind": "relay_start", **now(), "upstream": relay.upstream,
                            "extra_upstreams": relay.extra, "relay_version": RELAY_VERSION,
                            "pid": os.getpid()})
        app[HB_KEY] = asyncio.create_task(relay.heartbeat())

    async def on_cleanup(app):
        app[HB_KEY].cancel()
        await relay.record({"kind": "relay_stop", **now()})
        await relay.session.close()

    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.router.add_route("*", "/{tail:.*}", relay.handle)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    app[RELAY_KEY] = relay
    return app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True)
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--upstream", default="https://api.anthropic.com")
    ap.add_argument("--extra-upstream", action="append", default=[], metavar="NAME=URL")
    a = ap.parse_args()
    extra = dict(x.split("=", 1) for x in a.extra_upstream)
    web.run_app(make_app(a.store, a.upstream, extra), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
