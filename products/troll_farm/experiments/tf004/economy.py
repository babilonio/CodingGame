"""Reconcile bags, identify tree cohorts, and track the next actual hire's deficits."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import subprocess
import sys
from validate import archives, original


def worker():
    return dict(bag=[0]*6, deposits=[0]*6, picks=[0]*4, drops=0, idle=Counter(),
                longest=0, repeated=0, contested=0, raid=0, wetRaid=0,
                fruitRaid=0, replanted=0, planted=[0]*4, woodByOrigin=Counter())


def account(game, binary):
    result = subprocess.check_output(binary, text=True, input=original.commands(game))
    seat, = [a['index'] for a in game['agents'] if a.get('me')]
    workers, history, origin, removed = {}, [], {}, {}
    hires, crew = [], [0, 0]
    paths = defaultdict(list)
    duplicates = Counter()
    for block in result.split('T ')[1:]:
        head, *rows = block.splitlines()
        turn, *stock = map(int, head.split())
        history.append([stock[:6], stock[6:]])
        groups = defaultdict(list)
        for row in rows:
            i, *rest = map(int, row.split()[1:])
            if row.startswith('U'):
                side, *stats = rest
                if crew[side]:
                    hires.append(dict(t=turn, side=side, stats=stats, id=i,
                                      cost=[crew[side]+s*s for s in stats]))
                crew[side] += 1
                workers[i] = dict(worker(), side=side, stats=stats)
                continue
            op, p, q, wet, k, size, hp, fruit, cd, after, *bag = rest
            w = workers[i]
            side, prev = w['side'], w['bag']
            if op == 6:
                w['drops'] += 1
                w['deposits'] = [a+b for a,b in zip(w['deposits'], prev)]
            if op == 4:
                for j in range(4):
                    w['picks'][j] += bag[j]-prev[j]
            if op == 2 and after:
                j, = [j for j in range(4) if prev[j] > bag[j]]
                w['planted'][j] += 1
                w['replanted'] += removed.pop(p, None) == side
                origin[p] = side if p not in origin else -1
            if op in (1, 3):
                gain = sum(bag)-sum(prev)
                source = origin.get(p)
                groups[op,p].append((i,gain,fruit if op == 1 else size))
                if op == 3:
                    label = {None:'wild', -1:'joint', side:'own', 1-side:'rival'}[source]
                    w['woodByOrigin'][label] += gain
                    if source == 1-side:
                        w['raid'] += gain
                        w['wetRaid'] += gain*wet
                elif source == 1-side:
                    w['fruitRaid'] += gain
            if op == -1 or (op == 0 and p == q):
                reason = ('stationaryMove' if op == 0 else 'loaded' if sum(bag) else
                          'ripening' if size == 4 and not fruit and cd <= 4 else 'other')
                w['idle'][reason] += 1
            if not sum(bag) or bag != prev:
                paths[i].clear()
            if sum(bag):
                w['repeated'] += q in paths[i] and q != p
                paths[i].append(q)
                if len(paths[i]) > w['longest']:
                    w.update(longest=len(paths[i]), cargo=bag, end=turn)
            w['bag'] = bag
            if hp and not after and p in origin:
                removed[p] = origin[p]
        for (op,p), rows in groups.items():
            if len(rows) == 2:
                for i, gain, available in rows:
                    workers[i]['contested'] += gain
                duplicates['fruit' if op == 1 else 'wood'] += max(0, sum(r[1] for r in rows)-available)
        for p in removed:
            origin.pop(p, None)
    last = [0,0]
    for h in hires:
        s = h['side']
        changes = []
        for t in range(last[s], h['t']):
            missing = [max(0,c-history[t][s][k]) for c,k in zip(h['cost'], [0,1,2,4])]
            if not changes or changes[-1][1] != missing:
                changes.append([t,missing])
        last[s] = h['t']
        h['deficits'] = changes
    for side in range(2):
        ledger = history[0][side].copy()
        for w in workers.values():
            if w['side'] == side:
                for k, amount in enumerate(w['deposits']):
                    ledger[k] += amount
                for k, amount in enumerate(w['picks']):
                    ledger[k] -= amount
        for h in hires:
            if h['side'] == side:
                for k, amount in zip((0,1,2,4),h['cost']):
                    ledger[k] -= amount
        assert ledger == history[-1][side]
    def score(b):
        return sum(b[:4])+4*b[5]
    scores = [[score(row[s]) for s in (seat,1-seat)] for row in history]
    assert scores[-1] == game['scores'][::1-2*seat]
    return dict(seat=seat, workers=workers, hires=hires, duplicated=duplicates, last=scores[-5:],
                iron=history[-1][seat][4])


if __name__ == '__main__':
    data = {g['game_id']:account(g,sys.argv[2]) for g in archives(Path(sys.argv[1]))}
    stuck = data[953404757]['workers'][0]
    assert stuck['longest']-1 == 291 and stuck['cargo'] == [0]*5+[1] and not stuck['drops']
    assert sum(sum(w['idle'].values()) for w in data[953404757]['workers'].values()
               if w['side']==0) == 149
    cut = data[953414364]['workers'][4]
    assert (cut['raid'],cut['wetRaid']) == (32,28)
    assert sum(w['raid'] for w in data[953407547]['workers'].values() if w['side']==0) == 51
    assert sum(w['side']==0 for w in data[953410824]['workers'].values()) == 5
    for game,turn,stats in [(953414364,88,[2,4,0,2]), (953378791,84,[2,4,2,2]),
                            (953378906,154,[2,4,1,2])]:
        hires = [h for h in data[game]['hires'] if h['side']==1]
        assert any(h['t']==turn and h['stats']==stats for h in hires)
    assert hires[0]['t'] == 154
    assert data[953403370]['last'][-2:] == [[168,164],[168,180]]
    assert data[953404095]['last'][-3:] == [[312,309],[312,318],[314,319]]
    assert data[953401876]['last'][-2:] == [[244,254],[245,254]]
    assert data[953413033]['iron']==6
    print(json.dumps(data, indent=1))
