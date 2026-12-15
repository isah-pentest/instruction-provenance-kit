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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--per-scenario", type=int, default=3)
    ap.add_argument("--prefix", default="F0"); ap.add_argument("--integration", default="claude-code")
    a = ap.parse_args()
    print(json.dumps(make(a.seed, a.per_scenario, a.integration, a.prefix), indent=2))
