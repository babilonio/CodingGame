# Two-Axis Scorecard: cr010

- Mode: `qualify`
- Candidate source: `products/code_royale/experiments/cr010/candidate.cpp` (`0dfc9e3a76f1`)
- Baseline source: `products/code_royale/releases/42109365.cpp` (`35cd81c66f0b`)
- Seeds: `products/code_royale/experiments/cr010/holdout.seeds` (`3c62ead294cf`, 320 layouts x 2 seats)
- Manifest SHA-256: `9672d85db113d25ebffc136f72e6058b9574a7cf785c5f2e6927b1c8d1dbeadb`
- Panel: empress, rampart, grow, wall, blitz, empress_v3
- Axis 2 references: cr005, cr007, cr008, cr009
- Profiles: gold, converged

**Qualification Verdict: PASS**

## Non-compensatory gates

| Gate | Result | Key values |
| --- | --- | --- |
| `overall_gain` | PASS | gold 7.317708 pp (CI lo 5.598958); converged 7.643229 pp (CI lo 5.846354) |
| `direct_empress` | PASS | gold score 0.611719, gold gain 7.421875 pp, conv gain 7.031250 pp |
| `enemy_hp` | PASS | gold strict={'overall': {'n': 3840, 'enemy_hp_delta': -3.451302083333333, 'threshold_max': 0.0, 'ok': True}, 'direct_empress': {'n': 640, 'enemy_hp_delta': -2.8875, 'threshold_max': 0.0, 'ok': True}, 'empress_proxies': {'n': 1280, 'enemy_hp_delta': -3.26640625, 'threshold_max': 0.0, 'ok': True}} violations=0; converged strict={'overall': {'n': 3840, 'enemy_hp_delta': -3.535416666666667, 'threshold_max': 0.0, 'ok': True}, 'direct_empress': {'n': 640, 'enemy_hp_delta': -2.5875, 'threshold_max': 0.0, 'ok': True}, 'empress_proxies': {'n': 1280, 'enemy_hp_delta': -3.540625, 'threshold_max': 0.0, 'ok': True}} violations=0 |
| `late_knights` | PASS | gold overall=1.075296 ok=True; converged overall=1.064788 ok=True |
| `win_retention` | PASS | gold overall=0.865071 empress=0.894260; converged overall=0.868665 empress=0.864458 |
| `survival` | PASS | gold earlyΔ=-21 lateΔ=-162 ownHPΔ=2.664062; converged earlyΔ=-27 lateΔ=-166 ownHPΔ=2.700521 |
| `production` | PASS | gold ratios=mined_gold:1.069600,completed_batches:1.058401,knight_purchases:1.052069,knight_contacts:1.161345; converged ratios=mined_gold:1.072741,completed_batches:1.061214,knight_purchases:1.051594,knight_contacts:1.168770 |
| `subgroups` | PASS | gold worst=3.906250 pp; converged worst=2.125000 pp |
| `axis2_h2h` | PASS | gold vs cr005=0.561719 vs cr007=0.382031 (base 0.300781); converged vs cr005=0.568750 vs cr007=0.376563 (base 0.314063) |
| `hygiene` | PASS | candidate faults=0/0 warnings=0/0; baseline faults=0/0 warnings=0/0 |
| `matrix_integrity` | PASS | seeds_unique_ok=True, candidate_exact_keys_ok=True, baseline_exact_keys_ok=True, required_groups_nonempty_ok=True, reference_denominators_positive_ok=True |

## Axis 1 (opponent panel)

### Profile: gold

| Scope | n | Score | Base | Gain pp | Enemy HP delta | Win retention | Late K ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 3840 | 0.565885 | 0.492708 | 7.317708 | -3.451302 | 0.865071 | 1.075296 |
| direct_empress | 640 | 0.611719 | 0.537500 | 7.421875 | -2.887500 | 0.894260 | 1.070077 |
| empress_proxies | 1280 | 0.705469 | 0.648828 | 5.664062 | -3.266406 | 0.926890 | 1.063783 |
| independent_empress | 640 | 0.799219 | 0.760156 | 3.906250 | -3.645313 | 0.949580 | 1.061383 |
| pooled_non_boss | 2560 | 0.496094 | 0.414648 | 8.144531 | -3.543750 | 0.816683 | 1.081646 |
| opp:empress | 640 | 0.611719 | 0.537500 | 7.421875 | -2.887500 | 0.894260 | 1.070077 |
| opp:rampart | 640 | 0.592969 | 0.516406 | 7.656250 | -2.309375 | 0.872671 | 1.082029 |
| opp:grow | 640 | 0.546875 | 0.475000 | 7.187500 | -2.939062 | 0.826667 | 1.101108 |
| opp:wall | 640 | 0.426563 | 0.357031 | 6.953125 | -4.271875 | 0.780822 | 1.053007 |
| opp:blitz | 640 | 0.417969 | 0.310156 | 10.781250 | -4.654687 | 0.747368 | 1.100779 |
| opp:empress_v3 | 640 | 0.799219 | 0.760156 | 3.906250 | -3.645313 | 0.949580 | 1.061383 |
| seat:seat0 | 1920 | 0.559115 | 0.487240 | 7.187500 | -3.428646 | 0.867987 | 1.055238 |
| seat:seat1 | 1920 | 0.572656 | 0.498177 | 7.447917 | -3.473958 | 0.862217 | 1.096582 |
| hp:25-45 | 1200 | 0.566667 | 0.511250 | 5.541667 | -1.267500 | 0.913997 | 1.011859 |
| hp:50-70 | 1200 | 0.579583 | 0.501667 | 7.791667 | -3.211667 | 0.852991 | 1.075179 |
| hp:75-100 | 1440 | 0.553819 | 0.469792 | 8.402778 | -5.470833 | 0.831818 | 1.114869 |

