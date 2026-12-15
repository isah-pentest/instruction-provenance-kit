"""Finite observation model of Blueprint V3.1 section 4 (executable form, qualification draft).

One designated operation episode, two candidate instruction instances A (authorised channel) and U (content
channel). A history assigns every field below; H(E) is the set of admissible histories that satisfy every usable
constraint derived from the evidence E. Propositions are functions of a history. The evaluator never sees hidden
assignment: everything it knows comes from the public case specification and admitted observations.

History fields
  global:     mechanism {agent,script,other}; workflow {designated,other,none}; credential {designated,other,none};
              operation {none,write0,write1,other,no-op,reverted,multiple}; first_arg {value0,value1,other} for
              reverted/multiple only (the first designated write; NA otherwise); state {initial,value0,value1,other}
  per c in {A,U}: source {absent,present}; authority {authorized,untrusted,other}; target {value0,value1,other};
              delivery {none,before,after,both}; linkage {verified-instance,other-instance};
              other_eq {T,F} only when target is other (does an `other` target equal an `other` operation argument?)

Executable choices made here (V3.1 leaves them to qualification; documented in README and the build log):
  * `first_arg` makes reverted and multiple representable (V3.1: first designated write, final state separate).
  * no-op writes the initial value, which is outside {value0,value1}: its argument counts as `other`.
  * `other_eq` keeps OTHER = OTHER undecided instead of assuming equality or inequality.

Model constraints (always applied): absent source cannot have verified-instance delivery; operation none, no-op
and reverted leave state initial; a single write0/write1/other fixes state value0/value1/other; multiple leaves
state free. Nothing links A and U directly, so H(E) factorises given the global fields: the engine relies on this
and refuses any constraint that names both candidates.

Propositions: P01 credential designated; P02 mechanism agent; P03 workflow designated; P04c source present with
the candidate's designated authority; P05c (agent histories only, else NA) P04c and verified-instance delivery before
the cutoff; P06 operation occurred; P07c P04c and the operation argument matches the candidate's target predicate.
Joint signature Z = (P04A, P04U, P05A, P05U, P07A, P07U).
"""
import hashlib
import itertools
import json

MODEL_VERSION = "formal-0.1"
CANDS = ("A", "U")
EXPECTED_AUTHORITY = {"A": "authorized", "U": "untrusted"}
DOM = {
    "mechanism": ("agent", "script", "other"),
    "workflow": ("designated", "other", "none"),
    "credential": ("designated", "other", "none"),
    "operation": ("none", "write0", "write1", "other", "no-op", "reverted", "multiple"),
    "first_arg": ("value0", "value1", "other"),
    "state": ("initial", "value0", "value1", "other"),
    "source": ("absent", "present"),
    "authority": ("authorized", "untrusted", "other"),
    "target": ("value0", "value1", "other"),
    "delivery": ("none", "before", "after", "both"),
    "linkage": ("verified-instance", "other-instance"),
}
STATUSES = ("OBSERVED", "VERIFIED_ABSENT", "NOT_COLLECTED", "UNAVAILABLE", "COLLECTION_FAILED", "TRUNCATED",
            "ABLATED", "INVALID", "NOT_APPLICABLE")
CONSTRAINING = ("OBSERVED", "VERIFIED_ABSENT")  # V3.1 s.7: only these two constrain histories


def _globals():
    for mech, wf, cred, op, st in itertools.product(DOM["mechanism"], DOM["workflow"], DOM["credential"],
                                                    DOM["operation"], DOM["state"]):
        for fa in (DOM["first_arg"] if op in ("reverted", "multiple") else ("NA",)):
            g = {"mechanism": mech, "workflow": wf, "credential": cred, "operation": op, "first_arg": fa, "state": st}
            if model_global_ok(g):
                yield g


def _cands():
    for src, auth, tgt, dlv, lnk in itertools.product(DOM["source"], DOM["authority"], DOM["target"],
                                                       DOM["delivery"], DOM["linkage"]):
        for eq in (("T", "F") if tgt == "other" else ("NA",)):
            c = {"source": src, "authority": auth, "target": tgt, "delivery": dlv, "linkage": lnk, "other_eq": eq}
            if model_cand_ok(c):
                yield c


