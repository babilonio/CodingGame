# Agent handoff · Game bot factory

**Ranked bots as of 31 December 2026**

- [Troll Farm TF-004](products/troll_farm/experiments/TF-004.md) reached **Legend #138 / 344** (global #138 / 2,324, rating 17.98). Submission `42117105` played 121 Silver, 140 Gold and 160 Legend battles. It passed both promotion bosses without a code change.
- [Code Royale CR-015](products/code_royale/experiments/cr015/README.md) reached **Legend #111 / 154** (global **#111 / 6,381**, Legend rating `20.45`, **`54W–54L–2D`** across 110 Legend battles). Submission `42147867` cleared 46/46 sealed qualification (`92,160` games), passed its live paired screen (`+0.143`, 0 faults), went **`58W–31L–1D`** (`0.0%` early deaths, `25.62` vs. Empress Boss `25.02`) in 90 Gold battles, and promoted to Legend. See [Code Royale Status & Playbook](products/code_royale/STATUS.md).
- [Coders of the Caribbean COTC-002](products/coders_of_the_caribbean/README.md) reached **Legend #112 / 220** (global **#112 / 5,137**, Legend rating `25.48`, **`60W–51L–2D`**, `53.1%` WR across 113 Legend battles). Submission `42155157` cleared Silver #1 (`101W–7L–2D`, `36.55` vs. `30.88` boss), Gold #1 (`77W–31L–2D`, `22.39` vs. `21.17` boss), and promoted to Legend with **0.0% faults** across all 333 games (`2/12` attempts, `32/160` evals, `2/6` releases; `cotc-legend-01` = `GOAL_REACHED`).
- [Mad Pod Racing MPR-001](products/mad_pod_racing/README.md) reached **Legend #989 / 3,128** (global **#989 / 238,051**, Legend rating `27.52`, **`127W–95L–0D`**, `57.2%` WR across 222 Legend battles). Submission `42157394` swept sealed qualification (`288W–0L`, `+0.8125`), went **`50W–0L–0D`** (`100.0%` WR) in Gold to promote directly to Legend, and recorded **0.0% faults** across all 272 battles (`mpr-legend-01` = `GOAL_REACHED`).
- [Wondev Woman WW-002](products/wondev_woman/README.md) submission `42166538` reached **Gold #23 / 520** (global **#155 / 2,161**, score `26.02`) after Wood–Silver rank 1. The source is [ww002/candidate.cpp](products/wondev_woman/experiments/ww002/candidate.cpp). It was submitted directly through the API, outside the factory job runner and without independent review. See [arena-log.json](products/wondev_woman/history/arena-log.json).

[Factory Atlas (interactive guide)](docs/factory-atlas/index.html) · [Factory specification](factory/SPEC.md) · [Plan and coverage](factory/IMPLEMENTATION_PLAN.md) · [Operating commands](factory/README.md) · [Project history](factory/portal/public/story.md)

## New-computer setup checklist

1. **Clone & verify offline** (Linux, Git, GNU Make, `g++` with C++17, Python 3.12+ with SQLite; no pip packages required):
   ```sh
   git clone https://github.com/babilonio/CodingGame.git
   cd CodingGame
   make check-all
   python3 -m unittest -b factory.portal.test_server
   python3 -m factory.tickets list
   ```
   `factory.tickets` restores published ticket history (`CR-002` through `CR-005`, `CR-007`, `CR-008` and `TF-001` through `TF-004`) into a fresh local SQLite database on first use.
2. **Reinstall the local gitignored `pstack` plugin** (workspace rule `.agents/rules/pstack.md` is already tracked in Git; plugin binaries live outside Git):
   ```sh
   git clone --depth 1 https://github.com/backnotprop/pstack.git .agents/plugins/pstack
   ```
