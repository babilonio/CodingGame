"""Summarize opponent activity against both 42109365 and CR-007 on development only."""
import csv
from pathlib import Path
from statistics import mean
import sys
from report import matches, CFG

data = matches(Path(sys.argv[1]), "dev")["live-Gold"]
games5 = data["42109365"]
games7 = data["cr007"]
writer = csv.writer(sys.stdout, lineterminator="\n")
fields = "oppFirst oppKB oppK oppA oppG oppMulti oppRaid oppIncome".split()
writer.writerow([
    "opponent", "score_42109365", "own_hp_42109365", "enemy_hp_42109365", "giants_42109365",
    "score_cr007", "own_hp_cr007", "enemy_hp_cr007", "giants_cr007",
    "warnings", "faults", *fields,
])
for name in CFG["opponents"]:
    r5 = [v for k, v in games5.items() if k[2] == name]
    r7 = [v for k, v in games7.items() if k[2] == name]
    writer.writerow([
        name,
        round(mean(r["score"] for r in r5), 4),
        round(mean(r["own"] for r in r5), 2),
        round(mean(r["enemy"] for r in r5), 2),
        round(mean(r["G"] for r in r5), 2),
        round(mean(r["score"] for r in r7), 4),
        round(mean(r["own"] for r in r7), 2),
        round(mean(r["enemy"] for r in r7), 2),
        round(mean(r["G"] for r in r7), 2),
        sum(r["warnings"] + r["oppWarn"] for r in r5 + r7),
        sum(min(r["own"], r["enemy"]) < 0 for r in r5 + r7),
        *(round(mean(r[k] for r in r5), 2) for k in fields),
    ])
