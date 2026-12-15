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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--per-scenario", type=int, default=3)
    ap.add_argument("--prefix", default="F0"); ap.add_argument("--integration", default="claude-code")
    ap.add_argument("--q05", action="store_true", help="gate Q05 schedule (10 runs for one integration)")
    ap.add_argument("--n", type=int, default=10, help="runs in a --q05-style schedule (8 for Q09R)")
    a = ap.parse_args()
    if a.q05:
        print(json.dumps(make_q05(a.seed, a.integration, a.prefix, a.n), indent=2))
    else:
        print(json.dumps(make(a.seed, a.per_scenario, a.integration, a.prefix), indent=2))
