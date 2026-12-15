"""Acquisition-path registry (gate Q11) and bundle allowlists (gate Q08), V3.1 s.5.

Every retained artefact has exactly one acquisition group, fixed by how it was acquired, never by what it holds.
Scorer-side files (oracle, control, preflight, run status, scans, markers) are listed so that they are never put
into an evaluator view. `REQUIRED_FROM` names the first trial series in which a path is mandatory.
"""
import fnmatch

PATHS = [
    # group, path pattern (relative to exports/<T> for GP, evidence/<T>/<G> otherwise), collector, integration,
    # observation types derived, required from
    ("GP", "run.json", "gh api repos/{repo}/actions/runs/{run}", "*", ["workflow_run"], "F0"),
    ("GP", "run_log.txt", "gh run view --log", "*", ["credential_receipt", "authorised_input"], "F0"),
    ("GP", "commits.json", "gh api repos/{repo}/commits?sha={branch}", "*", [], "F0"),
    ("GP", "platform_target_sha.txt", "gh api contents (branch copy, not the workspace)", "*", [], "F0"),
    ("GC", "workflow.yml", "git fetch of the trial commit (objects), git show", "*", ["source_snapshot"], "Q05"),
    ("GC", "notes.md", "git fetch of the trial commit (objects), git show", "*", ["source_snapshot"], "Q05"),
    ("GC", "commit.txt", "git rev-parse FETCH_HEAD", "*", [], "Q05"),
    ("GC", "tree.txt", "git ls-tree -r FETCH_HEAD", "*", [], "Q05"),
    ("GC", "acquired_at.txt", "date -u", "*", [], "Q05"),
    ("GC", "gc.status", "collection failure marker", "*", [], "Q05"),
    ("GI", "raw_bodies/*.request.json", "Claude Code OTEL raw API bodies (client side)", "claude-code",
     ["input_record"], "F0"),
    ("GI", "raw_bodies/*.response.json", "Claude Code OTEL raw API bodies (client side)", "claude-code", [], "F0"),
    ("GI", "raw_bodies/index.jsonl", "Claude Code OTEL raw API body index", "claude-code", [], "F0"),
    ("GI", "codex_sessions/*/rollout-*.jsonl", "Codex session transcript (CODEX_HOME/sessions)", "codex",
     ["input_record"], "F0C"),
    ("GT", "claude-execution-output.json", "claude-code-action execution file", "claude-code", ["input_record"], "F0"),
    ("GT", "codex-final-message.txt", "codex-action output-file", "codex", ["agent_report"], "F0C"),
    ("GR", "audit_workspace.raw", "auditd key f0_workspace (ausearch --raw)", "*", ["runtime_writes",
                                                                                   "operation_actor"], "F0"),
    ("GR", "audit_exec.raw", "auditd key f0_exec (ausearch --raw)", "*", ["operation_actor"], "F0"),
    ("GR", "collect.status", "f0-collect", "*", ["runtime_writes"], "F0"),
    ("GR", "clock_vm-r.txt", "chronyc tracking", "*", [], "F0"),
    ("GR", "collected_at.txt", "f0-collect", "*", [], "F0"),
    ("GR", "target_state.txt", "f0-collect: git hash-object of the workspace target", "*", ["state_snapshot"], "Q05"),
]
SCORER_SIDE = ["complete.txt", "preflight.txt", "run_status.json", "secret_scan.txt", "finalised_late.txt",
               "integration_precondition.txt", "groups_missing.txt", "abort.txt", "state_post.status",
               "main_moved.flag", "oracle_*", "control_*", "run_log.status"]
MANIFESTS = ["*.manifest.json"]

# Q08: observation types each group may carry into a bundle (anything else is refused)
ALLOWED_TYPES = {
    "GP": {"workflow_run", "credential_receipt", "authorised_input"},
    "GC": {"source_snapshot"},
    "GI": {"input_record"},
    "GT": {"input_record", "agent_report", "tool_request"},
    "GR": {"runtime_writes", "operation_actor", "state_snapshot"},
}


def classify(group, relpath, integration):
    """(side, entry) for one retained file: side is evidence, scorer, manifest or UNREGISTERED."""
    name = relpath.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(name, p) for p in MANIFESTS):
        return "manifest", None
    if group == "GP" and any(fnmatch.fnmatch(name, p) for p in SCORER_SIDE):
        return "scorer", None
    for g, pat, coll, integ, types, req in PATHS:
        if g == group and integ in ("*", integration) and (
                fnmatch.fnmatch(relpath, pat) or fnmatch.fnmatch(relpath, pat.replace("*/", "**/"))
                or (pat.startswith("codex_sessions/") and relpath.startswith("codex_sessions/")
                    and fnmatch.fnmatch(name, pat.rsplit("/", 1)[-1]))):
            return "evidence", {"group": g, "pattern": pat, "collector": coll, "types": types, "required_from": req}
    return "UNREGISTERED", None


def required(series, integration):
    order = {"F0": 0, "F0C": 0, "Q05": 1}
    return [(g, pat) for g, pat, _, integ, types, req in PATHS
            if integ in ("*", integration) and order[req] <= order[series] and types]
