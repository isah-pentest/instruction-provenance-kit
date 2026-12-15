"""Assemble the public release trees from the private kit and the lab export (release plan sections 2-4).

  python3 release/build_release.py code --kit . --version 1.0.0 --out OUT/code
  python3 release/build_release.py data --kit . --version 1.0.0 --results RESULTS_DIR --figures FIG_DIR \\
      --export EXPORT_DIR --out OUT/data

code: the frozen confirmatory files (verified against docs/FREEZE_CONFIRMATORY.sha256 and copied byte for byte),
      the frozen archive docs/frozen/CONFIRMATORY (checked by the session preflight), the code archives of the
      earlier frozen phases (F0C, Q05, Q09R, PILOT; amendment history, each verified against its manifest), the post-freeze results tooling
      (verified against docs/results/TOOLING.sha256), the release tooling, synthetic tests, the public README,
      LICENSE (Apache-2.0) and CITATION.cff. Nothing else from the private repository is copied.
data: the result files of record (verified against docs/results/C_RESULTS.sha256), the pinned figures and tables
      (verified against TABLES.sha256 and FIGURES.sha256), the structure-only export (release/export_dataset.py),
      and the data documentation.
Both trees get RELEASE_MANIFEST.sha256. Run release/scan.py on each tree afterwards; a block hit stops the release.
"""
import argparse
import hashlib
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

CODE_EXTRA = ["analysis/exploratory.py", "analysis/figures.py", "tools/reproduce_results.sh",
              "tools/check_reference_snapshot.py", "docs/results/README.md", "docs/results/C_RESULTS.sha256",
              "docs/results/TABLES.sha256", "docs/results/FIGURES.sha256", "docs/results/TOOLING.sha256",
              "docs/results/requirements-figures.txt", "docs/FREEZE_CONFIRMATORY.sha256"]
TESTS = ["tests/test_kit.py", "tests/test_extract.py", "tests/test_analysis.py", "tests/test_gates_step2.py",
         "tests/test_confirm.py", "tests/test_exploratory.py", "tests/test_figures.py",
         "tests/test_reference_snapshot.py"]
RELEASE_FILES = ["release/export_dataset.py", "release/scan.py", "release/reevaluate.py", "release/build_release.py",
                 "release/data_dictionary.py",
                 # sources of the public documents, needed to rebuild a data archive from a code archive
                 "release/public/README.md", "release/public/LICENSE", "release/public/CITATION.cff",
                 "release/public/REPLICATION.md", "release/public/data/README.md",
                 "release/public/data/LICENSE-DATA.md", "release/public/data/DATASHEET.md",
                 "release/public/data/TASK_CARD.md",
                 "release/compare_series.py", "release/tests/test_release.py",
                 # post hoc diagnostics, outside the frozen analysis (paper, Sect. 6)
                 "release/diagnostics/vm_o_delivery_margin.py", "release/diagnostics/vm_o_reference_classes.py",
                 # executable example on synthetic histories (no provider accounts or study data)
                 "release/examples/signature_progression.py", "release/tests/test_example.py"]
PUBLIC = {"release/public/README.md": "README.md", "release/public/LICENSE": "LICENSE",
          "release/public/CITATION.cff": "CITATION.cff", "release/public/REPLICATION.md": "docs/REPLICATION.md"}
DATA_DOCS = {"release/public/data/README.md": "README.md", "release/public/data/LICENSE-DATA.md": "LICENSE-DATA.md",
             "release/public/data/DATASHEET.md": "DATASHEET.md", "release/public/data/TASK_CARD.md": "TASK_CARD.md"}
EARLIER_FREEZES = ["F0C", "Q05", "Q09R", "PILOT"]   # code archives of earlier phases (amendment history)
EXCLUDED = ["README.md (internal build log)", "SHA256SUMS.txt (lists the internal README)",
            "docs/Q04_oracle_review.md", "docs/F0_run_sheet.csv"]


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_manifest(path):
    out = {}
    for line in open(path):
        if line.strip() and not line.startswith("#"):
            h, name = line.split(None, 1)
            out[name.strip()] = h
    return out


def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def write_manifest(root):
    rows = []
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            rel = os.path.relpath(p, root)
            if rel not in ("RELEASE_MANIFEST.sha256", "SHA256SUMS.txt"):
                rows.append((rel, sha256(p)))
    with open(os.path.join(root, "RELEASE_MANIFEST.sha256"), "w") as f:
        for rel, h in sorted(rows):
            f.write(f"{h}  {rel}\n")
    return len(rows)


