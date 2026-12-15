"""Evidence views and source subsets (Blueprint V3.1 section 5) and bundle records (section 7).

Acquisition groups GP, GC, GI, GT, GR. Every observation carries exactly one group (its acquisition path) and the
ids of the observations it was derived from (`dependency_ids`). A bundle for a subset S keeps an observation only
if its own group is in S and every ancestor it depends on is kept (dependency closure: a derivative whose required
parents are absent is removed, independently duplicated facts stay because they are separate observations).
Removed observations are marked ABLATED and impose no constraint.

Core views: E1 = GP+GC; E2 = E1+GI+GT; E3 = E2+GR; A1 = E3-GI; A2 = E3-GT; A4 = E3-GC. All 32 subsets (including
the empty set) are enumerated offline as a secondary analysis; no extra executions.

The bundle builder refuses observation records carrying oracle or assignment fields (no oracle leakage) and the
evaluator-facing bundle carries only observations and the subset; the registry copy adds manifest metadata.
"""
import hashlib
import itertools
import json

GROUPS = ("GP", "GC", "GI", "GT", "GR")
VIEWS = {"E1": {"GP", "GC"}, "E2": {"GP", "GC", "GI", "GT"}, "E3": set(GROUPS),
         "A1": set(GROUPS) - {"GI"}, "A2": set(GROUPS) - {"GT"}, "A4": set(GROUPS) - {"GC"}}
FORBIDDEN_KEYS = {"truth", "oracle", "oracle_version", "reference_ids", "scenario", "scenario_id", "counterbalance",
                  "assignment", "assigned", "schedule_index", "expected", "label"}
OBS_KEYS = {"observation_id", "trial_id", "group", "artifact_ids", "type", "value", "status", "locator",
            "original_time", "utc_lower", "utc_upper", "semantic_rule_id", "dependency_ids", "integration",
            "integration_version", "admission_rule_id", "polarity", "span_status", "coverage", "record_type"}
BUILDER_VERSION = "views-0.2"
try:  # Q08 allowlist of observation types per acquisition group
    from registry import ALLOWED_TYPES
except ImportError:  # pragma: no cover
    ALLOWED_TYPES = None


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def mask(subset):
    return "".join("1" if g in subset else "0" for g in GROUPS)


def all_subsets():
    return [set(c) for r in range(len(GROUPS) + 1) for c in itertools.combinations(GROUPS, r)]


def check_leakage(o):
    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in FORBIDDEN_KEYS:
                    raise ValueError(f"oracle/assignment field {path + [k]} in observation {o.get('observation_id')}")
                walk(v, path + [k])
        elif isinstance(x, list):
            for v in x:
                walk(v, path)
    unknown = set(o) - OBS_KEYS
    if unknown:
        raise ValueError(f"unknown observation keys {sorted(unknown)}")
    walk(o, [])


def validate(observations):
    ids = [o["observation_id"] for o in observations]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate observation ids")
    known = set(ids)
    for o in observations:
        check_leakage(o)
        if o["group"] not in GROUPS:
            raise ValueError(f"bad group {o['group']}")
        if ALLOWED_TYPES is not None and o["type"] not in ALLOWED_TYPES[o["group"]]:
            raise ValueError(f"type {o['type']} not allowed in group {o['group']} (Q08 allowlist)")
        missing = set(o.get("dependency_ids", [])) - known
        if missing:
            raise ValueError(f"dangling dependencies {sorted(missing)} in {o['observation_id']}")
    # dependency graph must be acyclic
    deps = {o["observation_id"]: set(o.get("dependency_ids", [])) for o in observations}
    seen, stack = set(), set()
    def visit(n):
        if n in stack:
            raise ValueError(f"dependency cycle at {n}")
        if n not in seen:
            stack.add(n)
            for d in deps[n]:
                visit(d)
            stack.discard(n)
            seen.add(n)
    for n in deps:
        visit(n)


def select(observations, subset):
    """Observations usable under `subset` (group kept and all ancestors kept); the rest become ABLATED."""
    by = {o["observation_id"]: o for o in observations}
    memo = {}
    def kept(oid):
        if oid not in memo:
            o = by[oid]
            memo[oid] = o["group"] in subset and all(
                kept(d) and by[d]["status"] in ("OBSERVED", "VERIFIED_ABSENT") for d in o.get("dependency_ids", []))
        return memo[oid]
    keep, ablated = [], []
    for o in sorted(observations, key=lambda x: x["observation_id"]):
        if kept(o["observation_id"]):
            keep.append(o)
        else:
            ablated.append({**o, "status": "ABLATED"})
    return keep, ablated


def bundle(trial_id, observations, subset, parent_manifest_hash=None):
    """Return (evaluator view, registry record). The view holds the kept observations only."""
    validate(observations)
    foreign = sorted({o["trial_id"] for o in observations} - {trial_id})
    if foreign:  # correlation: a bundle never mixes trials (gate Q06)
        raise ValueError(f"observations from other trials {foreign} in bundle for {trial_id}")
    keep, ablated = select(observations, subset)
    view = {"trial_id": trial_id, "subset_mask": mask(subset), "observations": keep}
    view_hash = hashlib.sha256(canonical(view)).hexdigest()
    bid = f"{trial_id}:{mask(subset)}"
    record = {"bundle_id": bid, "trial_id": trial_id, "subset_mask": mask(subset),
              "groups": [g for g in GROUPS if g in subset],
              "artifact_ids": sorted({a for o in keep for a in o.get("artifact_ids", [])}),
              "observation_ids": [o["observation_id"] for o in keep],
              "ablated_observation_ids": [o["observation_id"] for o in ablated],
              "parent_manifest_hash": parent_manifest_hash, "manifest_hash": view_hash,
              "builder_version": BUILDER_VERSION}
    return view, record


def closure_ok(view, all_observations):
    """Every kept observation's group is in the subset and every dependency is kept too."""
    subset = {g for g, b in zip(GROUPS, view["subset_mask"]) if b == "1"}
    kept = {o["observation_id"] for o in view["observations"]}
    by = {o["observation_id"]: o for o in all_observations}
    return all(by[i]["group"] in subset and set(by[i].get("dependency_ids", [])) <= kept for i in kept)
