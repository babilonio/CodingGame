# LOCM-001 · Wood 3 (Released `42161193`)

**Released and completed.** Kimi 3.1 Pro returned `APPROVE_RELEASE` and recorded independent approval on `job-1798706309997978170-2e86b58a` at commit `00ec298d7fdffdefde0f06a1e9d6a576a81d9a42`. Submission **`42161193`** passed exact byte-for-byte readback (`b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3`), swept Wood 3 **`30W–0L–0D`** (`#1/215`, promoted to Wood 2), and settled Wood 2 **`#1/546`** at **`31W–9L–0D`** (`77.5%` WR, score `18.86` vs boss `19.07`, global `#2,760/3,517`).

## Settled live outcomes (`42161193`)

| League | Rules fingerprint | League rank | Score / Boss | Battles | W-D-L | Seat 0 / Seat 1 | Mean attacks / summons / turns |
| --- | --- | --- | --- | ---: | --- | --- | --- |
| Wood 3 | `Wood 3:25d6b6ee50b1f868f2adbb9381265aa71f7b43193fa312bde51683f6bf377f45` | `1 / 215` | `20.16 / 11.43` | 30 | `30-0-0` (`100.0%`) | `13-0` / `17-0` | `5.83 / 3.13 / 28.03` |
| Wood 2 | `Wood 2:486c66af697f86825baef8ccedcf52c496373a9df39820af3fbee0e7648d600b` | `1 / 546` | `18.86 / 19.07` | 40 | `31-0-9` (`77.5%`) | `15-5` / `16-4` | `62.38 / 10.68 / 45.80` |

Wood 2 unlocks `Breakthrough` (`B`), `Charge` (`C`), `Guard` (`G`), `myHealthChange`, `opponentHealthChange`, and `cardDraw`. `LOCM-001` does not parse those Wood 2 fields; `LOCM-002` will address them plus opponent-DQ handling (`scores=[0.0, -1.0]`).

## Lineage & frozen inputs

Campaign `locm-legend-01`, ticket `LOCM-001`, implementer `astra-implementation`, independent reviewer `kimi-3.1-pro-review`.
- **Superseded attempt-1 job**: `job-1798704121547176286-65cd8d79` — reconciled (`op-1798706050109251899-2d4ad035` completed with `reconciled_report_sha256: f678a22762efffce71f4966cec0e3d9a7f93ea6e024650bc6cbd985bf1d74082`) and cleanly stopped (`0` pending operations) because the Wood 3 `min_gain: 0.05` screen ceiling-saturated (zero live incumbent, baseline `5-0`, candidate `6-0` incl. opponent `6128327` DQ on `PICK 7` which triggered `Invalid battle action` in `arena/referee.py`).
- **Completed bootstrap release job**: `job-1798706309997978170-2e86b58a` (`max_attempts=2`, `max_games=0`, `max_submits=1`, `submission_id=42161193`).

| Frozen input / artifact | SHA-256 |
| --- | --- |
| [Candidate](candidate.cpp), 7181 bytes | `b42364357fd38933bdd1cd9fc0532a384f146df87cc9d52512e9c97e82c482a3` |
| `build/legends_of_code_magic/candidate` | `3c9d35cd768eff9fe1dca19c296f0091c163a5cc04b19afd8c5e8ca352a14d59` |
| [Baseline](../../bot.cpp) | `f1472c3f0f0651522cd91b5965fa8bcc2d7b73461eb46fdb373b161f3c42e89e` |
| Diagnostic source | `1581b5404bac85f57ad7fe15f312cac90e22bc17a82a735b3a8a7d5b9b3f6bd2` |
| Diagnostic targets | `8050382dda0f0e1eb834b046fb60952de7d8bfca46a92ccb60825696b94b1ce2` |
| Paired plan v2 | `150e47f84a36819fee114961589af2dcc4cdcb7900af0a7ac3a4b4747f814fa1` |
| Original paired plan, archived unplayed | `a886f32bce9b3b525f9ed2adb65e64441e967ee01b65d2201eaa468f787a9dc5` |
| Original [gates.json](gates.json) | `c13a08075fbefed02cd22174fa4272296a0a3cd83de1b528ef5bfdd66d1b3698` |
| Bootstrap [gates.bootstrap.json](gates.bootstrap.json) | `5de931cef4b809a74b39dbbe27362b21a1f53258af01fb76c9d479560270bdd5` |
| Private `qualification-01.json` | `e74f19daf2ef4dd48b0512c47b24e4807fc3d0a1f1e647c98d9fe2c2305d7846` |
| Sanitized [qualification.json](qualification.json) | `a28862d6e535fb4c2cc56fd3ba0cb391a0e655a602acbb0115a625f27d6176c2` |
| Private `live_bootstrap_report.json` | `4f10ec5472ded541639ec6b764679c29b55cb35316da9b6cc3d4775e86cf02f6` |
| Sanitized [live-bootstrap.json](live-bootstrap.json) | `d66761bedd4b0baf96a7250103c7de4063c5caa9d4d1a4405303bda4d2aabcea` |

## Search, offline verification & sealed `qualification-01`

Draft scoring combines attack, survival thresholds, cost efficiency and shortages in the opening curve. Battle search takes immediate lethal, otherwise enumerates target assignments and chooses an affordable summon subset for the surviving board space.

- `strategy`: `verify --count 5000` PASS on frozen candidate (`3c9d35cd…`).
- `sanitizer`: `verify --sanitize --sanitize-count 1000` PASS on `candidate_san` (`8e2e4bc4…`, `interactive-20261231T083839.179401Z.json`).
- `parity`: Java oracle matched 24,790 lines across 36 games (`oracle.json`).
- `latency` / [development.json](development.json): 576 pairs, 560 vs 206 wins (`+0.614583`, 95% CI `+0.576389` to `+0.652778`), turn-0 max `1.789 ms`, later p99 `0.055 ms`, max `0.095 ms`. Historical report pinned via [development-rebind.json](development-rebind.json).
- `qualification-01`: 192 fresh layouts, 1,152 matched pairs (2,304 offline games), **`1106/1152`** vs **`443/1152`**, gain **`+0.575521`** (`95% CI +0.548611..+0.601563`), minimum subgroup lower bound **`+0.343750`**, zero warnings/faults, retention `439/443` (`99.10%`), conversion `667/709` (`94.08%`), turn-0 max `1.9705 ms`, later p99 `0.0584 ms`, later max `0.2189 ms`. See [qualification.json](qualification.json).
- `live-parity` & `live-bootstrap`: 2 traced diagnostic wins (`36` and `35` exchanges, Java 8 `Hashtable` bucket-9 `expected_options` order verified) + 5 clean screen wins + 1 opponent DQ win (`957320848`, frame 69 `PICK 7`) = **`8-0`** candidate across all 6 top Wood 3 opponents with zero candidate faults.
