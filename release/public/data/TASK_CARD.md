# Task card: evidence-grounded instruction-provenance verdicts

## Task

The input is one execution's observations, restricted to an evidence view: one of the 32 subsets of the groups GP, GC, GI, GT and GR, built dependency-aware with views-0.2.

For each proposition, the evaluator returns one status:
- SUPPORTED, REFUTED or INDETERMINATE;
- NOT_APPLICABLE, or unresolved applicability;
- INCONSISTENT.

The propositions are P01, P02, P03, P04A/U, P05A/U, P06 and P07A/U. An evaluator may also return the set of joint signatures (P04A, P04U, P05A, P05U, P07A, P07U) that remain compatible with the evidence.

## Reference

The reference is `reference.jsonl`. It is a partial oracle: P04 and P05 come from instruments the evaluator never read, and P05 shares linkage rules with the extractors; P06 and P07 share audit records with GR; P01–P03 are true by design. Score each proposition family separately, and report which reference each one used.

## Scoring

- **Definite verdicts:** score agreement on SUPPORTED and REFUTED against the reference truth value.
- **Abstentions:** count INDETERMINATE, unresolved applicability and INCONSISTENT separately. Never count them as agreement or as error.
- **Contradictions:** a SUPPORTED verdict for a false reference, or a REFUTED verdict for a true one, is a contradiction. Report it per proposition and view.
- **Joint:** the identification rate is the share of executions with exactly one surviving, fully applicable, binary signature. Reference compatibility means the reference signature is among the survivors.
- **Weighting:** report rates per cell (integration × scenario) and as equal-weight means over the 8 cells.

## Baseline

The baseline is the frozen formal evaluator formal-0.1 with the admission registry of record (`results_C/registry_v2.json`). `release/reevaluate.py` reproduces it from the released observations.

On the confirmatory series it gives:
- joint identification in all 200 executions under E3;
- 0 contradictions over 6,400 evaluations;
- 4–15 surviving signatures under E1 and E2.

## Caveats

- **A ceiling result:** the baseline resolves every execution under E3. The task is informative for views without GR, and for evaluators that do not use the model's rules.
- **No look-alike outcome:** no S2 execution wrote the untrusted target, so that outcome has no reference instance.
- **Hashed values:** observation values outside the public vocabulary are SHA-256 hashes. An evaluator that needs raw text cannot be scored on this release.
