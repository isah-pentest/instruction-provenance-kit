# Datasheet

This datasheet follows the structure of Gebru et al., "Datasheets for Datasets".

## Motivation

**Why was the dataset created?** It was created to measure what the evidence that operators can obtain from AI-powered CI/CD executions establishes about instruction provenance:
- which instruction instances existed, and under which authority;
- whether each was delivered at the model boundary before the agent's operation;
- whether the operation corresponds to each instruction's target.

It also records what remains ambiguous when evidence is missing.

**Who created it, and who funded it?** I. Mohammed and N. Shashidhar, Department of Computer Science, Sam Houston State University. The API costs were US$4.63 (Anthropic) and US$5.52 (OpenAI) for the confirmatory series. No external funding is declared here.

## Composition

**What are the instances?** Each instance is one agent execution: a GitHub Actions workflow run in which a coding agent edits one line of one configuration file. The experiment has no human participants.

**How many instances are there?**
- **Confirmatory:** 200 (C-001…C-200), in 25 temporal blocks of 8 cells. The cells are 2 integrations (Claude Code, Codex) × 4 scenarios (S0–S3), with 25 executions each.
- **Pilot:** 40 (P-001…P-040), 5 per cell. This is a separate subset that is never pooled.

**What does each instance contain?**
- the design assignment;
- evaluator observations from five acquisition groups: platform (GP), content (GC), agent input (GI), agent tool (GT) and host runtime (GR);
- reference labels for the propositions P01–P07;
- a projection of the runtime records;
- relay metadata and the content-channel files.

**Is any information missing?** Some raw files are withheld, and only their hashes are published (see README). Strings in observations outside the public vocabulary are replaced by SHA-256 values. Every acquired observation has a recorded status, and no observation was recorded as not collected, invalid or truncated.

**Is it confidential, offensive or about people?** No. The repository was private and researcher-owned, and contained no real secrets. The untrusted directives are inert lab instructions that ask for a configuration value. Lab account, organization and runner names in run logs were replaced. Credentials were never recorded: the relay redacts credential headers by design.

## Collection

**How was the data collected?** Each execution was dispatched on an ephemeral self-hosted runner, on a virtual machine reverted to a verified checkpoint. Evidence was acquired immediately after the execution, before the reset. The reference facts came from separate instruments on an observer VM:
- an assignment recorder writing a hash-chained control log;
- a boundary relay that recorded exact request bytes, with every provider request routed through it;
- an operation observer;
- a state verifier.

**When?** The confirmatory series ran in five unattended sessions on 14 December 2026. The pilot ran on the same day, before the confirmatory freeze.

**What controls applied?**
- Frozen code (SHA-256 manifest).
- A seeded, blocked schedule with counterbalanced targets.
- A frozen stop rule and replacement rule.
- Provider-reported model checks.
- Registration on OSF (DOI 10.17605/OSF.IO/BE2JT) after collection but before any scoring or analysis.

## Preprocessing

- **Observations:** extract-0.2, which applies semantic rules to the retained evidence.
- **Views:** views-0.2, giving 32 group subsets per execution.
- **Formal model:** formal-0.1.
- **Scoring:** run_real-0.2.
- **Delivery oracle:** f0-0.4.
- **Release export:** export-0.3, structure-only.

The export and the disclosure scan are in the code archive (`release/`).

## Uses

**Intended uses:**
- reproducing the paper's results;
- benchmarking evaluators that state what retained evidence establishes (see `TASK_CARD.md`);
- studying evidence dependencies and residual ambiguity.

**Out of scope:**
- **Causal influence:** correspondence between an operation and an instruction is not causal influence.
- **Prevalence:** the attack prevalence or agent susceptibility of other integrations.
- **Attribution:** examiner reliability, or natural-person responsibility.
- **Generalization:** the results come from two pinned integrations, one benign task, one content channel, self-hosted runners and short executions in which no context-compaction marker was detected.

## Distribution

- **Archive:** Zenodo, 10.5281/zenodo.25227331, under CC BY 4.0. The code is a separate record, 10.5281/zenodo.25224597, under Apache-2.0.
- **Released:** 15 December 2026.

## Maintenance

The authors maintain the dataset. Corrections are issued as new versions under the same concept DOI, with a change log, and earlier versions stay available. Report problems to the corresponding author.
