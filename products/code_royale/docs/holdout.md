# Private scenario checks

A reviewer can supply a JSON file outside the checkout after the candidate has
been frozen. Set `candidate_sha256` to the hash of the actual executable being
tested, or of the Python script when using a Python candidate. This is different
from the source hash used in the online replay reports.

```sh
make build
sha256sum build/code_royale/bot
python3 -m products.code_royale check --mode strategy --holdout /path/to/private.json
```

The example below illustrates the format with a public smoke test. Use independently
chosen states and expected actions for evaluation. Each input must contain the map
and exactly one turn, starting with the number of sites.

```json
{
  "candidate_sha256": "<replace with the executable digest>",
  "cases": [
    {
      "input": "1\n0 100 200 70\n80 0\n0 100 3 2 0 0 0\n2\n100 300 0 -1 25\n1720 800 1 -1 25\n",
      "expected": ["WAIT", "TRAIN 0"]
    }
  ]
}
```

The validator rejects a mismatched hash, empty suite, duplicate inputs, malformed
rows or invalid expected orders as inconclusive. The reviewer owns physical
plausibility and strategic correctness. After the public checks pass, the validator
runs each private case once in a new process. It saves the suite digest, counts and
a zero-based failure index when applicable. It omits private inputs and expected
orders from the report. Keep the original file to reproduce the verdict.

This is a separation of responsibilities. A candidate can see inputs on stdin and
runs with the permissions of its parent. Use trusted candidates or provide separate
isolation. After disclosing a case to developers, retire it to regression coverage
and refresh the holdout before testing the next hypothesis.
