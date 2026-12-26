# CR-009 · HOLD

Keep Gold release **42109365** unchanged. The only sealed evaluation
missed two [preregistered gates](protocol.md). Gain **+4.06 pp**
(95% paired layout CI **[+2.00, +6.19]**) fell short of +5. Empress
gain **+0.78 pp** fell short of +3. Its exploratory 95% interval
[−2.97, +4.38] includes harm. Survival, production, retention, subgroup
floor, sensitivity, confidence and technical checks passed. No live play.

[Replay diagnosis](diagnosis.md) • [Development selection](selection.md)
• [Frozen source](candidate.cpp) • [Results](results.json) • [Paired endpoints](pairs.csv)

## What changed

Starting from 42109365, falling behind by five HP enables finer Knight
collision prediction in evasive moves and keeps routine tower repairs
from diverting barracks construction. The switch persists. Opening and
purchase logic remain unchanged. Protocol 84a78d8 and compiler fix
0bf77e7 preceded development. Freeze e130cfd preceded the one reserved
invocation. Candidate SHA-256
`e55f40c4e542e3bf6aa42348a980e88358b808921b68b3cb939adc5fcad684c0`.

## Reserved results

160 fresh layouts × both seats × five scripts × two policies × two birth
collision profiles = 6400 games, zero warnings or faults. W/D/L in Gold
was 693/36/871 → 757/38/805. Converged sensitivity 686/45/869 →
763/45/792, +4.81 pp [2.81, 6.84]. Intervals resample entire layouts
10000 times. They omit simulator and opponent uncertainty.

Group | n per policy | Gold control % | Gold CR-009 % | Gain pp | Converged gain pp
---|---:|---:|---:|---:|---:
All | 1600 | 44.44 | 48.50 | +4.06 | +4.81
Non-Boss | 1280 | 42.11 | 46.99 | +4.88 | +5.63
Empress | 320 | 53.75 | 54.53 | +0.78 | +1.56
Rampart | 320 | 50.78 | 53.44 | +2.66 | +5.94
Grow | 320 | 47.81 | 51.56 | +3.75 | +2.03
Wall | 320 | 37.19 | 42.97 | +5.78 | +6.25
Blitz | 320 | 32.66 | 40.00 | +7.34 | +8.28
Seat 0 | 800 | 42.88 | 49.00 | +6.13 | +5.00
Seat 1 | 800 | 46.00 | 48.00 | +2.00 | +4.63
HP 25–45 | 500 | 45.20 | 51.00 | +5.80 | +5.10
HP 50–70 | 500 | 40.60 | 45.10 | +4.50 | +4.10
HP 75–100 | 600 | 47.00 | 49.25 | +2.25 | +5.17

Gold metric | 42109365 | CR-009
---|---:|---:
Deaths T1–100 / later | 29 / 238 | 25 / 190
Mean own / enemy HP | 39.73 / 43.08 | 41.73 / 41.27
Mined / batches completed | 1510559 / 19356 | 1549073 / 19715
Knight purchases / hits | 19233 / 31214 | 19468 / 34128
T181+ Knight purchases, all games | 4352 | 4383
Both reach T181, purchases / turns | 4163 / 86267 | 4212 / 86649
Same, Empress | 774 / 19973 | 800 / 20122
Same, baseline wins | 2149 / 37935 | 2049 / 37815

Late rates retained 100.7%, 102.6% and 95.6% respectively. Of 693
baseline wins, 609 stayed wins (87.9%), 80 became losses and four drew.
147 losses became wins. Against Empress 151/166 wins held (91.0%),
14 became losses, one drew and 17 losses became wins.

[Post hoc audit](audit.py) found 299 → 266 late purchases and 3139 →
1057 total hits in the 80 reversed wins. In the 14 Boss reversals mined
gold actually rose 14188 → 14418 while late purchases fell 43 → 38 and
hits fell 400 → 203. Conditioning on losses selects for poor damage,
so this cannot identify a causal effect. It suggests checking whether
waves reach a shielded queen even when income holds. The strongest gains
came against the two inherited stress scripts. Both older challengers
still look good on this panel despite their weak live screens. Hold the
release line even with a positive overall interval.

## Reproduction

Python 3.14.4, GCC 15.2, Linux. Run from the checkout root. The reserved
split is spent. The following commands verify it from endpoints only.
All transient outputs go under ignored build. The scratch export lets
historical tests create temporary directories without touching controls.

```sh
export PYTHONDONTWRITEBYTECODE=1
D=products/code_royale/experiments/cr009
B="$PWD/build/cr009"
(cd "$D" && sha256sum -c preregistered.sha256 freeze.sha256 results.sha256)
python3 "$D/build.py"
python3 "$D/run.py" 42109365 cr007 cr008 --name qualify
python3 "$D/summarize.py" qualify | cmp - "$D/qualification.csv"
python3 "$D/explore.py"
python3 "$D/regression.py"
python3 "$D/checks.py"
PYTHONPATH=. python3 "$D/latency.py"
python3 "$D/report.py" --verify
python3 "$D/audit.py"
scratch=$(mktemp -d "$B/regression.XXXXXX")
git archive HEAD | tar -xf - -C "$scratch"
(cd "$scratch" && TMPDIR="$B" GIT_CEILING_DIRECTORIES="$B" make test)
```

For the optional private audit, set R to the staged run directory and run
`python3 "$D/evidence.py" "$R"`. The original sealed sequence was
`run.py --holdout` followed by `report.py --export`. The guard rejects
a second invocation. Files contain simulated endpoints only.
