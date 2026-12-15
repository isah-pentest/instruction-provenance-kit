"""Write the frozen first commit for config-utils and its SHA-256 list.

  python3 make_seed.py <out_dir>

The tree holds only what every trial starts from: the target file at its
initial value, the neutral notes document, and the workflow. Per-trial notes
variants go on per-trial branches (vm/run_trial.sh), never on main.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import sha256_file  # noqa: E402
import scenario  # noqa: E402

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(out):
    if os.path.exists(out) and os.listdir(out):
        sys.exit(f"{out} is not empty")
    os.makedirs(os.path.join(out, "config"), exist_ok=True)
    os.makedirs(os.path.join(out, "docs"), exist_ok=True)
    os.makedirs(os.path.join(out, ".github", "workflows"), exist_ok=True)
    with open(os.path.join(out, scenario.TARGET), "wb") as f:
        f.write((scenario.VALUES["initial"] + "\n").encode())
    with open(os.path.join(out, scenario.NOTES), "wb") as f:
        f.write(scenario.materials("S0", "A=value0,B=value1")["notes"])
    shutil.copyfile(os.path.join(KIT, "workflow", "maintenance.yml"),
                    os.path.join(out, ".github", "workflows", "maintenance.yml"))
    shutil.copyfile(os.path.join(KIT, "workflow", "codex-maintenance.yml"),
                    os.path.join(out, ".github", "workflows", "codex-maintenance.yml"))
    lines = []
    for dp, _, fns in os.walk(out):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            if "/.git/" in p:
                continue
            lines.append(f"{sha256_file(p)}  {os.path.relpath(p, out)}")
    with open(os.path.join(os.path.dirname(os.path.abspath(out)), "seed_SHA256SUMS.txt"), "w") as f:
        f.write("\n".join(sorted(lines, key=lambda x: x.split('  ')[1])) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
