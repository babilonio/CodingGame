"""Exploratory opening comparison on CR-011 development layouts only."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import itertools
from pathlib import Path
import random
import subprocess
import sys
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "w2"))
import cr011_arena as arena

FIXED = ("original", "rush", "economy", "forward")
OPTIONS = FIXED + ("reactive", "intent")
PANEL = ("economic_double_punch", "compact_fortress_boss", "synchronized_producer")
HISTORY = ("ctrl_cr005", "ctrl_cr008", "ctrl_cr010")
OPPONENTS = PANEL + HISTORY


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"source mismatch for {old!r}")
    return text.replace(old, new)


def experiment(tmp):
    # Build temporary copies only. Keep the candidate's path through the original
    # code intact for the control. Vary only the first Knight barracks and order.
    bot = (PROJECT / "r11/candidate.cpp").read_text()
    assert hashlib.sha256(bot.encode()).hexdigest() == "5054a3ae62224a23f34961c2a50e51b6e0129d314453f2f2b6ab38e18334e0b4"
    bot = replace(bot, "namespace crown {", "namespace crown {\nint opening=0;")
    bot = replace(bot, "!firstBuy && turn<15", "opening!=1 && !firstBuy && turn<15")
    bot = replace(bot, "income>=4 || turn>=11 || (enemyBars && income>=2)",
                  """opening==1 && turn<=15 ? (income>=1 || turn>=6) :
                  opening==2 && turn<=15 ? (income>=6 || turn>=14) :
                  (income>=4 || turn>=11 || (enemyBars && income>=2))""")
    bot = replace(bot, "job==Siege?.45:.78", """job==Siege?.45:
                     (opening==3 && !bars && turn<=15 && travel<=460 ? 1.35 : .78)""")
    (tmp / "candidate.cpp").write_text(bot)
    adapter = (PROJECT / "r11/adapter.hpp").read_text()
    # Follow the same public history up to the first real choice. Preserve
    # internal project memory for each policy, then commit to the chosen one.
    adapter = replace(adapter, "    crown::Player bot;", """    crown::Player bot, slower;
    int selected=-1;""")
    adapter = replace(adapter, "        auto o=bot.play(w);", """        auto decide = [&]() {
            const int mode=crown::opening;
            if(mode<4) return bot.play(w);
            crown::Order original, economy;
            if(selected!=2) {
                crown::opening=0;
                original=bot.play(w);
            }
            if(selected!=0) {
                crown::opening=2;
                economy=slower.play(w);
            }
            crown::opening=mode;
            bool planDiff=original.site!=economy.site ||
                          (original.site>=0 && original.job!=economy.job);
            if(selected<0 && (original.action!=economy.action ||
                             original.train!=economy.train || (mode==5 && planDiff))) {
                int mines=0,bars=0;
                for(auto& site:w.sites) if(site.owner==1) {
                    if(site.kind==0) ++mines;
                    if(site.kind==2) ++bars;
                }
                selected=(mines>=2 && bars==0) ? 2 : 0;
            }
            return selected==2 ? economy : original;
        };
        auto o=decide();""")
    (tmp / "adapter.hpp").write_text(adapter)
    runner = (PROJECT / "w2/arena_runner.cpp").read_text()
    # Read a public HP differential after 40 turns. Never supply it to a bot.
    runner = replace(runner, "    while (!game.done()) {", """    int margin=0;
    while (!game.done()) {""")
    runner = replace(runner, "        game.step(orders);", """        game.step(orders);
        if(t<=40) margin=game.q[seat].hp-game.q[1-seat].hp;""")
    runner = replace(runner, "    r.turns = game.turn;", "    r.turns = game.turn;\n    r.margin = margin;")
    runner = replace(runner, "    int exposed_turns = 0;", "    int margin=0;\n    int exposed_turns = 0;")
    runner = replace(runner, '"exposed_turns,survived_horizon,early_death,late_death,"',
                     '"margin,exposed_turns,survived_horizon,early_death,late_death,"')
    runner = replace(runner, " << r.exposed_turns <<", " << r.margin << ',' << r.exposed_turns <<")
    runner = replace(runner, "    std::string candidate;", """    crown::opening=std::stoi(argv[1]);
    ++argv; --argc;
    std::string candidate;""")
    for group, names in (("H2H", HISTORY), ("Panel", PANEL)):
        old = "for (const auto& sp : k" + group + "Specs) {"
        cond = " && ".join(f'std::string(sp.id)!="{name}"' for name in names)
        runner = replace(runner, old, old + " if(" + cond + ") continue;")
    src = tmp / "experiment.cpp"
    src.write_text(runner)
    binary = tmp / "run"
    subprocess.run(["g++", *arena.STRICT, "-I", PROJECT / "w2",
                    '-DCR011_CANDIDATE_HEADER="adapter.hpp"', src, arena.CONTROLS_SRC,
                    "-o", binary], check=True)

    def simulate(job):
        mode, suite, shard = job
        out = subprocess.check_output([binary, str(mode), "--candidate", "external", "--suite", suite,
            "--seeds", arena.DEV_SEEDS, "--profiles", "gold", "--shard", f"{shard}/10"], text=True)
        return mode, list(csv.DictReader(out.splitlines()))

    matches = {}
    jobs = itertools.product(range(len(OPTIONS)), ("panel", "h2h"), range(10))
    with ThreadPoolExecutor(max_workers=10) as pool:
        for i, (mode, rows) in enumerate(pool.map(simulate, jobs)):
            for row in rows:
                key = (row["layout_id"], row["seat"], row["opponent"], mode)
                assert key not in matches
                row["opening"] = OPTIONS[mode]
                matches[key] = row
            if (i+1) % 20 == 0:
                print(OPTIONS[mode], len(matches), flush=True)
    return list(matches.values())


def summarize(path):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    index = {(r["layout_id"], r["seat"], r["opponent"], r["opening"]):r for r in rows}
    layouts = [f"L{i:03d}" for i in range(96)]
    seats = ("0", "1")
    assert len(rows) == len(index) == 1152*len(OPTIONS)
    assert index.keys() == set(itertools.product(layouts, seats, OPPONENTS, OPTIONS))
    # Every unchanged control row must match its frozen development counterpart.
    count = 0
    for suite in ("panel", "h2h"):
        cache = arena.RUNS_DIR / f"r11_dev__{suite}__gold_converged_drift_a_drift_b__external.csv"
        with cache.open() as f:
            for r in csv.DictReader(f):
                if r["profile"] == "gold" and r["opponent"] in OPPONENTS:
                    test = index[r["layout_id"], r["seat"], r["opponent"], "original"]
                    assert all(test[k] == v for k,v in r.items())
                    count += 1
    assert count == 1152
    print("Matching original rows", count)
    for field in ("cand_warnings", "cand_faults", "opp_warnings", "opp_faults", "repeated_failed_projects"):
        print(field, sum(int(r[field]) for r in rows))
    for opt in OPTIONS:
        group = [r for r in rows if r["opening"] == opt]
        print(opt, "repeated projects", sum(int(r["repeated_failed_projects"]) for r in group),
              "mean HP lead by turn 40", round(sum(int(r["margin"]) for r in group)/len(group),3))
    scores = {}
    choices = {}
    for layout, seat in itertools.product(layouts, seats):
        def total(opt, opponents, field):
            return sum(float(index[layout, seat, opp, opt][field]) for opp in opponents)
        for group, other in ((PANEL,HISTORY),(HISTORY,PANEL)):
            # Compare a short snapshot with full games against the opposite pool.
            # Ties prefer original, then rush, economy and forward in that order.
            candidates = {opt:opt for opt in OPTIONS}
            candidates["other40"] = max(FIXED,key=lambda a:total(a, other, "margin"))
            candidates["otherEnd"] = max(FIXED,key=lambda a:total(a, other, "score"))
            candidates["hindsight"] = max(FIXED,key=lambda a:total(a, OPPONENTS, "score"))
            for name,opt in candidates.items():
                choices.setdefault(name,Counter())[opt]+=1
                for opp in group:
                    scores.setdefault(name,{})[layout,seat,opp] = float(index[layout,seat,opp,opt]["score"])
    def mean(seq):
        return sum(seq)/len(seq)
    rng = random.Random(901)
    samples = [rng.choices(layouts,k=len(layouts)) for _ in range(10000)]
    for name,data in scores.items():
        diff = {k:v-scores["original"][k] for k,v in data.items()}
        paired = {layout:mean([diff[layout,s,o] for s,o in itertools.product(seats, OPPONENTS)]) for layout in layouts}
        ci = sorted(mean([paired[i] for i in group]) for group in samples)
        print(name, sum(data.values()), round(100*mean(data.values()),2),
            "delta, 95% interval",*[round(x*100,2) for x in (mean(diff.values()),ci[249],ci[9749])],
            "scores by opponent",*[round(100*mean([v for k,v in data.items() if k[2]==o]),2) for o in OPPONENTS],choices[name])
    # Each reactive trajectory must have exactly the visible outcomes of one
    # of the two fixed policies, though their private project logs may differ.
    for variant in ("reactive", "intent"):
        for k in scores[variant]:
            assert any(all(index[(*k, variant)][field] == index[(*k, opt)][field]
                           for field in ("own_score","opp_score","turns","margin","k_purchases"))
                       for opt in ("original", "economy"))
    for opp in OPPONENTS:
        group = [k for k in scores["original"] if k[2]==opp]
        print(opp, "non-wins, alternative wins",
            sum(scores["original"][k]<1 for k in group),
            sum(scores["original"][k]<1 and max(scores[a][k] for a in FIXED)==1 for k in group))


if __name__ == "__main__":
    assert len(arena.verify_split_integrity("dev", arena.DEV_SEEDS)) == 96
    with tempfile.TemporaryDirectory() as folder:
        result = experiment(Path(folder))
    assert len(result)==1152*len(OPTIONS)
    output = arena.RUNS_DIR.parent / "research/openings.csv"
    output.parent.mkdir(exist_ok=True, parents=True)
    with output.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=result[0].keys())
        writer.writeheader()
        writer.writerows(result)
    summarize(output)
