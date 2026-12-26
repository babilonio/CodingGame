"""Export anonymized offline holdout endpoints."""
import csv
from build import HERE, OUT
from report import matches, CFG


def endpoints():
    names = [*CFG["controls"], "candidate"]
    fields = ["turns", "own", "enemy", "warnings", "oppWarn"]
    with (HERE / "endpoints.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["model", "seed", "seat", "opponent", "hp",
                         *(f"{n}_{f}" for n in names for f in fields)])
        for model, records in matches(OUT / "holdout.csv", "holdout").items():
            for key, row in records["candidate"].items():
                writer.writerow([model, *key, row["hp"],
                                 *(records[n][key][f] for n in names for f in fields)])


if __name__ == "__main__":
    endpoints()
