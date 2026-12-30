"""Reproduce the sanitized aggregate, offline. Run as a script from the repo root."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import count, groupby, takewhile
import json
import re
from math import comb, dist
from statistics import mean, median
import subprocess
import sys

from cohort import HERE, ROOT, RELEASE, cohort, sample, path, check, verify

sys.path.insert(0, str(HERE.parent / "cr011/w0/forensics"))
from parse_replays import parse_log_commands, attribute_purchases, infer_purchase_types

BINARY = ROOT / "build/cr018/reconstruct"
TURNS = (20, 40, 80, 150, 180, 220, 250)
PROFILES = ("gold", "converged", "drift_a", "drift_b")
FIELDS = "hp income paid mines demolished exhausted converted towers wall repairs cover bars bought warnings hits".split()
SIDES = ("own", "enemy")


def avg(a):
    values = list(a)
    return round(mean(values), 3) if values else None


def seat_analysis(rows):
    by_id = defaultdict(lambda: [[], []])
    for r in rows:
        by_id[r["opponent_id"]][r["seat"]].append(r)
    shared = [pair for pair in by_id.values() if all(pair)]
    out = dict(opponents=len(by_id), shared=len(shared),
               shared_games=[sum(len(x[s]) for x in shared) for s in (0, 1)])
    for name, indicator in (("wins", lambda r: r["result"] == "win"),
                            ("deaths", lambda r: r["own_score"] == 0)):
        # Exact two-sided conditional test. Within each opponent, distribute
        # successes across fixed seat counts. Convolve the seat-1 totals.
        pmf = {0: 1.0}
        observed = 0
        rates = [[], []]
        for pair in shared:
            n0, n1 = map(len, pair)
            hits = [sum(map(indicator, group)) for group in pair]
            total = sum(hits)
            observed += hits[1]
            for s in (0, 1):
                rates[s].append(hits[s]/len(pair[s]))
            updated = defaultdict(float)
            for k in range(max(0, total-n0), min(n1, total)+1):
                prob = comb(n1,k)*comb(n0,total-k)/comb(n0+n1,total)
                for j, p in pmf.items():
                    updated[j+k] += p*prob
            pmf = updated
        expected = sum(k*p for k, p in pmf.items())
        p = sum(v for k, v in pmf.items() if abs(k-expected) >= abs(observed-expected)-1e-10)
        out[name] = dict(equal_opponent_means=list(map(avg,rates)),
                         seat1_observed=observed, seat1_expected=round(expected,3),
                         conditional_p=round(p,4))
    return out


def series(rows):
    d = {s: [r for r in rows if r["seat"] == s] for s in (0, 1)}
    by_seat = {}
    for s, group in d.items():
        stats = Counter(r["result"] for r in group)
        stats.update(deaths=sum(r["own_score"] == 0 for r in group),
                     early=sum(r["own_score"] == 0 and r["turns"] <= 100 for r in group),
                     hp_losses=sum(r["result"]=="loss" and r["turns"]==250 for r in group),
                     close=sum(1<=r["gap"]<=10 and r["turns"]==250 for r in group))
        by_seat[s] = dict(stats)
    return dict(n=len(rows), seats=by_seat, results=Counter(r["result"] for r in rows),
                endings=Counter(r["ending"] for r in rows),
                hp_loss_margins=Counter(r["gap"] for r in rows if r["gap"]>0 and r["turns"]==250),
                comparison=seat_analysis(rows))


def simulate(game, row):
    seed = int(game["game_options"].removeprefix("seed="))
    data = f"{seed} {row['seat']} {row['turns']}\n"
    data += "".join("\n".join(f["stdout"].splitlines()[:2])+"\n" for f in game["frames"][1:])
    lines = iter(subprocess.check_output([BINARY], input=data, text=True).splitlines())
    profiles = {}
    for expected in PROFILES:
        name, hp = next(lines).split()
        check(name == expected, "profile mismatch")
        if name == "gold":
            xy = [tuple(map(float, next(lines).split())) for _ in range(24)]
        timeline = []
        for line in lines:
            if line == "end":
                break
            match, flip, train, bug, fan, project, oriented, *v = map(int,line.split())
            sides = [dict(zip(FIELDS, v[i:i+len(FIELDS)], strict=True))
                     for i in (0, len(FIELDS))]
            timeline.append((match, flip, train, bug, fan, project, oriented, sides))
        profiles[name] = timeline
    return profiles, xy, int(hp), seed % (1<<48)


def commands(log, seat, xy):
    cmds = log["commands"][seat]
    accepted = attribute_purchases({0: cmds, 1: []}, {0: log["warnings"][seat], 1: []})
    buys = infer_purchase_types(log["commands"], seat, accepted["valid"])
    units = [(b["turn"], b["build_type"].split("-")[-1], b["site"]) for b in buys]
    kinds = Counter(k for _, k, _ in units)
    late = Counter(k for t, k, _ in units if t>180)
    towers = list(dict.fromkeys(c["site"] for c in cmds if c["build"]=="TOWER"))
    triangle = [xy[i] for i in towers[:3]]
    compact = len(triangle)==3 and max(dist(a,b) for a in triangle for b in triangle)<=400
    knights = [(t, i) for t, k, i in units if k=="KNIGHT"]
    times = Counter(t for t, _ in knights)
    def first(kind):
        return next((t for t, c in zip(count(1), cmds) if c["build"] == kind), None)

    moves = [c["action"]=="MOVE" for c in cmds]
    return dict(knights=kinds["KNIGHT"], archers=kinds["ARCHER"], giants=kinds["GIANT"],
                unknown=kinds["UNKNOWN"], ambiguous=sum(b["type_ambiguous"] for b in buys),
                ambiguous_giants=sum(b["type_ambiguous"] and b["build_type"]=="BARRACKS-GIANT"
                                     for b in buys),
                ambiguous_archers=sum(b["type_ambiguous"] and b["build_type"]=="BARRACKS-ARCHER"
                                      for b in buys),
                rejected=accepted["rejected_requested_ids"], late=len([1 for t,_,_ in units if t>180]),
                late_knights=late["KNIGHT"], late_giants=late["GIANT"], late_archers=late["ARCHER"],
                paid_proxy=sum({"KNIGHT":80,"ARCHER":100,"GIANT":140}.get(k,0) for _,k,_ in units),
                first_k_build=first("BARRACKS-KNIGHT"), first_tower=first("TOWER"),
                first_train=units[0][0] if units else None, last_train=units[-1][0] if units else None,
                mines=sum(c["build"]=="MINE" for c in cmds), towers=sum(c["build"]=="TOWER" for c in cmds),
                mine_sites20=len({c["site"] for c in cmds[:20] if c["build"]=="MINE"}),
                k_sites=len(set(i for _,i in knights)), moves=sum(moves),
                longest=max((len(list(g)) for k,g in groupby(moves) if k),default=0),
                compact=compact, burst=any(n>=2 for n in times.values()),
                early_burst=any(t<=40 and n>=2 for t,n in times.items()),
                double=len(knights)>=2 and knights[1]==(knights[0][0]+5,knights[0][1]),
                early_k=sum(t<=40 for t,_ in knights),
                giant_chain=any(k=="GIANT" and any(t<=u<=t+15 for u,_ in knights)
                                for t,k,_ in units), late_giant=bool(late["GIANT"]),
                mine_open=len({c["site"] for c in cmds[:20] if c["build"]=="MINE"})>=3,
                fast_k=bool(knights and knights[0][0]<=8),
                no_follow=sum(k=="GIANT" and not any(t<=u<=t+15 for u,_ in knights)
                              for t,k,_ in units),
                wall_orders=sum(c["build"]=="TOWER" for c in cmds)>=100,
                move_heavy=mean(moves)>=0.6)


def read(row):
    g = json.loads(path(row).read_bytes())
    verify(row, g)
    parsed = parse_log_commands(g, row["seat"])
    models, xy, hp, key = simulate(g,row)
    actions = [commands(parsed,s,xy) for s in (row["seat"],1-row["seat"])]
    metrics = json.loads(row["metrics"])
    for key in ("moves", "mines", "towers"):
        check(actions[0][key] == metrics[key], "command count mismatch")
    check(actions[0]["longest"] == metrics["max_move_streak"], "streak mismatch")
    return dict(**row, models=models, actions=actions, hp=hp, key=key)


def summarize_actions(group, i):
    sides = [g["actions"][i] for g in group]
    output = {"totals":{}, "timing_median":{}, "games":{}, "means":{}}
    for key in sides[0]:
        vals = [d[key] for d in sides if d[key] is not None]
        if key.startswith(("first_", "last_")):
            output["timing_median"][key] = [median(vals) if vals else None,len(vals)]
        elif isinstance(vals[0],bool):
            output["games"][key] = sum(vals)
        elif key in ("moves","longest","k_sites","mine_sites20","paid_proxy","mines","towers"):
            output["means"][key] = avg(vals)
        else:
            output["totals"][key] = sum(vals)
    for k in ("archers","giants","late","late_knights","knights"):
        output["games"][k] = sum(d[k]>0 for d in sides)
    output["games"]["three_giants"] = sum(d["giants"]>=3 for d in sides)
    output["games"]["multi_site_knights"] = sum(d["k_sites"]>=2 for d in sides)
    return output


def diagnostics(group):
    lines = [g["models"]["gold"] for g in group]
    prefix = [sum(1 for _ in takewhile(lambda x: x[0], v)) for v in lines]
    return dict(matching_prefix_turns=sum(prefix), turns=sum(map(len,lines)), median_matching_prefix=median(prefix),
                matched_through_20=sum(x>=20 for x in prefix),
                rotation_action_changes=sum(x[1] for v in lines for x in v),
                rotation_changes_t1_25=sum(x[1] for v in lines for x in v[:25]),
                rotation_train_changes=sum(x[2] for v in lines for x in v),
                nearest_omissions=sum(x[3] for v in lines for x in v),
                rotation_changes_shifted_fan=sum(x[4] for v in lines for x in v),
                rotation_changes_reversed_directions=sum(x[6] for v in lines for x in v),
                rotation_changes_t1_15=sum(x[1] for v in lines for x in v[:15]),
                rotated_move_goal_changes_t1_15=sum(x[5] for v in lines for x in v[:15]),
                rotation_changes_matching_prefix=sum(x[1] for n,v in zip(prefix,lines) for x in v[:n]))


def model_summary(group, profile):
    timelines = [g["models"][profile] for g in group]
    final = [tuple(s["hp"] for s in v[-1][-1]) for v in timelines]
    exact = [len(v)==g["turns"] and (a,b)==(g["own_score"],g["enemy_score"])
             for g,v,(a,b) in zip(group,timelines,final)]
    out = dict(exact=sum(exact), stopped_short=sum(len(v)<g["turns"] for g,v in zip(group,timelines)),
               mean_abs_hp_pair_error=avg(abs(a-g["own_score"])+abs(b-g["enemy_score"])
                                         for g,(a,b) in zip(group,final)),
               sign_match=sum((a>b)-(a<b)==(g["gap"]<0)-(g["gap"]>0)
                              for (a,b),g in zip(final,group)))
    out["snapshots"] = {}
    for t in TURNS:
        sample = [v[t-1][-1] for v in timelines if len(v)>=t]
        if sample:
            out["snapshots"][t] = dict(n=len(sample), **{
                k:[avg(e[i][k] for e in sample) for i in range(2)]
                for k in ("hp","income","mines","towers","wall","bars")})
    out["events_per_game"] = {k:[avg(sum(x[-1][i][k] for x in v) for v in timelines)
                                  for i in range(2)]
                              for k in ("demolished","exhausted","converted","repairs","paid","warnings")}
    out["first_barracks_median_n"] = []
    for i in range(2):
        times = [next(j for j,x in zip(count(1), v) if x[-1][i]["bars"])
                 for v in timelines if any(x[-1][i]["bars"] for x in v)]
        out["first_barracks_median_n"].append([median(times) if times else None,len(times)])
    out["t40_n"] = sum(len(v)>=40 for v in timelines)
    out["knight_hits_t1_40"] = [avg(sum(x[-1][i]["hits"] for x in v[:40]) for v in timelines)
                                  for i in range(2)]
    out["behind_t40"] = sum(v[39][-1][0]["hp"]<v[39][-1][1]["hp"] for v in timelines if len(v)>=40)
    return out


def describe(group):
    own, foe = zip(*(g["actions"] for g in group))
    margins = [g["gap"] for g in group]
    check(all(g["hp"]>=max(g["own_score"],g["enemy_score"]) for g in group), "invalid start")
    counts = Counter(g["opponent_id"] for g in group)
    top = max(counts.values())
    other = [g for g in group if counts[g["opponent_id"]]<top]
    return dict(n=len(group), opponents=len({g["opponent_id"] for g in group}),
                seat1=sum(g["seat"] for g in group), start_hp_mean=avg(g["hp"] for g in group),
                final_hp=[avg(g[k] for g in group) for k in ("own_score","enemy_score")],
                median_gap=median(margins), enemy_untouched=sum(g["enemy_score"]==g["hp"] for g in group),
                enemy_damage_le5=sum(g["hp"]-g["enemy_score"]<=5 for g in group),
                own_damage_le10=sum(g["hp"]-g["own_score"]<=10 for g in group),
                first_train_earlier_enemy=sum(b["first_train"]<a["first_train"] for a,b in zip(own,foe)),
                giant_against_le5_damage=sum(a["giants"]>0 and g["hp"]-g["enemy_score"]<=5
                                             for g,a in zip(group,own)),
                fast_opponents=len({g["opponent_id"] for g,b in zip(group,foe) if b["fast_k"]}),
                max_opponent_repeats=top,
                excluding_most_frequent=dict(n=len(other),
                    fast_enemy=sum(g["actions"][1]["fast_k"] for g in other),
                    enemy_first=sum(g["actions"][1]["first_train"]<g["actions"][0]["first_train"]
                                    for g in other)),
                fast_into_wall=sum(b["fast_k"] and b["towers"]>=80 for b in foe),
                enemy_k_after40=sum(b["knights"]-b["early_k"] for b in foe),
                own_k_after40=sum(b["knights"]-b["early_k"] for b in own),
                no_follow_games=sum(a["no_follow"]>0 for a in own),
                early_k_vs_later_t40_gap={
                    key: {p:avg(v[1]["hp"]-v[0]["hp"] for g in group
                               if g["actions"][1]["fast_k"]==flag and len(g["models"][p])>=40
                               for v in [g["models"][p][39][-1]]) for p in PROFILES}
                    for key,flag in (("fast",True),("later",False))},
                commands={s:summarize_actions(group,i) for i,s in zip(range(2), SIDES)},
                more_or_equal={k:sum(a[k]>=b[k] for a,b in zip(own,foe))
                               for k in ("knights","late_knights","paid_proxy","longest","towers")},
                diagnostics=diagnostics(group),
                models={p:model_summary(group,p) for p in PROFILES})


def main():
    rows = cohort()
    check(sha256((HERE/"../../releases/42147867.cpp").read_bytes()).hexdigest()
          == RELEASE["source_sha256"], "release changed")
    BINARY.parent.mkdir(parents=True,exist_ok=True)
    # Instrument the mirrored control only. Shift 0 retains the exact heading.
    original = (HERE/"../../releases/42147867.cpp").read_text()
    anchor = "s.direction==16 ? (j*16+2)/5 :"
    check(original.count(anchor)==1, "fan location changed")
    # Second control negates every sampled direction on the rotated view only.
    check(original.count("dirs[")==4, "unexpected direction uses")
    check(original.count("// A short forward model")==1, "direction anchor changed")
    original = original.replace("dirs[", "diagnosticDirs[")
    original = original.replace("// A short forward model", """
