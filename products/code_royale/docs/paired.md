# Paired strategy screening

Freeze the evaluation plan and both source files before collecting any results. Get
the current league and rules fingerprint with `python3 -m products.code_royale rules --online`.
Compute source hashes with `sha256sum` on the exact UTF-8 files with LF line endings.
Example plan for one smoke test, with placeholders for the hashes and rules tag:

```json
{
  "rules": "Bronze:<statement-sha256>",
  "baseline_sha256": "<baseline-source-sha256>",
  "candidate_sha256": "<candidate-source-sha256>",
  "min_pairs": 1,
  "min_gain": 0.5,
  "pairs": [
    {
      "game_id": 947218250,
      "seat": 0,
      "opponent": 1860410,
      "options": "seed=2026",
      "baseline": "runs/base.json",
      "candidate": "runs/change.json"
    }
  ]
}
```

Choose eligible original games. Each pair requires two fresh replay reports on
identical options, seat and opponent. Save each report at its declared path.
Use trusted files only. Run `python3 -m products.code_royale paired plan.json` offline
from the repository root. Paths are relative to the working directory. The CLI
writes a JSON decision under `runs/code_royale/` with the manifest hash and hashes of usable
reports. Exit codes are 0 for pass, 1 for fail and 2 for inconclusive.

Each game earns 1 for a win, 0.5 for a draw or 0 for a loss. Each pair contributes
candidate credit minus baseline credit. Historical scores play no part in this metric.

- **PASS** requires all pairs, at least `min_pairs` complete pairs and mean gain
  at least `min_gain` (greater than zero and at most one).
- **FAIL** means a complete screen missed that threshold or a matched candidate
  received a −1 score or an agent error. Such faults take precedence even when
  baseline evidence is missing.
- **INCONCLUSIVE** covers insufficient, missing, mismatched or reused evidence,
  opponent faults, baseline faults and unattributed failures. No pair is silently
  dropped. Original game IDs and all actual replay IDs must be distinct.

The evaluator checks recorded identities and hashes. Independent reviewers must
verify provenance and keep the frozen plan outside the candidate's control.
A pass supports further investigation only. It establishes neither statistical
significance nor approval to release.

## Collecting and reviewing evidence

The replay CLI accepts IDs from `products/code_royale/history.json`. These eight public
targets all use seat 0. For a reviewer-owned cohort, use a separate evaluation
checkout with the same history schema and keep it outside the candidate's control.
Confirm eligibility under the current rules. Run each source revision with
`replay GAME_ID --version cpp --online`, alternating which revision goes first.
The two reports must contain the same authenticated rules fingerprint. A new
ruleset calls for a new plan. Never mix old results with a fresh replay.

The offline screen accepts externally collected reports in the same format.
It requires a numbered initial frame, alternating seats with both outputs, a
complete terminal result, and valid commands from our bot. An unexpected log
format blocks comparison.

Before making a strength claim, define an independent cohort, sample size,
stopping rule and uncertainty analysis. Group related maps and opponents to
avoid counting correlated observations as independent. Keep the screen separate
from the release decision.
