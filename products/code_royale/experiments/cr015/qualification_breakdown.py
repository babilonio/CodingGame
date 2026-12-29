"""Reproduce Gold qualification counts from verified private rows."""
import json

import qualify as v
from breakdown import breakdown as validation_breakdown


def breakdown():
    report = v.read(v.RESULT)
    v.require(report["split"] == "final_qualification"
              and report["validation_sha256"] == v.sha(v.VALIDATION),
              "qualification binding mismatch")
    return validation_breakdown(v)


if __name__ == "__main__":
    print(json.dumps(breakdown(), indent=2))
