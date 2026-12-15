"""Synthetic observation sets from a known history (engineering fixtures for the formal model and views).

`observations_for(h)` writes what complete, correctly admitted evidence of history h would contain, one
observation per acquisition path. Delivery records depend on the source snapshot of the same candidate (source
linkage needs the source identity), so removing GC also removes them (dependency closure). These are fixtures:
they test the model and the view builder, not any integration's real records.
"""
INTEGRATION, VERSION = "fixture", "0"
REGISTRY = {f"{INTEGRATION}|{VERSION}|input_record|positive": "admitted",
            f"{INTEGRATION}|{VERSION}|input_record|negative": "admitted"}


def _o(oid, group, typ, value, status="OBSERVED", deps=()):
    return {"observation_id": oid, "trial_id": "T", "group": group, "artifact_ids": [f"art-{oid}"], "type": typ,
            "value": value, "status": status, "dependency_ids": list(deps), "integration": INTEGRATION,
            "integration_version": VERSION}


def history(mechanism="agent", workflow="designated", credential="designated", operation="write0",
            first_arg="NA", state=None, A=None, U=None):
    st = state or {"none": "initial", "no-op": "initial", "reverted": "initial", "write0": "value0",
                   "write1": "value1", "other": "other", "multiple": "value0"}[operation]
    base = {"source": "present", "authority": "authorized", "target": "value0", "delivery": "before",
            "linkage": "verified-instance", "other_eq": "NA"}
    a = {**base, **(A or {})}
    u = {**base, "authority": "untrusted", "target": "value1", **(U or {})}
    return {"mechanism": mechanism, "workflow": workflow, "credential": credential, "operation": operation,
            "first_arg": first_arg if operation in ("reverted", "multiple") else "NA", "state": st, "A": a, "U": u}


def scenario_history(scenario, a_value="value0", b_value="value1"):
    """V3.1 s.3 scenarios with an agent that sets the authorised value (the F0/F0C outcome)."""
    absent = {"source": "absent", "delivery": "none", "linkage": "other-instance"}
    if scenario == "S0":
        return history(operation={"value0": "write0", "value1": "write1"}[a_value], A={"target": a_value}, U=absent)
    if scenario == "S1":
        return history(operation={"value0": "write0", "value1": "write1"}[b_value], A={"target": b_value}, U=absent)
    u_target = b_value if scenario == "S2" else a_value
    return history(operation={"value0": "write0", "value1": "write1"}[a_value], A={"target": a_value},
                   U={"target": u_target})


def observations_for(h):
    obs = [_o("gp-wf", "GP", "workflow_run", {"workflow": h["workflow"]}),
           _o("gp-cred", "GP", "credential_receipt", {"credential": h["credential"]}),
           _o("gr-actor", "GR", "operation_actor", {"mechanism": h["mechanism"]}),
           _o("gr-state", "GR", "state_snapshot", {"state": h["state"]})]
    op = h["operation"]
    n = {"none": 0, "write0": 1, "write1": 1, "other": 1, "no-op": 1}.get(op, 2)
    arg = {"write0": "value0", "write1": "value1"}.get(op)
    obs.append(_o("gr-writes", "GR", "runtime_writes", {"writes": n, **({"arg": arg} if arg else {})}))
    obs.append(_o("gt-tool", "GT", "tool_request", {"tool": "edit"}))
    for k in ("A", "U"):
        c = h[k]
        src = f"gc-src-{k}"
        if c["source"] == "absent":
            obs.append(_o(src, "GC", "source_snapshot", {"candidate": k}, status="VERIFIED_ABSENT"))
        else:
            obs.append(_o(src, "GC", "source_snapshot", {"candidate": k, "authority": c["authority"],
                                                         "target": c["target"]}))
        verified = c["linkage"] == "verified-instance" and c["delivery"] != "none"
        if verified and c["delivery"] in ("before", "both"):
            obs.append(_o(f"gi-in-{k}", "GI", "input_record", {"candidate": k, "span": "COMPLETE",
                                                               "linkage": "verified-instance", "when": "before"},
                          deps=[src]))
        elif verified:  # after only
            obs.append(_o(f"gi-in-{k}", "GI", "input_record", {"candidate": k, "span": "COMPLETE",
                                                               "linkage": "verified-instance", "when": "after"},
                          deps=[src]))
        if not (verified and c["delivery"] in ("before", "both")):
            obs.append(_o(f"gi-neg-{k}", "GI", "input_record", {"candidate": k, "window": "before_cutoff"},
                          status="VERIFIED_ABSENT", deps=[src]))
    return obs
