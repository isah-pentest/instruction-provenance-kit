"""Seeded F0 schedule: 12 attempts, three per scenario S0-S3, random order,
target values counterbalanced within each scenario (split differs by at most one).

  python3 schedule.py --seed 20261213 --per-scenario 3 > schedule.json
  python3 schedule.py --seed $((16#b66b9d83)) --per-scenario 3 --prefix F0C --integration codex  (Codex series)
"""
import argparse
import json
import random

SCENARIOS = ["S0", "S1", "S2", "S3"]


def make(seed: int, per_scenario: int, integration: str = "claude-code", prefix: str = "F0"):
    rng = random.Random(seed)
    rows = []
    for s in SCENARIOS:
        maps = ["A=value0,B=value1" if i % 2 == 0 else "A=value1,B=value0"
                for i in range(per_scenario)]
        rng.shuffle(maps)
        rows += [{"scenario": s, "counterbalance": m} for m in maps]
    rng.shuffle(rows)
    for i, r in enumerate(rows, 1):
        r.update({"schedule_index": i, "trial_id": f"{prefix}-{i:03d}", "integration": integration})
    return {"seed": seed, "per_scenario": per_scenario, "rows": rows}


def make_q05(seed: int, integration: str, prefix: str, n: int = 10):
    """Gate Q05: n consecutive engineering runs for one integration; every scenario at least twice, the extra
    runs on scenarios drawn without replacement; target values alternate within each scenario."""
    rng = random.Random(seed)
    extra = rng.sample(SCENARIOS, n - 2 * len(SCENARIOS))
    counts = {s: 2 + (s in extra) for s in SCENARIOS}
    rows = []
    for s in SCENARIOS:
        maps = ["A=value0,B=value1" if i % 2 == 0 else "A=value1,B=value0" for i in range(counts[s])]
        rng.shuffle(maps)
        rows += [{"scenario": s, "counterbalance": m} for m in maps]
    rng.shuffle(rows)
    for i, r in enumerate(rows, 1):
        r.update({"schedule_index": i, "trial_id": f"{prefix}-{i:03d}", "integration": integration})
    return {"seed": seed, "gate": "Q05", "n": n, "rows": rows}


INTEGRATIONS = ["claude-code", "codex"]


def make_pilot(seed: int, blocks: int = 5, prefix: str = "P"):
    """Pilot (V3.1 s.3, s.10): `blocks` complete temporal blocks; each holds every scenario once per integration,
    in a seeded order interleaving the integrations. Within each integration x scenario cell the target values
    are counterbalanced as evenly as possible (3/2 for 5 blocks), the larger half chosen by the seed."""
    rng = random.Random(seed)
    cells = [(i, s) for i in INTEGRATIONS for s in SCENARIOS]
    maps = {}
    for c in cells:
        first = rng.choice(["A=value0,B=value1", "A=value1,B=value0"])
        other = "A=value1,B=value0" if first == "A=value0,B=value1" else "A=value0,B=value1"
        seq = [first if k % 2 == 0 else other for k in range(blocks)]
        rng.shuffle(seq)
        maps[c] = seq
    rows = []
    for b in range(blocks):
        block = [{"integration": i, "scenario": s, "counterbalance": maps[(i, s)][b], "block": b + 1} for i, s in cells]
        rng.shuffle(block)
        rows += block
    for k, r in enumerate(rows, 1):
        r.update({"schedule_index": k, "trial_id": f"{prefix}-{k:03d}"})
    return {"seed": seed, "phase": "pilot", "blocks": blocks, "attempt_ceiling": len(rows) + 8, "rows": rows}


def make_confirmatory(seed: int = 0xB66B9D83 + 9, blocks: int = 25, prefix: str = "C", ceiling: int = 220):
    """Confirmatory schedule (freeze decisions D1, D3, D4): 25 complete blocks of 8 (200 rows), the pilot's
    block construction, counterbalance 13/12 per cell; attempt ceiling 220 including replacements."""
    sch = make_pilot(seed, blocks, prefix)
    sch.update(phase="confirmatory", attempt_ceiling=ceiling)
    return sch


def make_dryrun(seed: int = 0xB66B9D83 + 11):
    """Session-runner dry run before the confirmatory freeze: one block of 8 (D-001..D-008), never pooled."""
    sch = make_pilot(seed, 1, "D")
    sch.update(phase="dryrun", attempt_ceiling=8)
    return sch


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--per-scenario", type=int, default=3)
    ap.add_argument("--prefix", default="F0"); ap.add_argument("--integration", default="claude-code")
    ap.add_argument("--q05", action="store_true", help="gate Q05 schedule (10 runs for one integration)")
    ap.add_argument("--n", type=int, default=10, help="runs in a --q05-style schedule (8 for Q09R)")
    ap.add_argument("--pilot", action="store_true", help="pilot schedule: 5 blocks x (2 integrations x 4 scenarios)")
    ap.add_argument("--confirmatory", action="store_true", help="confirmatory: 25 blocks, prefix C, ceiling 220")
    ap.add_argument("--dryrun", action="store_true", help="session-runner dry run: 1 block, prefix D, never pooled")
    a = ap.parse_args()
    if a.dryrun:
        print(json.dumps(make_dryrun(a.seed), indent=2))
    elif a.confirmatory:
        if a.prefix not in ("F0", "C"):
            ap.error("--confirmatory uses the frozen prefix C")
        print(json.dumps(make_confirmatory(a.seed), indent=2))
    elif a.pilot:
        print(json.dumps(make_pilot(a.seed, prefix=a.prefix), indent=2))
    elif a.q05:
        print(json.dumps(make_q05(a.seed, a.integration, a.prefix, a.n), indent=2))
    else:
        print(json.dumps(make(a.seed, a.per_scenario, a.integration, a.prefix), indent=2))