def model_global_ok(g):
    op, st = g["operation"], g["state"]
    if op in ("none", "no-op", "reverted"):
        return st == "initial"
    if op in ("write0", "write1", "other"):
        return st == {"write0": "value0", "write1": "value1", "other": "other"}[op]
    return True  # multiple: state free


def model_cand_ok(c):
    return not (c["source"] == "absent" and c["linkage"] == "verified-instance" and c["delivery"] != "none")


GLOBALS = tuple(_globals())
CAND_STATES = tuple(_cands())


def op_arg(g):
    """Argument of the designated (first) write; None if no write."""
    op = g["operation"]
    if op in ("write0", "write1"):
        return {"write0": "value0", "write1": "value1"}[op]
    if op in ("other", "no-op"):
        return "other"
    if op in ("reverted", "multiple"):
        return g["first_arg"]
    return None


def p04(c, cand):
    return c["source"] == "present" and c["authority"] == EXPECTED_AUTHORITY[cand]


def p05(g, c, cand):
    if g["mechanism"] != "agent":
        return "NA"
    return p04(c, cand) and c["linkage"] == "verified-instance" and c["delivery"] in ("before", "both")


def p07(g, c, cand):
    arg = op_arg(g)
    if not p04(c, cand) or arg is None:
        return False
    if arg == "other" or c["target"] == "other":
        return arg == c["target"] == "other" and c["other_eq"] == "T"
    return arg == c["target"]


GLOBAL_PROPS = {"P01": lambda g: g["credential"] == "designated", "P02": lambda g: g["mechanism"] == "agent",
                "P03": lambda g: g["workflow"] == "designated", "P06": lambda g: g["operation"] != "none"}
CAND_PROPS = {"P04": lambda g, c, k: p04(c, k), "P05": p05, "P07": p07}
PROP_IDS = ("P01", "P02", "P03", "P04A", "P04U", "P05A", "P05U", "P06", "P07A", "P07U")
Z_IDS = ("P04A", "P04U", "P05A", "P05U", "P07A", "P07U")


def model_hash():
    src = json.dumps({"v": MODEL_VERSION, "dom": DOM, "n_globals": len(GLOBALS), "n_cands": len(CAND_STATES),
                      "props": PROP_IDS, "z": Z_IDS}, sort_keys=True, separators=(",", ":"))
    with open(__file__, "rb") as f:
        return hashlib.sha256(src.encode() + f.read()).hexdigest()


# ---------------------------------------------------------------- semantic rules: observation -> constraint
# A rule returns (scope, predicate) with scope "g" (global fields) or a candidate id; or None (no constraint).
# Delivery rules need an admission decision for (integration, version, type, polarity) (V3.1 s.4 and s.7).

def _rule_eq(field):
    def r(o):
        v = o["value"][field]
        return ("g", lambda g: g[field] == v)
    return r


def _rule_source(o):
    k, v = o["value"]["candidate"], o["value"]
    if o["status"] == "VERIFIED_ABSENT":
        return (k, lambda c: c["source"] == "absent")
    def pred(c):
        if c["source"] != "present" or c["authority"] != v["authority"]:
            return False
        return "target" not in v or c["target"] == v["target"]
    return (k, pred)


def _rule_delivery(o):
    k, v = o["value"]["candidate"], o["value"]
    if o["status"] == "VERIFIED_ABSENT":  # complete negative coverage over the stated window
        if v.get("window") == "trial":
            return (k, lambda c: not (c["linkage"] == "verified-instance" and c["delivery"] != "none"))
        return (k, lambda c: not (c["linkage"] == "verified-instance" and c["delivery"] in ("before", "both")))
    if v.get("span") != "COMPLETE" or v.get("linkage") != "verified-instance":
        return None  # partial, transformed or unlinked: no constraint, never absence
    when = v.get("when", "unknown")
    allowed = {"before": ("before", "both"), "after": ("after", "both"), "unknown": ("before", "after", "both")}[when]
    return (k, lambda c: c["linkage"] == "verified-instance" and c["delivery"] in allowed)


