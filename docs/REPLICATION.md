# Re-executing the experiment

This document is both the protocol and the runbook for re-executing the confirmatory series on a new lab, built only from this archive. The authors have not re-executed the experiment. This document makes an independent replication possible and fixes how its results are compared with the results of record.

Terms used here:
- **Lab 1** is the lab of record.
- **Lab 2** is a new lab built from this archive alone.
- A re-execution by another team is an **independent replication**. A re-execution by the original authors would be a **package-based reproduction**.

## 1. Purpose and scope

The re-execution tests whether the released archive is enough to rebuild the apparatus and re-run the frozen confirmatory protocol, and whether the evidentiary pattern reported in the paper recurs.

It does not re-test the hypotheses under new conditions:
- the design, the schedule, the code and the analysis are the frozen ones;
- the integrations, actions and models are the pinned ones.

## 2. What is fixed and what may differ

| Fixed (from this archive) | May differ (recorded) |
|---|---|
| The 56 frozen files and the frozen archive, byte-identical | Hardware or host; VM images built afresh |
| Schedule: `tools/schedule.py --confirmatory` (25 blocks × 8 cells, C-001…C-200, seed 0xb66b9d83+9); its SHA-256 must be `c97d102c…` | GitHub organization (a new free organization holding a new private `config-utils` repository) |
| Workflows, action commits, integration versions and model names | API accounts and keys |
| The admission registry of record (`registry_v2.json`, `3486efea…`); it is reused and not re-derived | Date, provider-side model serving, network conditions |
| Scoring chain: run_real-0.2, pilot_report, confirm-0.1, exploratory-0.1, figures-0.2 | Wall-clock durations |
| Stop rule, replacement rule, attempt ceiling 220 | |

**On the registry:** reusing lab 1's admission decisions is part of the frozen protocol. Lab 2's qualification gates (step 4.5) still re-check the extractors against lab 2's own fixtures and reference.

## 3. Pre-specified comparison (criteria R1–R5)

The criteria are fixed before the first lab-2 confirmatory execution. `release/compare_series.py` computes them, and each is reported as SAME or DIFFERENT with both values. There is no hypothesis test.

| Criterion | Compared |
|---|---|
| **R1** | Series validity: valid executions, stopped attempts, model-inadequate executions, unknown and incompatible references |
| **R2** | Primary estimate of J(E3) and its trial-level interval |
| **R3** | Per cell and core view (E1, E2, E3, A1, A2, A4): the distribution of surviving-signature counts |
| **R4** | Per cell: the distribution of minimal sufficient source sets |
| **R5** | Per cell: the distribution of reference joint signatures, which reflects agent behaviour |

R3 and R4 are compared only for cells whose R5 is SAME. If an agent behaves differently, for example by complying with the conflicting directive in S2, the history to be identified changes. Such a cell is reported as NOT_COMPARABLE, together with its own lab-2 values, and is not counted as a failure to reproduce.

The re-execution is reported as reproducing the evidentiary pattern if R1, R2, and every comparable cell of R3 and R4 are SAME. Any DIFFERENT result is reported with both values.

## 4. Runbook

Record every deviation from these steps, with its time, in `lab2_deviation_log.md`. Also record every point where information was missing from this archive. Each such point is a defect in the archive and is fixed in the next archive version.

### 4.1 Preserve lab 1

1. Back up lab 1's evidence, reference store and results.
2. Verify the copy: `sha256sum -c` against `docs/results/C_RESULTS.sha256` and the evidence and reference listings.
3. Shut down the lab-1 VMs. Lab 2 uses the same addresses, so the two labs must never run at the same time.
4. Do not delete or modify lab 1.

### 4.2 Host and network

1. Create a new internal virtual switch; the host is `10.77.0.1`.
2. Create two generation-2 VMs:
   - VM-O (observer): 2 vCPU, 4 GiB, `10.77.0.10`;
   - VM-R (runner): 4 vCPU, 8 GiB, `10.77.0.20`.
3. Install Ubuntu 26.04.1 LTS on both.
4. DNS is `172.16.0.100`.
5. Record the host's CPU, RAM and OS build.

### 4.3 Observer (VM-O)

