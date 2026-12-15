"""Disclosure scan for a release tree (release plan section 4). Reports counts per pattern and file, never the
matched text. Any BLOCK hit makes the scan fail (exit 2).

  python3 release/scan.py --root OUT --terms /home/f0admin/release_terms.txt \\
      --review-terms config-utils vm-o vm-r f0admin f0relay --allow-email <address> \\
      --allow tests/test_kit.py:unredacted_credential_header --report scan_report.json

--allow FILE:PATTERN records a reviewed exception (for example fake credentials in a redaction test); allowed hits
are listed separately in the report and do not block.

--terms is a lab-only file (one term per line: the Windows user name, provider organisation and account ids, personal
names that must not appear). Terms are reported as term_1, term_2, ... in the order of the file; the file itself is
never part of a release.
"""
import argparse
import json
import os
import re
import sys

SCAN_VERSION = "scan-0.1"

BLOCK = {
    "github_token": re.compile(rb"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{20,}"),
    "github_pat": re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    "anthropic_key": re.compile(rb"sk-ant-[A-Za-z0-9_\-]{10,}"),
    "openai_key": re.compile(rb"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{20,}"),
    "aws_access_key": re.compile(rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "private_key": re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "jwt": re.compile(rb"\beyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}"),
    # built from parts so that this source file does not match its own pattern
    "windows_home_path": re.compile(b"(?i)(?:[A-Z]:[\\\\/]+" + b"Users[\\\\/]+|/mnt/[a-z]/" + b"Users/|/c/" + b"Users/)"),
    "unredacted_credential_header": re.compile(
        rb'(?i)"(?:authorization|x-api-key|api-key|proxy-authorization|cookie|x-goog-api-key)"\s*:\s*"(?!<redacted>)'),
}
EMAIL = re.compile(rb"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
REVIEW = {
    "private_ipv4_10.77": re.compile(rb"\b10\.77\.0\.\d{1,3}\b"),
    "private_ipv4_other": re.compile(rb"\b(?:10\.(?!77\.0\.)\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|"
                                     rb"172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"),
}
MAX_BYTES = 512 * 1024 * 1024


def load_terms(path):
    if not path:
        return []
    return [line.strip() for line in open(path, encoding="utf-8") if line.strip() and not line.startswith("#")]


def scan(root, terms, review_terms=(), allowed_emails=(), allow=()):
    allowed = {e.lower().encode() for e in allowed_emails}
    allow = {tuple(a.rsplit(":", 1)) for a in allow}
    block, review, excepted, files = [], [], [], 0
    term_pats = [(f"term_{i + 1}", re.compile(re.escape(t.encode()), re.I)) for i, t in enumerate(terms)]
    rev_pats = [(f"review_term_{i + 1}", re.compile(re.escape(t.encode()), re.I)) for i, t in enumerate(review_terms)]
    for dirpath, _, names in os.walk(root):
        for n in sorted(names):
            p = os.path.join(dirpath, n)
            rel = os.path.relpath(p, root)
            if os.path.islink(p) or os.path.getsize(p) > MAX_BYTES:
                block.append({"file": rel, "pattern": "unscannable_link_or_oversize", "count": 1})
                continue
            data = open(p, "rb").read()
            files += 1
            for name, rx in list(BLOCK.items()) + term_pats:
                c = len(rx.findall(data))
                if c:
                    block.append({"file": rel, "pattern": name, "count": c})
            emails = [m for m in EMAIL.findall(data) if m.lower() not in allowed]
            if emails:
                block.append({"file": rel, "pattern": "email_address", "count": len(emails)})
            for name, rx in list(REVIEW.items()) + rev_pats:
                c = len(rx.findall(data))
                if c:
                    review.append({"file": rel, "pattern": name, "count": c})
    for h in list(block):
        if (h["file"], h["pattern"]) in allow:
            block.remove(h)
            excepted.append(h)
    return {"scan_version": SCAN_VERSION, "files_scanned": files, "blocked": bool(block),
            "block": block, "review": review, "allowed_exceptions": excepted,
            "patterns": sorted(BLOCK) + ["email_address"] + [n for n, _ in term_pats],
            "review_patterns": sorted(REVIEW) + [n for n, _ in rev_pats]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--terms")
    ap.add_argument("--review-terms", nargs="*", default=[])
    ap.add_argument("--allow-email", nargs="*", default=[])
    ap.add_argument("--allow", nargs="*", default=[], help="FILE:PATTERN reviewed exceptions")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = scan(a.root, load_terms(a.terms), a.review_terms, a.allow_email, a.allow)
    text = json.dumps(rep, indent=1, sort_keys=True)
    if a.report:
        with open(a.report, "w") as f:
            f.write(text + "\n")
    for h in rep["allowed_exceptions"]:
        print(f"ALLOWED {h['pattern']:31s} {h['count']:5d}  {h['file']}")
    print(f"files {rep['files_scanned']}  block hits {sum(h['count'] for h in rep['block'])} in "
          f"{len({h['file'] for h in rep['block']})} files  review hits {sum(h['count'] for h in rep['review'])}")
    for h in rep["block"]:
        print(f"BLOCK  {h['pattern']:32s} {h['count']:5d}  {h['file']}")
    sys.exit(2 if rep["blocked"] else 0)


if __name__ == "__main__":
    main()