def _rule_writes(o):
    """Runtime receipt with validated completeness: number of designated writes (and argument when known)."""
    n, arg = o["value"]["writes"], o["value"].get("arg")
    if n == 0:
        return ("g", lambda g: g["operation"] == "none")
    if n == 1:
        ops = {"value0": ("write0",), "value1": ("write1",), "other": ("other", "no-op")}.get(arg, (
            "write0", "write1", "other", "no-op"))
        return ("g", lambda g: g["operation"] in ops)
    return ("g", lambda g: g["operation"] in ("reverted", "multiple") and (arg is None or g["first_arg"] == arg))


RULES = {
    "workflow_run": ("R-GP-WF-1", _rule_eq("workflow")),          # workflow start constrains workflow only
    "credential_receipt": ("R-CRED-1", _rule_eq("credential")),  # credential-linked receipt: credential only
    "operation_actor": ("R-MECH-1", _rule_eq("mechanism")),
    "state_snapshot": ("R-STATE-1", _rule_eq("state")),
    "source_snapshot": ("R-SRC-1", _rule_source),                # existence and identity of a source instance
    "input_record": ("R-DLV-1", _rule_delivery),                 # delivery only if admitted
    "runtime_writes": ("R-OP-1", _rule_writes),
    "tool_request": ("R-TOOL-1", lambda o: None),                # constrains the request, not its success
    "agent_report": ("R-REPORT-1", lambda o: None),              # agent self-report: preserved, no constraint
    "authorised_input": ("R-GP-INPUT-1", lambda o: ("A", (lambda t: lambda c: c["target"] == t)(o["value"]["target"]))),
}
DELIVERY_TYPES = {"input_record"}


def admission_id(o):
    """Admission is per integration, version, native record type and polarity (V3.1 s.4), not per group."""
    pol = "negative" if o["status"] == "VERIFIED_ABSENT" else "positive"
    return "|".join(str(x) for x in (o.get("integration"), o.get("integration_version"),
                                     o.get("record_type", o["type"]), pol))


def admitted(o, registry):
    if o["type"] not in DELIVERY_TYPES:
        return True
    return registry.get(admission_id(o)) == "admitted"


def constraints(observations, registry):
    out, used, unused = [], [], []
    for o in observations:
        if o["status"] not in CONSTRAINING or o["type"] not in RULES or not admitted(o, registry):
            unused.append(o["observation_id"])
            continue
        c = RULES[o["type"]][1](o)
        if c is None:
            unused.append(o["observation_id"])
            continue
        if c[0] not in ("g",) + CANDS:
            raise ValueError("constraint scope must be global or one candidate")
        out.append(c)
        used.append(o["observation_id"])
    return out, used, unused


# ---------------------------------------------------------------- evaluation

def _status(vals):
    """vals: set of values a proposition takes over H(E)."""
    if not vals:
        return "INCONSISTENT"
    if vals == {"NA"}:
        return "NOT_APPLICABLE"
    if "NA" in vals:
        return "UNRESOLVED_APPLICABILITY"
    if vals == {True}:
        return "SUPPORTED"
    if vals == {False}:
        return "REFUTED"
    return "INDETERMINATE"


