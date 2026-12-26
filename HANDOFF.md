# Agent handoff · Game bot factory

**Start here.** All work is synced on `origin/master` for clean-machine recovery. **Code Royale CR-005** (`42109365`, SHA-256 `35cd81c66f0b`) promoted straight past Bronze and Silver to **Gold #10 / 362** (**Global #155 / 6,373**, rating `23.33` vs. Empress Boss `26.92`, **`59W–40L–1D`**, `2.0%` early deaths across 100 archived Gold battles in [attribution.json](products/code_royale/history/attribution.json) and [arena.json](products/code_royale/history/arena.json)). **Troll Farm TF-003** (`42115749`, SHA-256 `ef817df25110`, subsuming `TF-002`, built by Astra 6.3 High on an exact pinned referee port and approved by Gemini Neon High) is now live in Silver after passing its fresh 8-pair unseen screen (**`+0.250`**, `4W–4L` vs. `2W–6L`, **`0` blocked moves vs. `196`**, **`+732`** own points, `0` faults). Prior **Troll Farm TF-001** (`42045743`) is archived at **Silver #288 / 724** (Global `#1,085 / 2,323`, rating `12.16` vs. Boss 4 `19.79`, `68W–56L` across 124 battles in [attribution.json](products/troll_farm/history/attribution.json) and [arena.json](products/troll_farm/history/arena.json)).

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
   `factory.tickets` restores published ticket history (`CR-002`..`CR-005`, `TF-001`..`TF-003`) into a fresh local SQLite database on first use.
2. **Reinstall the local gitignored `pstack` plugin** (workspace rule `.agents/rules/pstack.md` is already tracked in Git; plugin binaries live outside Git):
   ```sh
   git clone --depth 1 https://github.com/backnotprop/pstack.git .agents/plugins/pstack
   ```