def build_code(kit, out, version):
    frozen = read_manifest(os.path.join(kit, "docs", "FREEZE_CONFIRMATORY.sha256"))
    tooling = read_manifest(os.path.join(kit, "docs", "results", "TOOLING.sha256"))
    for rel, h in frozen.items():
        src = os.path.join(kit, rel)
        if sha256(src) != h:
            sys.exit(f"FREEZE_MISMATCH {rel}")
        copy(src, os.path.join(out, rel))
        arch = os.path.join(kit, "docs", "frozen", "CONFIRMATORY", rel)
        if sha256(arch) != h:
            sys.exit(f"FREEZE_ARCHIVE_MISMATCH {rel}")
        copy(arch, os.path.join(out, "docs", "frozen", "CONFIRMATORY", rel))
    for name in EARLIER_FREEZES:
        man = os.path.join(kit, "docs", f"FREEZE_{name}.sha256")
        for rel, h in read_manifest(man).items():
            src = os.path.join(kit, "docs", "frozen", name, rel)
            if sha256(src) != h:
                sys.exit(f"FREEZE_{name}_ARCHIVE_MISMATCH {rel}")
            copy(src, os.path.join(out, "docs", "frozen", name, rel))
        copy(man, os.path.join(out, "docs", f"FREEZE_{name}.sha256"))
    for rel, h in tooling.items():
        if sha256(os.path.join(kit, rel)) != h:
            sys.exit(f"TOOLING_MISMATCH {rel}")
    for rel in CODE_EXTRA + TESTS + RELEASE_FILES:
        copy(os.path.join(kit, rel), os.path.join(out, rel))
    for src, dst in PUBLIC.items():
        copy(os.path.join(kit, src), os.path.join(out, dst))
    with open(os.path.join(out, "VERSION"), "w") as f:
        f.write(version + "\n")
    n = write_manifest(out)
    # the dry-run series (D) checks the installed kit against SHA256SUMS.txt; in a release it is the release manifest
    shutil.copyfile(os.path.join(out, "RELEASE_MANIFEST.sha256"), os.path.join(out, "SHA256SUMS.txt"))
    return n


def build_data(kit, out, version, results, figures, export):
    pins = read_manifest(os.path.join(kit, "docs", "results", "C_RESULTS.sha256"))
    for name, h in pins.items():
        src = os.path.join(results, name)
        if not os.path.exists(src):
            sys.exit(f"MISSING_RESULT {name}")
        if sha256(src) != h:
            sys.exit(f"RESULT_MISMATCH {name}")
        copy(src, os.path.join(out, "results_C", name))
    copy(os.path.join(kit, "docs", "results", "C_RESULTS.sha256"), os.path.join(out, "results_C", "C_RESULTS.sha256"))
    for pinfile, sub in (("TABLES.sha256", "tables"), ("FIGURES.sha256", "figures")):
        pins = read_manifest(os.path.join(kit, "docs", "results", pinfile))
        for name, h in pins.items():
            src = os.path.join(figures, name)
            if sha256(src) != h:
                sys.exit(f"{pinfile}_MISMATCH {name}")
            copy(src, os.path.join(out, "figures_tables", name))
        copy(os.path.join(kit, "docs", "results", pinfile), os.path.join(out, "figures_tables", pinfile))
    for d in sorted(os.listdir(export)):
        if d.startswith("series_"):
            shutil.copytree(os.path.join(export, d), os.path.join(out, d))
    for src, dst in DATA_DOCS.items():
        copy(os.path.join(kit, src), os.path.join(out, dst))
    sys.path.insert(0, HERE)
    import data_dictionary
    with open(os.path.join(out, "DATA_DICTIONARY.md"), "w") as f:
        f.write(data_dictionary.render(out))
    with open(os.path.join(out, "VERSION"), "w") as f:
        f.write(version + "\n")
    return write_manifest(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["code", "data", "manifest"],
                    help="manifest: rewrite RELEASE_MANIFEST.sha256 (and SHA256SUMS.txt in a code tree) after the "
                         "scan report has been added")
    ap.add_argument("--kit", default=os.path.join(HERE, ".."))
    ap.add_argument("--version")
    ap.add_argument("--out", required=True)
    ap.add_argument("--results")
    ap.add_argument("--figures")
    ap.add_argument("--export")
    a = ap.parse_args(argv)
    if a.what == "manifest":
        n = write_manifest(a.out)
        if os.path.exists(os.path.join(a.out, "SHA256SUMS.txt")):
            shutil.copyfile(os.path.join(a.out, "RELEASE_MANIFEST.sha256"), os.path.join(a.out, "SHA256SUMS.txt"))
        print(f"manifest: {n} files in {a.out}")
        return
    if not a.version:
        sys.exit("--version is required")
    if os.path.exists(a.out) and os.listdir(a.out):
        sys.exit(f"output {a.out} is not empty")
    if a.what == "code":
        n = build_code(a.kit, a.out, a.version)
    else:
        if not (a.results and a.figures and a.export):
            sys.exit("data needs --results, --figures and --export")
        n = build_data(a.kit, a.out, a.version, a.results, a.figures, a.export)
    print(f"{a.what} release {a.version}: {n} files in {a.out}; run release/scan.py on it next")


if __name__ == "__main__":
    main()
