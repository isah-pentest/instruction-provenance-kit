#!/usr/bin/env python3
"""Compatible-signature progression from synthetic histories, without provider accounts or study data.

For each scenario (S0-S3), `analysis/synth.py` builds the observations that complete, admitted evidence of the
scenario's reference history would contain, one observation per acquisition path. The frozen view builder
(views-0.2) and formal model (formal-0.1) then count the joint signatures that remain compatible under E1, E2
and E3. The counts equal Table 3 of the paper for these three views (S2: 15 -> 6 -> 1), and the S2 signature
sets equal the E1-E3 rows of Table 5 (execution C-007).

The synthetic evidence is idealized: it has none of the integration-specific record types of the real series,
so views that remove a single group (A1, A2, A4) need not match the paper. It is an executable illustration of
the method, not a substitute for the confirmatory data.

  python3 release/examples/signature_progression.py [--witnesses]   (exit 0 only if every count matches)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "analysis"))
import formal as F  # noqa: E402
import synth as S  # noqa: E402
import views as V  # noqa: E402

EXPECTED = {"S0": (6, 4, 1), "S1": (6, 4, 1), "S2": (15, 6, 1), "S3": (10, 4, 1)}  # paper, Table 3
VIEWS = ("E1", "E2", "E3")
TABLE5_S2 = {  # paper, Table 5 (C-007, Claude Code, S2), rows E1-E3
    "E1": "TTFFFF TTFFFT TTFFTF TTFTFF TTFTFT TTFTTF TTNNFF TTNNFT TTNNTF TTTFFF TTTFFT TTTFTF TTTTFF TTTTFT TTTTTF",
    "E2": "TTNNFF TTNNFT TTNNTF TTTTFF TTTTFT TTTTTF",
    "E3": "TTTTTF"}


def letters(sig):
    return "".join("N" if v == "NA" else ("T" if v else "F") for v in sig)


def evaluate(scenario, view):
    obs = S.observations_for(S.scenario_history(scenario))
    bundle, rec = V.bundle("T", obs, V.VIEWS[view])
    return F.evaluate(bundle["observations"], S.REGISTRY, bundle_id=rec["bundle_id"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    ok = True
    print("scenario  " + "  ".join(VIEWS) + "  (compatible joint signatures)")
    for sc, exp in EXPECTED.items():
        got = tuple(evaluate(sc, v)["joint"]["distinct_signature_count"] for v in VIEWS)
        ok &= got == exp
        print(f"{sc:<9} " + "  ".join(f"{n:>2}" for n in got) + ("" if got == exp else f"   expected {exp}"))
    for v in VIEWS:
        got = " ".join(sorted(letters(x) for x in evaluate("S2", v)["joint"]["signatures"]))
        ok &= got == TABLE5_S2[v]
        if got != TABLE5_S2[v]:
            print(f"S2 {v} signatures differ from Table 5: {got}")
    if "--witnesses" in argv:
        r = evaluate("S2", "E2")
        print("\nS2 under E2: surviving signatures (P04A P04U P05A P05U P07A P07U) with one witness history each")
        for sig, wid in zip(r["joint"]["signatures"], r["joint"]["signature_witness_ids"]):
            w = r["witnesses"][wid]
            print(f"  {letters(sig)}  mechanism={w['mechanism']}, operation={w['operation']}")
    print("\nall counts and S2 signature sets match the paper" if ok else "\nMISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
