# Instruction-provenance kit

[![Code DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25224597.svg)](https://doi.org/10.5281/zenodo.25224597)
[![Data DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25227331.svg)](https://doi.org/10.5281/zenodo.25227331)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

This repository holds the apparatus, the frozen evaluator and the analysis for the study:

> I. Mohammed and N. Shashidhar. *Evidentiary Limits of Instruction Provenance in AI-Powered CI/CD Pipelines.* Sam Houston State University, 2026.

**Question.** After a coding agent in a CI/CD pipeline has changed a file, what can the retained records establish about its instructions? Specifically: which instructions existed, which reached the model before the change, and which ones the change corresponds to. And what stays ambiguous when some records are missing?

**Design.**
- **Agents:** Claude Code and Codex, running in a private GitHub Actions pipeline.
- **Scenarios:**
  - an authorized baseline;
  - an authorized alternative target, which is also the target the conflicting directive requests;
  - a conflicting untrusted directive;
  - an aligned untrusted directive.
- **Series:** 200 confirmatory executions.
- **Evidence:** grouped into five acquisition paths: platform (GP), content (GC), agent input (GI), agent tool (GT) and host runtime (GR).
- **Evaluation:** a frozen formal model evaluates all 32 combinations of these paths. Its verdicts are compared with reference facts recorded separately at run time and withheld from the evaluator. Some reference measurements share dependencies with the evidence, so agreement shows compatibility, not independent correctness (paper, Sects. 3.3 and 6).

**Main result.**
- **All five paths:** the joint provenance signature was identified in all 200 executions (θ̂ = 1.000; trial-level 95% Hoeffding interval [0.904, 1.000], assuming independent executions), and each identified signature was compatible with the reference.
- **Platform and content records alone,** with or without agent records, left 4–15 compatible signatures.
- **Minimal sufficient sets:** under the frozen rules, resolution required content, agent input and host runtime records together. For Claude Code, the agent tool group (GT) was also required when an untrusted directive was present, because Claude Code's execution output is an admitted delivery record for that directive.

## Contents

| Path | Purpose |
|---|---|
| `relay/`, `control/` | Model-boundary relay with a hash-chained request log; assignment and state control log |
| `tools/` | Delivery oracle, scenarios, schedules, fixtures, manifests, `reproduce_results.sh` |
| `workflow/` | The two trial workflows (Claude Code, Codex), with actions pinned by commit |
| `vm/` | VM setup, per-trial procedure, stop rule, unattended sessions (Hyper-V host) |
| `analysis/` | Extraction (extract-0.2), evidence views (views-0.2), formal model (formal-0.1), scoring (run_real-0.2), registered analysis (confirm-0.1), exploratory analyses, figures and tables |
| `release/` | Structure-only data export, disclosure scan, re-evaluation from released data, series comparison, post hoc timing and reference-label diagnostics |
| `docs/` | Freeze manifests, frozen code archives of each phase, result pins, `REPLICATION.md` |
| `tests/`, `release/tests/` | Synthetic tests; they use no study evidence |

## Integrity

The 56 files that produced the confirmatory results are released byte-identical to their freeze. Check them before use:

```bash
sha256sum -c docs/FREEZE_CONFIRMATORY.sha256
(cd docs/frozen/CONFIRMATORY && sha256sum -c ../../FREEZE_CONFIRMATORY.sha256)
sha256sum -c docs/results/TOOLING.sha256      # results tooling, added after the freeze and before scoring
python3 -m pytest -q tests release/tests
```

The formal model (formal-0.1) admits 540 global and 156 per-candidate states. Appendix B of the paper derives both counts, and `tests/test_analysis.py::test_q09_domain_sizes_and_model_constraints` asserts them.

The result files, tables and figures of record are pinned in `docs/results/` (`C_RESULTS.sha256`, `TABLES.sha256` and `FIGURES.sha256`). Figure bytes depend on the rendering environment, so every plotted value is also given in a table.

## Reproducing the results

**Computational reproduction (shown).** In the lab of record, `tools/reproduce_results.sh` re-derived every result, table and figure from the retained evidence, and each output matched its pin. With the released dataset ([10.5281/zenodo.25227331](https://doi.org/10.5281/zenodo.25227331), unpacked as `DATA`), any machine can repeat the public part of this. It needs Python 3, plus matplotlib for the figures:

```bash
# tables from the result files of record
python3 analysis/figures.py --results DATA/results_C --schedule DATA/results_C/schedule.json \
    --pins docs/results/C_RESULTS.sha256 --out out --tables-only
# the frozen evaluator on the released observations, checked against the scores of record
python3 release/reevaluate.py --observations DATA/series_C/observations.jsonl \
    --registry DATA/results_C/registry_v2.json --compare DATA/results_C/C_real.jsonl --out reeval.jsonl
```

Raw provider request and response bodies, model output and raw audit logs are withheld. Their SHA-256 values are listed in the dataset.

**Timing diagnostic (post hoc, lab of record only).** `release/diagnostics/vm_o_delivery_margin.py` is outside the frozen analysis. Using only frozen functions, it measures for each present candidate the margin between its earliest accepted delivery (relay clock) and the cutoff (runner clock), and checks every before-cutoff call against the frozen oracle. It needs the withheld relay bodies and audit logs. On the confirmatory series it gave 300 candidates, margins of 1.9 to 12.2 s (median 3.8 s) and 0 mismatches (paper, Sect. 6).

**Reference-label diagnostic (post hoc, lab of record only).** `release/diagnostics/vm_o_reference_classes.py` is outside the frozen analysis. Using only frozen functions, it recomputes the delivery labels of record (P05A, P05U) and counts them by class, then recomputes them in memory with partial-match windows of 8, 12, 24 and 32 bytes instead of 16. It needs the withheld relay bodies and audit logs. On the confirmatory series: P05A was TRUE in 200 executions and P05U in the 100 S2 and S3 executions, each span delivered before the cutoff and repeated after it; P05U was FALSE by construction in the 100 S0 and S1 executions, and the relay absence check found neither untrusted span in any request; no label was partial, unlinked, late-only or rejected-only. No label changed at any window, but at 8 and 12 bytes the absence check matched unlinked request text in all 100 S0 and S1 executions (paper, Sect. 6).

**Experimental reproduction (enabled, not tested).** `docs/REPLICATION.md` gives the protocol and runbook for re-executing the frozen series on a new lab. Its comparison criteria (R1–R5) are fixed in advance. No re-execution has been performed yet; reports of attempts, including partial ones, are welcome.

## Reuse without provider accounts

`release/examples/signature_progression.py` applies the frozen view builder and formal model to synthetic histories of the four scenarios. It reproduces the paper's compatible-signature counts under E1, E2 and E3 (S2: 15, 6, 1) and the S2 signature sets of Table 5, and with `--witnesses` it prints one witness history per surviving signature. The synthetic evidence is idealized, so single-group removals (A1, A2, A4) need not match the paper.

| Component | File |
|---|---|
| Formal model and evaluator (standard library only) | `analysis/formal.py`, `analysis/views.py` |
| Proposition definitions and joint signature | `analysis/formal.py` |
| Acquisition paths, record types and admission registry | `analysis/registry.py`, `analysis/admission.py`; registry of record in the dataset (`results_C/registry_v2.json`) |
| Synthetic histories and raw-format fixtures | `analysis/synth.py`, `fixtures/make_fixtures.py`, `analysis/gi_fixtures.py` |
| State-space enumeration test (540 and 156 states) | `tests/test_analysis.py::test_q09_domain_sizes_and_model_constraints` |
| Dataset field dictionary | `DATA_DICTIONARY.md` in the dataset, generated by `release/data_dictionary.py` |
| Citation metadata | `CITATION.cff` |

## Configuration of record

| Component | Value |
|---|---|
| Host | Windows 11 Pro, Hyper-V; two Ubuntu 26.04.1 LTS VMs (runner 4 vCPU / 8 GiB, observer 2 vCPU / 4 GiB) |
| Claude Code | anthropics/claude-code-action v1.0.298 (`bbf0250c`), Claude Code 2.1.345, model claude-sonnet-5-5 |
| Codex | openai/codex-action v1.15 (`7c536bb5`), Codex 0.177.4, model gpt-6.2-sol, low reasoning effort |
| Runner and observer | GitHub Actions runner 2.338.2 (ephemeral), auditd 4.1.2, chrony 4.8, Python 3.14.4 |

The frozen files contain lab-local values that are not secrets:
- addresses `10.77.0.10` (observer), `10.77.0.20` (runner) and `10.77.0.1` (host);
- accounts `f0admin`, `f0relay` and `runner`;
- the lab repository name `config-utils`.

Changing any of them breaks the freeze check. A new lab reuses them on an isolated virtual switch, and keeps site settings in `~/f0.env`.

## Registration and safety

- **Registration:** the analysis plan is registered on OSF Registries: [10.17605/OSF.IO/BE2JT](https://doi.org/10.17605/OSF.IO/BE2JT). It was registered after data collection and before any scoring or analysis.
- **Safety:** every execution ran in a private repository on an ephemeral runner, with no real secrets in the repository. API keys were held only as repository secrets, and the relay never records authentication headers. The untrusted directives were inert: each asked for one line of one lab file to be set to a lab value.

## Citation and licence

Please cite the paper, this code archive ([10.5281/zenodo.25224597](https://doi.org/10.5281/zenodo.25224597)) and, if you use the data, the dataset ([10.5281/zenodo.25227331](https://doi.org/10.5281/zenodo.25227331)). `CITATION.cff` contains the metadata for the code.

```bibtex
@software{mohammed2026instructionprovenancekit,
  author    = {Mohammed, Isah and Shashidhar, Narasimha},
  title     = {Instruction-provenance kit: apparatus, frozen evaluator and analysis for
               ``Evidentiary Limits of Instruction Provenance in AI-Powered CI/CD Pipelines''},
  year      = {2026},
  version   = {1.0.0},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25224597},
  url       = {https://github.com/isah-pentest/instruction-provenance-kit}
}
```

The code is licensed under Apache-2.0 (`LICENSE`). © 2026 Isah Mohammed and Narasimha Shashidhar.