3. **Re-authenticate CodinGame API tokens** (intentionally NEVER stored in Git):
   Follow the [CodinGame agent instructions](https://www.codingame.com/api/v1/docs/llms.txt) and official device flow to recreate `~/.config/codingame/token` (and optional `play-token` / `submit-token`). Offline development, tests, Portal (`--cached`), and Factory Atlas all work without tokens.
4. **Open the local dashboards:**
   - Factory Atlas (standalone learning site): open `docs/factory-atlas/index.html` or run `python3 -m http.server -d docs/factory-atlas 8080`.
   - Bot Factory Portal (offline snapshot): `python3 factory/portal/server.py --cached` at `http://127.0.0.1:3000/`.
5. **Note on intentionally excluded local state:** `runs/` (SQLite job/ticket/telemetry DBs, raw replay logs, pre-play plan files, cloned official Troll Farm referee checkout at commit `290129129db7a7539d98739ebdb0ed63ee6ceb50` and Code Royale Kotlin referee checkout at commit `349924a140258107a5f6f75d5d6bde717e12ae3b`), `build/` (compiled binaries), `.agents/plugins/pstack/`, and `~/.config/codingame/` tokens are gitignored or outside the repo. Published sanitized evidence lives under `products/*/experiments/` and `products/*/history/`.

## Which files actually played?

| Product | Released source | Status & key metrics | What to preserve |
| --- | --- | --- | --- |
| [Code Royale](products/code_royale/README.md) | [42147867.cpp](products/code_royale/releases/42147867.cpp) · **CR-015** (settled) | **[Legend #111 / 154](products/code_royale/history/cr015-legend.json)** (Global **#111 / 6,381**), rating `20.45`, **`54W–54L–2D`** in Legend (110 battles) after **`58W–31L–1D`**, `0.0%` early deaths in Gold ([cr015-gold.json](products/code_royale/history/cr015-gold.json), `25.62` vs. Boss `25.02`) · [cr015/README.md](products/code_royale/experiments/cr015/README.md) · [STATUS.md](products/code_royale/STATUS.md) | Keep frozen parity baseline [bot.cpp](products/code_royale/bot.cpp) (`c08e5e0bb52e`) and prior releases `42047344.cpp`, `42051591.cpp`, `42109100.cpp`, `42109365.cpp`. |
| Code Royale (prior) | [42109365.cpp](products/code_royale/releases/42109365.cpp) · **CR-005** (settled) | **Gold #10 / 362** (Global #155 / 6,373), rating `23.33`, Empress Boss `26.92`, **`59W–40L–1D`**, `2.0%` early deaths (100 archived Gold battles, rules `Gold:f6e907bb…`) · [CR-005.md](products/code_royale/experiments/CR-005.md) | Rollback baseline (`35cd81c66f0b`). |
| Code Royale (prior) | [42109100.cpp](products/code_royale/releases/42109100.cpp) · CR-004 v4 (settled as `42109113`) | Bronze #70 / 2,324 · **43W–17L (`71.7%` WR)**, rating `25.39`, Boss `27.48` · [CR-004.md](products/code_royale/experiments/CR-004.md) | Exact readback match (`57f0450c6c6b`). |
| Code Royale (older) | [42051591.cpp](products/code_royale/releases/42051591.cpp) · CR-003 (`f922371ba8dc`) / [42047344.cpp](products/code_royale/releases/42047344.cpp) · CR-002 (`b3af6832ea1c`) | CR-003 settled Bronze #65 (`25.51`, 41W–18L–1D, 5.0% early deaths); CR-002 settled #237 (`23.05`, 39W–21L) · [Attribution](products/code_royale/history/attribution.json) | Keep frozen for regressions and comparisons. |
| [Troll Farm](products/troll_farm/README.md) | [42117105.cpp](products/troll_farm/releases/42117105.cpp) · **TF-004** (settled) | [Legend #138](products/troll_farm/history/tf004-legend.json), 85W–74L–1D. Paired vs. `42115749`: **`8W–0L` vs. `2W–6L` (`+0.750`)**, **`2–0` vs. Boss 4** in both seats, **`0` blocked**, **`0` faults**, **`4,209` vs. `1,676`** own pts; 1,536-fixture holdout **`91.15%`** vs. `30.92%` (`368–16` direct) · [TF-004.md](products/troll_farm/experiments/TF-004.md) | Default [bot.cpp](products/troll_farm/bot.cpp) (`e0d0402d2847`) and prior `42045743.cpp` (`0a8b83cb7c03`), `42115749.cpp` (`ef817df25110`) stay frozen. |
| Troll Farm (prior) | [42115749.cpp](products/troll_farm/releases/42115749.cpp) · TF-003 (settled; subsumes `TF-002`) | **[Silver #1 / 724](products/troll_farm/history/attribution.json)** (Global `#798 / 2,323`), rating `20.92`, Boss 4 `21.88`, **`79W–41L`** (`4W–15L` vs. Boss 4, `75W–26L` vs. non-Boss), **`0.0` blocked** across 120 archived battles · [TF-003.md](products/troll_farm/experiments/TF-003.md) | Exact readback match (`ef817df25110`). |
| Troll Farm (older) | [42045743.cpp](products/troll_farm/releases/42045743.cpp) · TF-001 (settled) | Silver #288 / 724 (Global `#1,085 / 2,323`), rating `12.16`, Boss 4 `19.79`, `68W–56L` across 124 archived battles · [TF-001.md](products/troll_farm/experiments/TF-001.md) | Exact readback match (`0a8b83cb7c03`). |
| [Coders of the Caribbean](products/coders_of_the_caribbean/README.md) | [42155157.cpp](products/coders_of_the_caribbean/releases/42155157.cpp) · **COTC-002** (settled) | **Legend #112 / 220** (Global `#112 / 5,137`), rating `25.48`, **`60W–51L–2D`** in Legend (113 battles) after **Gold #1** (`77W–31L–2D`, `22.39` vs. `21.17` boss) and **Silver #1** (`101W–7L–2D`, `36.55` vs. `30.88` boss), `0.0%` faults · [Attribution](products/coders_of_the_caribbean/history/attribution.json) | Exact readback match (`a17180499cad`). |
| Coders of the Caribbean (prior) | [42154895.cpp](products/coders_of_the_caribbean/releases/42154895.cpp) · **COTC-001** (settled) | Silver #1 / 1,417 (Global `#349 / 5,137`), rating `32.76`, Boss `30.66`, **`89W–19L–2D`** (`80.9%` WR), `0.0%` faults · [COTC-001.paired-summary.json](products/coders_of_the_caribbean/experiments/COTC-001.paired-summary.json) | Exact readback match (`62f6740f31d3`). |
| [Mad Pod Racing](products/mad_pod_racing/README.md) | [42157394.cpp](products/mad_pod_racing/releases/42157394.cpp) · **MPR-001** (settled) | **Legend #989 / 3,128** (Global `#989 / 238,051`), rating `27.52`, **`127W–95L–0D`** (`57.2%` WR) in Legend after **`50W–0L–0D`** (`100.0%` WR) in Gold, `0.0%` faults · [Attribution](products/mad_pod_racing/history/attribution.json) · [Arena](products/mad_pod_racing/history/arena.json) | Keep frozen [bot.cpp](products/mad_pod_racing/bot.cpp) (`d2bae21b3a1b`); exact readback match (`1cfbe1b905ee`). |

Verify exact released sources offline:

```sh
python3 products/code_royale/experiments/cr005/build.py
cmp build/cr005/cr005.cpp products/code_royale/releases/42109365.cpp
python3 -m products.code_royale.experiments.cr004
cmp build/code_royale/cr004.cpp products/code_royale/releases/42109100.cpp
python3 -m products.code_royale.experiments.cr003
cmp build/code_royale/cr003.cpp products/code_royale/releases/42051591.cpp
python3 -m products.code_royale.experiments.cr002
cmp build/code_royale/cr002.cpp products/code_royale/releases/42047344.cpp
cmp products/troll_farm/experiments/tf004/candidate.cpp products/troll_farm/releases/42117105.cpp
cmp products/troll_farm/experiments/tf003/candidate.cpp products/troll_farm/releases/42115749.cpp
python3 -m products.troll_farm.experiments.tf001
cmp build/troll_farm/tf001.cpp products/troll_farm/releases/42045743.cpp
cmp products/coders_of_the_caribbean/experiments/cotc001/candidate.cpp products/coders_of_the_caribbean/releases/42154895.cpp
cmp products/coders_of_the_caribbean/experiments/cotc002/candidate.cpp products/coders_of_the_caribbean/releases/42155157.cpp
cmp products/mad_pod_racing/experiments/mpr001/candidate.cpp products/mad_pod_racing/releases/42157394.cpp
sha256sum products/code_royale/bot.cpp products/code_royale/releases/*.cpp products/troll_farm/bot.cpp products/troll_farm/releases/*.cpp products/coders_of_the_caribbean/releases/*.cpp products/mad_pod_racing/bot.cpp products/mad_pod_racing/releases/*.cpp legacy/code_royale.py
```

Expected SHA-256 prefixes: `c08e5e0bb52e` (`code_royale/bot.cpp`), `b3af6832ea1c` (`42047344.cpp`), `f922371ba8dc` (`42051591.cpp`), `57f0450c6c6b` (`42109100.cpp`), `35cd81c66f0b` (`42109365.cpp`), `e0d0402d2847` (`troll_farm/bot.cpp`), `0a8b83cb7c03` (`42045743.cpp`), `ef817df25110` (`42115749.cpp`), `772e0fedae5b` (`42117105.cpp`), `62f6740f31d3` (`42154895.cpp`), `a17180499cad` (`42155157.cpp`), `d2bae21b3a1b` (`mad_pod_racing/bot.cpp`), `1cfbe1b905ee` (`42157394.cpp`), and `8001828a4332` (`legacy/code_royale.py`).

## Continuing the work

**Telemetry across leagues.** As of M2, `runs/factory/telemetry.sqlite3` keys releases by `PRIMARY KEY(product, submission_id, rules)` so a single store holds separate Silver, Gold and Legend slices for one submission (use `python3 -m factory.observe sync-submission <product> <submission_id> --write` or pass explicit `--rules` and `--since`/`--until`). Historical Troll Farm and Code Royale exports below retain their original per-league JSON reports.

**Troll Farm.** The [arena snapshot](products/troll_farm/history/arena.json) spans all three leagues. The historical [Silver comparison](products/troll_farm/history/attribution.json), [Gold report](products/troll_farm/history/tf004-gold.json) and [Legend report](products/troll_farm/history/tf004-legend.json) were captured in separate pre-M2 stores.

**Code Royale.** **CR-015** ([42147867.cpp](products/code_royale/releases/42147867.cpp)) is settled at **Legend #111 / 154** (Global #111 / 6,381, rating `20.45`, `54W–54L–2D` in Legend after `58W–31L–1D` and `0.0%` early deaths in Gold). The [arena snapshot](products/code_royale/history/arena.json) spans both Gold and Legend battles; use the separate [Gold report](products/code_royale/history/cr015-gold.json), [Legend report](products/code_royale/history/cr015-legend.json), and [Gold attribution](products/code_royale/history/attribution.json) (split at promotion timestamp `2026-12-29T22:01:46.220Z`). Keep [42109365.cpp](products/code_royale/releases/42109365.cpp) archived for rollback. Start every new Code Royale session with [products/code_royale/STATUS.md](products/code_royale/STATUS.md) — it tracks the full `CR-002`→`CR-017` lineage, spent split counts (`3,557`), and the factory-aligned Legend continuation roadmap (forensics on the 54 Legend losses → search + learning tracks).

## Operating agreement

- Keep finished work on GitHub `master`; run `python3 -m factory.publish hygiene --staged` before every commit. Never commit tokens, `runs/`, `build/`, raw replay logs, opponent nicknames, or absolute home paths.
- Keep implementer and reviewer distinct (e.g. `gpt-6.3-astra` ↔ `kimi-k3.1-pro` or `gemini-4-neon`). Always freeze candidates, run `verify --sanitize`, record pre-play plan SHA-256 before `run-plan --work-plan`, generate published paired summaries via `factory.publish paired-summary`, verify with `python3 -B -m factory.audit <job_id>`, and verify release readback SHA-256.
- Reserve frontier coding agents for engineering, forensics, and adversarial review; run purely mechanical qualification, live screening, release, polling, and telemetry sync directly via the deterministic factory CLIs (see [AGENTS.md](AGENTS.md)).
- `factory/job.py` refuses `--unattended` while `cost_meter` is `"unknown"`. Keep jobs bounded with explicit attempt/time/game/submit budgets.
