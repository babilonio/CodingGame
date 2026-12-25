"""Summarize complete paired local matrices, clustering by layout."""
import csv
from collections import defaultdict
import itertools
import json
from pathlib import Path
import random
from statistics import fmean
import sys

HERE = Path(__file__).resolve().parent


def interval(cfg, deltas):
    # Every map has identical weight, across both seats, all health levels and opponents.
    rng = random.Random(cfg['bootstrap_seed'])
    values = [fmean(deltas[s]) for s in sorted(deltas)]
    n = cfg['bootstrap_draws']
    samples = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(n))
    return [round(x, 5) for x in (fmean(values), samples[n//40], samples[-n//40-1])]


def summarize(rows):
    observed = [r for r in rows if r['lost'] >= 0]
    recovered = sum(0 <= r['delay'] <= 30 for r in observed)
    censored = sum(r['delay'] < 0 and r['turns']-r['lost'] < 30 for r in observed)
    out = {k: round(fmean(r[k] for r in rows), 5) for k in (
        'score', 'early', 'turns', 'own', 'enemy', 'income', 'spent', 'knights',
        'archers', 'giants', 'hits')}
    out['n'] = len(rows)
    out['WDL'] = [sum(r['score'] == score for r in rows) for score in (1, .5, 0)]
    out['loss_of_income'] = len(observed)
    out['recovered'] = recovered
    out['censored'] = censored
    out['contacts_per_wave'] = round(sum(r['hits'] for r in rows)/max(1,sum(r['knights'] for r in rows)), 4)
    return out


def report(split, path):
    cfg = json.loads((HERE/f'{split}.json').read_text())
    factors = ['maps', 'hp', 'seats', 'opponents']
    matrix = set(itertools.product(*(cfg[k] for k in factors)))
    policies = defaultdict(dict)
    with path.open() as f:
        for row in csv.DictReader(f):
            key = (int(row.pop('seed')), int(row.pop('hp')), int(row.pop('seat')), row.pop('opponent'))
            player = policies[row.pop('policy')]
            assert key not in player
            player[key] = {k: float(v) for k, v in row.items()}
    for player in policies.values():
        assert set(player) == matrix
    if split == 'holdout':
        assert set(policies) == {'candidate', *cfg['controls']}
    result = {}
    candidate = policies['candidate']
    for name, player in policies.items():
        stats = summarize(list(player.values()))
        deltas = defaultdict(list)
        for key, row in candidate.items():
            deltas[key[0]].append(row['score']-player[key]['score'])
        stats['candidate_minus_policy'] = interval(cfg, deltas)
        for i in (1, 2, 3):
            stats[factors[i]] = {k: round(fmean(row['score'] for key, row in player.items()
                                                if key[i] == k), 5) for k in cfg[factors[i]]}
        result[name] = stats
    return result


if __name__ == '__main__':
    print(json.dumps(report(sys.argv[1], Path(sys.argv[2])), indent=2, sort_keys=True))