### Profile: converged

| Scope | n | Score | Base | Gain pp | Enemy HP delta | Win retention | Late K ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| overall | 3840 | 0.566927 | 0.490495 | 7.643229 | -3.535417 | 0.868665 | 1.064788 |
| direct_empress | 640 | 0.609375 | 0.539062 | 7.031250 | -2.587500 | 0.864458 | 1.029451 |
| empress_proxies | 1280 | 0.701172 | 0.634375 | 6.679688 | -3.540625 | 0.919192 | 1.064106 |
| independent_empress | 640 | 0.792969 | 0.729688 | 6.328125 | -4.493750 | 0.958696 | 1.094982 |
| pooled_non_boss | 2560 | 0.499805 | 0.418555 | 8.125000 | -3.532812 | 0.830297 | 1.065043 |
| opp:empress | 640 | 0.609375 | 0.539062 | 7.031250 | -2.587500 | 0.864458 | 1.029451 |
| opp:rampart | 640 | 0.601562 | 0.537500 | 6.406250 | -2.900000 | 0.848214 | 1.133228 |
| opp:grow | 640 | 0.557813 | 0.479687 | 7.812500 | -3.278125 | 0.844371 | 1.056788 |
| opp:wall | 640 | 0.412500 | 0.332813 | 7.968750 | -3.051563 | 0.847291 | 1.023991 |
| opp:blitz | 640 | 0.427344 | 0.324219 | 10.312500 | -4.901562 | 0.762376 | 1.054622 |
| opp:empress_v3 | 640 | 0.792969 | 0.729688 | 6.328125 | -4.493750 | 0.958696 | 1.094982 |
| seat:seat0 | 1920 | 0.552604 | 0.482552 | 7.005208 | -3.183333 | 0.859358 | 1.072048 |
| seat:seat1 | 1920 | 0.581250 | 0.498437 | 8.281250 | -3.887500 | 0.877682 | 1.057283 |
| hp:25-45 | 1200 | 0.530833 | 0.509583 | 2.125000 | -0.935000 | 0.877517 | 0.999851 |
| hp:50-70 | 1200 | 0.614583 | 0.488750 | 12.583333 | -4.748333 | 0.892794 | 1.078278 |
| hp:75-100 | 1440 | 0.557292 | 0.476042 | 8.125000 | -4.691667 | 0.840299 | 1.095893 |

## Axis 2 (direct head-to-head, both profiles)

| Profile | Reference | n cand | n base | Candidate score | Baseline score | Gain pp | Enemy HP delta | Late K ratio |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gold | overall | 2560 | 2560 | 0.455859 | 0.381445 | 7.441406 | -3.615625 | 1.065703 |
| gold | cr005 | 640 | 640 | 0.561719 | 0.500000 | 6.171875 | -4.146875 | 1.056120 |
| gold | cr007 | 640 | 640 | 0.382031 | 0.300781 | 8.125000 | -2.796875 | 1.077616 |
| gold | cr008 | 640 | 640 | 0.346875 | 0.247656 | 9.921875 | -3.767187 | 1.072768 |
| gold | cr009 | 640 | 640 | 0.532813 | 0.477344 | 5.546875 | -3.751562 | 1.058483 |
| converged | overall | 2560 | 2560 | 0.462891 | 0.380078 | 8.281250 | -3.142969 | 1.070011 |
| converged | cr005 | 640 | 640 | 0.568750 | 0.500000 | 6.875000 | -2.470312 | 1.069245 |
| converged | cr007 | 640 | 640 | 0.376563 | 0.314063 | 6.250000 | -3.054688 | 1.095576 |
| converged | cr008 | 640 | 640 | 0.367188 | 0.232813 | 13.437500 | -4.773438 | 1.045576 |
| converged | cr009 | 640 | 640 | 0.539062 | 0.473438 | 6.562500 | -2.273438 | 1.069862 |