struct DiagnosticDirs {
    Vec operator[](int i) const {return reverseDirections ? dirs[i]*-1.0 : dirs[i];}
} diagnosticDirs;
// A short forward model""")
    source = (HERE/"reconstruct.cpp").read_text().replace(
        '#include "../../releases/42147867.cpp"',
        original.replace(anchor, "s.direction==16 ? ((j*16+2)/5+fanShift)%16 :"))
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Wpedantic","-Werror",
                    "-I",HERE,"-x","c++","-","-o",BINARY],input=source,text=True,check=True)
    with ThreadPoolExecutor(4) as pool:
        games = list(pool.map(read,sample(rows)))
    losses = [g for g in games if g["result"]=="loss"]
    hp = [g for g in losses if g["turns"]==250]
    dead = [g for g in losses if g["own_score"]==0]
    groups = dict(losses=losses, hp=hp, close=[g for g in hp if g["gap"]<=10],
                  deaths=dead, early=[g for g in dead if g["turns"]<=100],
                  wins=[g for g in games if g["result"]=="win"])
    for s in (0,1):
        groups[f"death_seat{s}"] = [g for g in dead if g["seat"]==s]
    check([len(v) for v in groups.values()] == [54,33,16,21,5,16,8,13], "stratum changed")
    result = dict(recorded_turns=sum(g["turns"] for g in games), submission=42147867, source=RELEASE["source_sha256"], rules=RELEASE["rules"],
                  settled=series(rows), cached=len(games), effective_layouts=len({g["key"] for g in games}),
                  diagnostics=diagnostics(games), parity={p:model_summary(games,p) for p in PROFILES},
                  groups={k:describe(v) for k,v in groups.items()})
    # Keep nested arrays compact and omit redundant model strata.
    for key, block in [("all",result["parity"])] + [
            (k,v["models"]) for k,v in result["groups"].items()]:
        for profile, stats in block.items():
            if key in ("all","losses") or (profile!="gold" and key not in ("hp","close")):
                stats.pop("snapshots")
                stats.pop("events_per_game")
            elif profile!="gold":
                stats["snapshots"] = {t:s for t,s in stats["snapshots"].items() if t in (40,220)}
    formatted = json.dumps(result,indent=2,allow_nan=False)
    formatted = re.sub(r"\[\s+([-0-9.]+),\s+([-0-9.]+)\s+\]", r"[\1, \2]", formatted)
    (HERE/"forensics.json").write_text(formatted+"\n")


if __name__ == "__main__":
    main()