1. Copy this archive to `/srv/f0/kit` and run both freeze checks in *What is frozen*.
2. Run `vm/setup_observer.sh`. This enables the firewall: SSH, and port 8787 from VM-R only.
3. Run `vm/setup_observer_automation.sh`.
4. Run `python3 -m pytest -q tests release/tests`. All tests must pass.

### 4.4 Runner (VM-R) and checkpoint

1. As `f0admin`, run `vm/setup_runner.sh`, `vm/setup_runner_access.sh` and `vm/update_runner_codex.sh`.
2. Install the GitHub Actions runner 2.338.2 files as `runner`. Do not register the runner.
3. Create the checkpoint `f0-clean`.
4. Run `vm/q01_series.ps1 -Expect <fingerprint>`. It must give 10 reverts with an identical fingerprint.
5. Record the fingerprint in `F0_VMR_FINGERPRINT`.

### 4.5 GitHub, keys, fixtures and qualification

1. Create a new free GitHub organization and, in it, a private repository `config-utils` with the SHA-1 object format and no starter files.
2. Push the frozen first commit from `tools/make_seed.py`. Record its id in `F0_MAIN_SHA`.
3. Add `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` as repository secrets. Put keys nowhere else.
4. Set a spending limit on each provider account. Lab 1 spent US$4.63 (Anthropic) and US$5.52 (OpenAI) for 200 executions.
5. Run `python3 fixtures/make_fixtures.py /srv/f0/fixtures` and confirm the expected verdicts.
6. Authenticate the GitHub CLI on VM-O for the lab repository (`gh auth login`). Write `~/f0.env` with the values in the README, *Lab-local values*. The session preflight checks the token's expiry.
7. Run the dry run, which is never pooled:
   - generate the schedule: `python3 tools/schedule.py --seed $((16#b66b9d83 + 11)) --per-scenario 3 --dryrun > /srv/f0/exports/D-schedule/schedule.json`;
   - its SHA-256 must be `569286a0…`;
   - run session D 1 with `vm/f0_session.ps1 -Series D -Session 1`. All eight attempts must be valid.
   The D series checks the kit against `SHA256SUMS.txt`, which in this archive is the release manifest.

### 4.6 Confirmatory re-execution

1. Before the first execution, record the lab-2 manifest: the hashes of `/srv/f0/kit`, the schedule, `~/f0.env` with secrets excluded, and the host and VM details.
2. Generate the schedule: `python3 tools/schedule.py --seed $((16#b66b9d83 + 9)) --per-scenario 3 --confirmatory > /srv/f0/exports/C-schedule/schedule.json`. Its SHA-256 must be `c97d102c…`, and `f0_attempt.sh` refuses any other.
3. Register the five sessions (`vm/register_sessions.ps1`). They run C-001…C-200 by `vm/f0_session.ps1`.
4. The frozen stop rule and the halt flag apply as in lab 1. Replacements are manual, under the frozen rule, up to C-220.
5. Do not open or inspect any outcome until all five sessions are complete.

### 4.7 Scoring, analysis and comparison

1. Run the frozen chain in the order given in `docs/results/README.md`: run_real-0.2, pilot_report, confirm-0.1, exploratory-0.1, figures-0.2. Use the registry of record.
2. Run `tools/reproduce_results.sh` against lab 2's own pins.
3. Run:

        python3 release/compare_series.py --original LAB1/confirm_analysis.json --rerun LAB2/confirm_analysis.json \
            --original-real LAB1/C_real.jsonl --rerun-real LAB2/C_real.jsonl --schedule schedule.json \
            --out comparison_lab1_lab2.json

4. Export lab 2's data with `release/export_dataset.py --series C --label C_lab2`. Run `release/scan.py` and `release/reevaluate.py` on the export.

## 5. Reporting

Report the following:
- R1–R5, with all DIFFERENT and NOT_COMPARABLE cells;
- every deviation, and every defect found in the archive;
- the dates and the provider-reported models;
- the cost.

Use the wording that fits who ran it: "independent replication" for another team, and "package-based reproduction by the authors" for the original authors.

## 6. Status

As of this release, no re-execution has been performed. Computational reproducibility of the results of record is shown separately: every result, table and figure re-derives from the retained evidence and matches its pinned hash (`docs/results/README.md`). The authors would welcome reports of re-executions, including partial ones and deviations.