3. **Re-authenticate CodinGame API tokens** (intentionally NEVER stored in Git):
   Follow the [CodinGame agent instructions](https://www.codingame.com/api/v1/docs/llms.txt) and official device flow to recreate `~/.config/codingame/token` (and optional `play-token` / `submit-token`). Offline development, tests, Portal (`--cached`), and Factory Atlas all work without tokens.
4. **Open the local dashboards:**
   - Factory Atlas (standalone learning site): open `docs/factory-atlas/index.html` or run `python3 -m http.server -d docs/factory-atlas 8080`.
   - Bot Factory Portal (offline snapshot): `python3 factory/portal/server.py --cached` at `http://127.0.0.1:3000/`.
5. **Note on intentionally excluded local state:** `runs/` (SQLite job/ticket/telemetry DBs, raw replay logs, pre-play plan files, cloned official Troll Farm referee checkout at commit `290129129db7a7539d98739ebdb0ed63ee6ceb50`), `build/` (compiled binaries), `.agents/plugins/pstack/`, and `~/.config/codingame/` tokens are gitignored or outside the repo. Published sanitized evidence lives under `products/*/experiments/` and `products/*/history/`.

## Which files actually played?

| Product | Released source | Status & key metrics | What to preserve |
| --- | --- | --- | --- |
| [Code Royale](products/code_royale/README.md) | [42109365.cpp](products/code_royale/releases/42109365.cpp) · **CR-005** (settled) | **[Gold #10 / 362](products/code_royale/history/arena.json)** (Global **#155 / 6,373**), rating `23.33`, Empress Boss `26.92`, **`59W–40L–1D`**, `2.0%` early deaths (100 archived Gold battles, rules `Gold:f6e907bb…`) · [CR-005.md](products/code_royale/experiments/CR-005.md) | Frozen parity baseline [bot.cpp](products/code_royale/bot.cpp) (`c08e5e0bb52e`) and prior releases `42047344.cpp`, `42051591.cpp`, `42109100.cpp`. |
| Code Royale (prior) | [42109100.cpp](products/code_royale/releases/42109100.cpp) · CR-004 v4 (settled as `42109113`) | Bronze #70 / 2,324 · **43W–17L (`71.7%` WR)**, rating `25.39`, Boss `27.48` · [CR-004.md](products/code_royale/experiments/CR-004.md) | Exact readback match (`57f0450c6c6b`). |
| Code Royale (older) | [42051591.cpp](products/code_royale/releases/42051591.cpp) · CR-003 (`f922371ba8dc`) / [42047344.cpp](products/code_royale/releases/42047344.cpp) · CR-002 (`b3af6832ea1c`) | CR-003 settled Bronze #65 (`25.51`, 41W–18L–1D, 5.0% early deaths); CR-002 settled #237 (`23.05`, 39W–21L) · [Attribution](products/code_royale/history/attribution.json) | Keep frozen for regressions and comparisons. |
| [Troll Farm](products/troll_farm/README.md) | [42115749.cpp](products/troll_farm/releases/42115749.cpp) · **TF-003** (live, settling; subsumes `TF-002`) | Paired vs. `42045743`: **`+0.250`** (`4W–4L` vs. `2W–6L`), **`0` blocked moves vs. `196`**, **`+732`** own points, 0 faults; 1,152-game local holdout **`0.9740`** vs. `0.6654` · [TF-003.md](products/troll_farm/experiments/TF-003.md) | Default [bot.cpp](products/troll_farm/bot.cpp) (`e0d0402d2847`) and prior `42045743.cpp` (`0a8b83cb7c03`) stay frozen. |
| Troll Farm (prior) | [42045743.cpp](products/troll_farm/releases/42045743.cpp) · TF-001 (settled) | [Silver #288 / 724](products/troll_farm/history/arena.json) (Global `#1,085 / 2,323`), rating `12.16`, Boss 4 `19.79`, `68W–56L` across 124 archived battles · [TF-001.md](products/troll_farm/experiments/TF-001.md) | Exact readback match (`0a8b83cb7c03`). |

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
cmp products/troll_farm/experiments/tf003/candidate.cpp products/troll_farm/releases/42115749.cpp
python3 -m products.troll_farm.experiments.tf001
cmp build/troll_farm/tf001.cpp products/troll_farm/releases/42045743.cpp
sha256sum products/code_royale/bot.cpp products/code_royale/releases/*.cpp products/troll_farm/bot.cpp products/troll_farm/releases/*.cpp legacy/code_royale.py
```

Expected SHA-256 prefixes: `c08e5e0bb52e` (`code_royale/bot.cpp`), `b3af6832ea1c` (`42047344.cpp`), `f922371ba8dc` (`42051591.cpp`), `57f0450c6c6b` (`42109100.cpp`), `35cd81c66f0b` (`42109365.cpp`), `e0d0402d2847` (`troll_farm/bot.cpp`), `0a8b83cb7c03` (`42045743.cpp`), `ef817df25110` (`42115749.cpp`), and `8001828a4332` (`legacy/code_royale.py`).

## Next recommended work (after TF-003 settles)

1. **Observe settled TF-003 (`42115749`) Silver/Gold results:** Once authentication is restored on the new machine, run:
   ```sh
   python3 -m factory.observe ingest troll_farm --min-requests 10
   python3 -m factory.observe report troll_farm --write
   python3 -m factory.publish arena troll_farm
   ```
   Check whether TF-003 promoted past Silver Boss 4 (`19.79`) into Gold.
2. **Troll Farm follow-up (`TF-004`):** In both live Boss 4 games, Boss 4 trained a second high-capacity worker mid-game (`TRAIN 2 4 2 2` / `TRAIN 2 4 1 2`) while TF-003 stayed at `trained=1` across all 8 live games. Build stronger adaptive orchard opponents (re-clone `eulerscheZahl/Troll-Farm` at `290129129db7a7539d98739ebdb0ed63ee6ceb50` into `runs/troll_farm/referee/`) and test mid-game capacity expansion plus the three minor P3 hardening items in [TF-003.md](products/troll_farm/experiments/TF-003.md).
3. **Code Royale Gold → Legend (`CR-006`):** CR-005 is already at **Gold #10 / 362** (gap **`3.59`** to Empress Boss `26.92`). Pin the official Kotlin referee to close the simulator damage discrepancies in [cr005/validation.md](products/code_royale/experiments/cr005/validation.md) and remember live rules now use the `Gold:` prefix (`Gold:f6e907bb97d774da936065518b390ab12ca00d5ffd45410b4ac7ecec32f7df37`).

## Operating agreement

- Keep finished work on GitHub `master`; run `python3 -m factory.publish hygiene --staged` before every commit. Never commit tokens, `runs/`, `build/`, raw replay logs, opponent nicknames, or absolute home paths.
- Keep implementer and reviewer distinct (e.g. `gpt-6.3-astra` ↔ `gemini-4-neon`). Always freeze candidates, run `verify --sanitize`, record pre-play plan SHA-256 before `run-plan`, and verify release readback SHA-256.
- `factory/job.py` refuses `--unattended` while `cost_meter` is `"unknown"`. Keep jobs bounded with explicit attempt/time/game/submit budgets.

## Prompt for the next agent

> Read HANDOFF.md, factory/SPEC.md and factory/IMPLEMENTATION_PLAN.md on master. Run `make check-all` and `python3 -m unittest -b factory.portal.test_server`. If tokens are configured, check live progress and archive settled TF-003 (`42115749`) via `factory.observe` and `factory.publish arena`. Then either plan CR-006 (Gold #10 → Legend, gap 3.59, using `Gold:f6e907bb…` rules and pinning the Kotlin referee) or TF-004 (Silver → Gold past Boss 4, testing mid-game capacity expansion and adaptive orchard opponents).
