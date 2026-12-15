# Paper A results: reproduction

Every number, figure and table in the Results section is rebuilt from the retained evidence by code in this repository. No result is typed in by hand.

## The chain (frozen code first, then the post-freeze descriptive tools)

| Step | Code | Output | Frozen |
|---|---|---|---|
| 1 | `analysis/run_real.py` (run_real-0.2) | `C_real.jsonl`: scores of record, with the reference signature per run | yes |
| 2 | `analysis/pilot_report.py` | `C_report.json`: minimal sufficient sets per run | yes |
| 3 | `analysis/confirm_analysis.py` (confirm-0.1) | `confirm_analysis.json`: the registered analysis | yes |
| 4 | `analysis/exploratory.py` (exploratory-0.1) | `C_exploratory.json`: X1–X3 from the OSF update, descriptive | no; added after the freeze, before scoring |
| 5 | `analysis/figures.py` (figures-0.2; labels and captions only, values as in figures-0.1) | `fig*.pdf/png`, `tab*.tex/csv`, `figures.tex`, `MANIFEST.sha256` | no |

- **Frozen means** listed in `docs/FREEZE_CONFIRMATORY.sha256`, manifest `d6fa4c47…`.
- **Steps 4 and 5 import only frozen modules.** They read results, the schedule and, for step 4, the evidence through the frozen extractors. They never read the reference store.

## Pins

- **`C_RESULTS.sha256`** holds the hashes of the result files of record in `/srv/f0/results_C` and of their inputs: the registry copy, the schedule, and the evidence and reference-store listings taken before scoring.
- **`TABLES.sha256`** holds the hashes of the 22 tables and `figures.tex` built on VM-O from the pinned results. Tables are built with Python only, so they are byte-identical on any machine. An independent build of the same inputs on another machine matched all 23 hashes.
- **`FIGURES.sha256`** holds the hashes of the figures built on VM-O with matplotlib 3.11.2 (`~/figenv`).
  - Figure bytes depend on the rendering environment, such as the font files available. Another machine with the same matplotlib version produced identical values but different bytes.
  - The reproduction script therefore reports a figure difference as a note, not a failure. Every plotted value is in a table.

## Reference store after collection

The boundary relay was left running after the series and appends a heartbeat to its hash-chained `relay_log.jsonl` every few seconds. `tools/check_reference_snapshot.py` accepts that file only if:
- the listing taken before scoring is an exact byte prefix of it;
- the whole chain verifies; and
- every appended entry is a heartbeat dated after the last C run ended.

Every other reference file must be byte-identical. The oracle reads relay entries only inside each run's time window, so such appends cannot change a result.

Check on 2026-12-14:
- the pre-scoring log was an exact prefix (18,557 lines);
- the chain verified (19,125 entries);
- the 568 appended entries were all heartbeats after the last C run;
- there were no other entries.

## Reproduce

Run on VM-O as f0admin. The script is read-only except for its output folder:

    FIG_PY=~/figenv/bin/python3 bash /srv/f0/kit/tools/reproduce_results.sh

It prints `MATCH` for every step and `DONE`, or it stops at the first `MISMATCH`. `FIG_PY` names a Python with matplotlib; without it, the script builds tables only. It needs no network or credentials.

To rebuild only the figures and tables, on any machine with Python 3 and matplotlib:

    python3 analysis/figures.py --results RESULTS_DIR --schedule schedule.json \
        --pins docs/results/C_RESULTS.sha256 --out OUT

Here `RESULTS_DIR` holds `confirm_analysis.json`, `C_real.jsonl` and, optionally, `C_exploratory.json`. These are result files with no evidence content. `--tables-only` skips matplotlib.

## Record

- **First scoring attempt (2026-12-14):** it stopped before evaluating any run, because the scoring account could not read the registry in `/home/f0admin`. It wrote only empty outputs, which were deleted.
- **Run of record:** used a byte-identical copy of the registry in `/srv/f0/results_C`.
- **First exploratory attempt:** the script was not installed, so it wrote only an empty `C_exploratory.json`, which was deleted before the run of record.
