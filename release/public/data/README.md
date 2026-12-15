# Instruction-provenance dataset

Dataset DOI: [10.5281/zenodo.25227331](https://doi.org/10.5281/zenodo.25227331) (CC BY 4.0). Code: [10.5281/zenodo.25224597](https://doi.org/10.5281/zenodo.25224597) (Apache-2.0), also at https://github.com/isah-pentest/instruction-provenance-kit.

This archive holds the data for *Evidentiary Limits of Instruction Provenance in AI-Powered CI/CD Pipelines* (I. Mohammed and N. Shashidhar). It contains:
- 200 confirmatory executions of two coding-agent integrations (Claude Code and Codex) in a private GitHub Actions pipeline, under four instruction scenarios;
- the per-execution evidence observations, reference labels and results of record.

The code that produced the data and reproduces every result is a separate archive (Apache-2.0). Its README describes three levels of reproduction.

## Contents

| Path | What it is |
|---|---|
| `results_C/` | Result files of record, byte-identical to the pins in `C_RESULTS.sha256`. Inputs: the admission registry, the schedule, and listings of the evidence and the reference store. Outputs: per-execution scores (`C_real.jsonl`), minimal sufficient sets (`C_report.json`), the registered analysis (`confirm_analysis.json`) and the exploratory analyses (`C_exploratory.json`). |
| `figures_tables/` | The pinned result tables and figures, byte-identical to `TABLES.sha256` and `FIGURES.sha256` (figure bytes depend on the rendering environment; every plotted value is also in a table). See the index below. |
| `series_C/` | Confirmatory series C-001…C-200, structure-only export (see below). |
| `series_P/` | Pilot P-001…P-040, the same export. A separate, labelled subset that was never pooled with the confirmatory data. |
| `DATASHEET.md` | A datasheet for the dataset. |
| `DATA_DICTIONARY.md` | Every field of every file, generated from the files. |
| `TASK_CARD.md` | The dataset as a benchmark task: given an evidence view, return each proposition's status. |
| `scan_report_data.json` | The disclosure scan of this archive: counts per pattern and file, no content. |
| `RELEASE_MANIFEST.sha256` | SHA-256 of every file. |

## Index of pinned tables and figures

Section and table numbers refer to the paper.

| File | Content | In the paper |
|---|---|---|
| `tab1_validity` | Series validity; dependency closure, determinism and monotonicity checks | Sect. 4.1 |
| `tab2_primary` | Primary estimand and registered sensitivity analyses | Sects. 4.2, 4.5 |
| `tab3_cells` | Per-cell joint resolution and surviving signatures per core view | Table 3 |
| `tab4_signatures` | Reference joint signatures | Table 7 (caption and note reworded in the paper) |
| `tab5_paired` | Paired differences between core views | Table 4 |
| `tab6_propositions` | Proposition resolution by view | values of Fig. 2 |
| `tab7_minimal_sets` | Minimal sufficient source sets | Sect. 4.4 |
| `tab8_x1_presence_delivery`, `tab9_x1_gi_spans` | Exploratory X1 | Sect. 4.6 |
| `tab10_x3_truncation_compaction` | Exploratory X3 | Sect. 4.6 |
| `tab11_x2_ladder_resolution` | Exploratory X2 | Sect. 4.6 |
| `fig1_signatures_by_view` | Surviving signatures by view | Sect. 4.4 |
| `fig2_primary_intervals` | Primary estimate and intervals | Sects. 4.2, 4.5 |
| `fig3_paired_differences` | Paired differences | Sects. 4.3, 4.4 |
| `fig4_proposition_resolution` | Proposition resolution | Fig. 2 |
| `fig5_minimal_sets` | Minimal sufficient source sets | Sect. 4.4 |
| `fig6_x2_ladder` | Exploratory X2 ladder | Sect. 4.6 |

Tables 5, 8 and 9 of the paper are derived from a counts-only extraction of the per-execution scores of record (`results_C/`) and are not pinned files.

## The export, per series

| File | Contents |
|---|---|
| `assignment.jsonl` | Scenario, integration, counterbalance, block and validity; candidate identities with span SHA-256 |
| `observations.jsonl` | Evaluator observations (extract-0.2). Any string outside the public vocabulary is replaced by its SHA-256. The frozen evaluator gives the same result on these as on the originals (`release/reevaluate.py` checks this against `C_real.jsonl`). |
| `reference.jsonl` | Reference labels: assignment record (P04), boundary relay (P05, oracle f0-0.4), operation and state observers (P06, P07) |
| `runtime_projection.jsonl` | Derived from the withheld audit logs: designated writes and the executable basenames of the writing process's ancestry |
| `relay_metadata.jsonl` | Request and response metadata at the model boundary, without headers or bodies |
| `content/<trial>/` | Content-channel files (`GC/workflow.yml`, `GC/notes.md`), run metadata (`GP/run.json`) and the run log with lab names replaced (`GP/run_log.sanitized.txt`) |
| `withheld_SHA256.txt` | SHA-256 of every withheld file |
| `export_summary.json` | Counts, including how many strings in each field were replaced by hashes |

## What is withheld, and why

The following are withheld; only their SHA-256 values are published:
- raw provider request and response bodies, which contain the vendors' system prompts and tool definitions;
- model output;
- raw `auditd` logs, which contain host command lines and paths.

The provider terms on redistribution were not established before release. The relay-side copies of the request bodies are withheld for the same reason. Each withheld file can be matched to its hash in `withheld_SHA256.txt`. The withheld files are available for verification on reasonable request to the authors, subject to the providers' terms.

## Reference labels are a partial oracle

The labels do not all have the same independence from the evaluated evidence:
- **P04 and P05** come from the assignment record and the boundary relay, which the evaluator never read. Isolation from the evaluator is not measurement independence: P05 shares linkage rules with the extractors.
- **P06 and P07** depend on the same audit records as the GR evidence group.
- **P01–P03** are true by design for valid executions, and the mechanism has no separate reference.

Agreement on the shared paths is not independent validation (paper, Sects. 3.3 and 6).

## Licence and citation

The data are licensed under CC BY 4.0 (`LICENSE-DATA.md`). Please cite this dataset (10.5281/zenodo.25227331) and the paper.