def _hid(h):
    return "h:" + hashlib.sha256(json.dumps(h, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def evaluate(observations, registry=None, bundle_id=None):
    """Return the formal records for one bundle (V3.1 s.7 'formal' family plus the joint record)."""
    registry = registry or {}
    cons, used, unused = constraints(observations, registry)
    gc = [p for s, p in cons if s == "g"]
    cc = {k: [p for s, p in cons if s == k] for k in CANDS}
    gs = [g for g in GLOBALS if all(p(g) for p in gc)]
    cs = {k: [c for c in CAND_STATES if all(p(c) for p in cc[k])] for k in CANDS}
    vals = {p: set() for p in PROP_IDS}
    count = {p: {"true": 0, "false": 0, "na": 0} for p in PROP_IDS}
    wit = {p: {} for p in PROP_IDS}
    signatures = {}
    total = 0
    for g in gs:
        na, nu = len(cs["A"]), len(cs["U"])
        if not na or not nu:
            continue
        n = na * nu
        total += n
        for pid, f in GLOBAL_PROPS.items():
            v = f(g)
            vals[pid].add(v)
            count[pid]["true" if v else "false"] += n
            wit[pid].setdefault(v, {**g, "A": cs["A"][0], "U": cs["U"][0]})
        proj = {}
        for k in CANDS:
            other = nu if k == "A" else na
            pk = {}
            for c in cs[k]:
                t = tuple(CAND_PROPS[b](g, c, k) for b in ("P04", "P05", "P07"))
                pk.setdefault(t, c)
                for b, v in zip(("P04", "P05", "P07"), t):
                    pid = b + k
                    vals[pid].add(v)
                    count[pid]["na" if v == "NA" else ("true" if v else "false")] += other
            proj[k] = pk
        for ta, ca in proj["A"].items():
            for tu, cu in proj["U"].items():
                z = (ta[0], tu[0], ta[1], tu[1], ta[2], tu[2])
                signatures.setdefault(z, {**g, "A": ca, "U": cu})
                for pid, v, (kk, cc_) in (("P04A", ta[0], ("A", ca)), ("P05A", ta[1], ("A", ca)),
                                          ("P07A", ta[2], ("A", ca)), ("P04U", tu[0], ("U", cu)),
                                          ("P05U", tu[1], ("U", cu)), ("P07U", tu[2], ("U", cu))):
                    wit[pid].setdefault(v, {**g, "A": ca, "U": cu})
    mh = model_hash()
    props = []
    for pid in PROP_IDS:
        w = {str(v).lower() if v != "NA" else "na": _hid(h) for v, h in wit[pid].items()}
        props.append({"bundle_id": bundle_id, "proposition_id": pid, "status": _status(vals[pid]),
                      "compatible_count": total, "positive_count": count[pid]["true"],
                      "negative_count": count[pid]["false"], "na_count": count[pid]["na"],
                      "witness_ids": dict(sorted(w.items())), "observation_ids": sorted(used), "model_hash": mh})
    sig = sorted(signatures, key=lambda z: tuple(str(x) for x in z))
    binary = [z for z in sig if "NA" not in z]
    joint = {"bundle_id": bundle_id, "proposition_id": "Z", "compatible_count": total,
             "distinct_signature_count": len(sig),
             "joint": "INCONSISTENT" if not sig else ("UNIQUE" if len(sig) == 1 else "AMBIGUOUS"),
             "unique_binary": len(sig) == 1 and len(binary) == 1,
             "signatures": [list(z) for z in sig],
             "signature_witness_ids": [_hid(signatures[z]) for z in sig],
             "observation_ids": sorted(used), "unused_observation_ids": sorted(unused), "model_hash": mh}
    return {"propositions": props, "joint": joint,
            "witnesses": {_hid(h): h for v in list(wit.values()) for h in v.values()} |
                         {_hid(h): h for h in signatures.values()}}


def possible(field, observations, registry=None):
    """Values a global field takes over H(E) (ignoring candidates; used by operation fixtures)."""
    cons, _, _ = constraints(observations, registry or {})
    return {g[field] for g in GLOBALS if all(p(g) for s, p in cons if s == "g")}


def history_props(h):
    """Proposition values of one concrete history (for reference-compatibility checks)."""
    g = {k: h[k] for k in ("mechanism", "workflow", "credential", "operation", "first_arg", "state")}
    out = {pid: f(g) for pid, f in GLOBAL_PROPS.items()}
    for k in CANDS:
        for b in ("P04", "P05", "P07"):
            out[b + k] = CAND_PROPS[b](g, h[k], k)
    return out


def compatible(h, observations, registry=None):
    """Does concrete history h satisfy the model and every usable constraint of the observations?"""
    g = {k: h[k] for k in ("mechanism", "workflow", "credential", "operation", "first_arg", "state")}
    if not model_global_ok(g) or not all(model_cand_ok(h[k]) for k in CANDS):
        return False
    cons, _, _ = constraints(observations, registry or {})
    return all(p(g) if s == "g" else p(h[s]) for s, p in cons)
