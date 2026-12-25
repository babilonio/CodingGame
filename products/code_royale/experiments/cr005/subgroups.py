"""Look for interactions hidden by one-way subgroup means."""
import csv
from collections import defaultdict
from statistics import fmean
import sys

with open(sys.argv[1]) as f:
    data = list(csv.DictReader(f))

for comparator in ('ranked', 'v4'):
    diff = defaultdict(float)
    for row in data:
        if row['policy'] in ('candidate', comparator):
            key = tuple(row[k] for k in ('seed', 'seat', 'hp', 'opponent'))
            diff[key] += float(row['score'])*(1 if row['policy'] == 'candidate' else -1)
    print(comparator, 'improved/equal/worse', *(sum((x > 0)-(x < 0) == s for x in diff.values())
                                                for s in (1, 0, -1)))
    for dimensions in ((0,), (2, 3), (1, 2, 3)):
        groups = defaultdict(list)
        for key, delta in diff.items():
            groups[tuple(key[i] for i in dimensions)].append(delta)
        values = sorted((round(fmean(v), 4), k) for k, v in groups.items())
        print(dimensions, 'worst', values[0], 'negative groups', sum(m < 0 for m, k in values))
