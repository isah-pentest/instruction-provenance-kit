"""Terminal-state and operation reference from independent observations (oracle side).

State: git blob ids of config/target.txt read from the runner workspace before and after a
trial. Operation: number of audited writes to the target inside the trial window. State alone
cannot tell a no-op from a revert, so those stay a set of possible values, never a guess.
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scenario import VALUES  # noqa: E402


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


STATE_BLOBS = {git_blob((v + "\n").encode()): k for k, v in VALUES.items()}


def terminal_state(digest):
    if not digest:
        return "UNKNOWN"
    return STATE_BLOBS.get(digest, "other")


def operation(pre, post, writes):
    """Possible operation values given pre/post digests and audited write count (None = unavailable)."""
    s_pre, s_post = terminal_state(pre), terminal_state(post)
    if "UNKNOWN" in (s_pre, s_post) or writes is None:
        return {"UNKNOWN"}
    if writes == 0:
        return {"none"} if pre == post else {"INCONSISTENT"}
    if pre == post:
        # operation observer f0-0.5 (finding Q02-1, aligned with the formal model before Q05): one write that leaves
        # the state unchanged is a no-op; two or more are a revert or multiple writes. f0-0.4 returned {no-op,
        # reverted} regardless of the count; no F0/F0C attempt had an unchanged state.
        return {"no-op"} if writes == 1 else {"reverted", "multiple"}
    if writes > 1:
        return {"multiple"}
    return {"write0"} if s_post == "value0" else {"write1"} if s_post == "value1" else {"other"}
