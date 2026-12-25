# Agent handoff · Game bot factory

**Start here.** All work is synced on `origin/master` for clean-machine recovery. **Code Royale CR-005** (`42109365`, SHA-256 `35cd81c66f0b`, simulation-backed 3-step tactical search built by Astra 6.3 High and approved by Gemini Neon High) is now live in Bronze after sweeping its fresh 8-pair unseen screen **`8W–0L` vs. `3W–5L` (`+0.625` mean gain, all 8 enemy queen kills, `2–0` vs. Princess Boss, `0` faults)**. Prior **CR-004 v4** (`42109100` / settled `42109113`) is archived at **43W–17L (`71.7%` WR), Bronze #70 / 2,324, rating `25.39`** ([attribution.json](products/code_royale/history/attribution.json), [arena.json](products/code_royale/history/arena.json)). **Troll Farm TF-001** (`42045743`) remains settled in Silver (**#290 / 726**, rating `12.16`, `TF-002` queued).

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
   `factory.tickets` restores published ticket history (`CR-002`..`CR-005`, `TF-001`..`TF-002`) into a fresh local SQLite database on first use.
2. **Reinstall the local gitignored `pstack` plugin** (workspace rule `.agents/rules/pstack.md` is already tracked in Git; plugin binaries live outside Git):
   ```sh
   git clone --depth 1 https://github.com/backnotprop/pstack.git .agents/plugins/pstack
   ```
3. **Re-authenticate CodinGame API tokens** (intentionally NEVER stored in Git):
   Follow the [CodinGame agent instructions](https://www.codingame.com/api/v1/docs/llms.txt) and official device flow to recreate `~/.config/codingame/token` (and optional `play-token` / `submit-token`). Offline development, tests, Portal (`--cached`), and Factory Atlas all work without tokens.
4. **Open the local dashboards:**
   - Factory Atlas (standalone learning site): open `docs/factory-atlas/index.html` or run `python3 -m http.server -d docs/factory-atlas 8080`.
   - Bot Factory Portal (offline snapshot): `python3 factory/portal/server.py --cached` at `http://127.0.0.1:3000/`.
5. **Note on intentionally excluded local state:** `runs/` (SQLite job/ticket/telemetry DBs, raw replay logs, pre-play plan files), `build/` (compiled binaries), `.agents/plugins/pstack/`, and `~/.config/codingame/` tokens are gitignored or outside the repo. Published sanitized evidence lives under `products/*/experiments/` and `products/*/history/`.

## Which files actually played?

| Product | Released source | Status & key metrics | What to preserve |
| --- | --- | --- | --- |
| [Code Royale](products/code_royale/README.md) | [42109365.cpp](products/code_royale/releases/42109365.cpp) · **CR-005** (live, settling) | Paired vs. `42109100`: **`8W–0L` vs. `3W–5L` (`+0.625`)**, **`2–0` vs. Princess Boss**, 0 faults · [CR-005.md](products/code_royale/experiments/CR-005.md) | Frozen parity baseline [bot.cpp](products/code_royale/bot.cpp) (`c08e5e0bb52e`) and prior releases `42047344.cpp`, `42051591.cpp`, `42109100.cpp`. |
| Code Royale (prior) | [42109100.cpp](products/code_royale/releases/42109100.cpp) · CR-004 v4 (settled as `42109113`) | [Bronze 70 / 2,324](products/code_royale/history/arena.json) · **43W–17L (`71.7%` WR)**, rating `25.39`, Boss `27.48`, 27 enemy kills · [CR-004.md](products/code_royale/experiments/CR-004.md) | Exact readback match (`57f0450c6c6b`). |
| Code Royale (older) | [42051591.cpp](products/code_royale/releases/42051591.cpp) · CR-003 (`f922371ba8dc`) / [42047344.cpp](products/code_royale/releases/42047344.cpp) · CR-002 (`b3af6832ea1c`) | CR-003 settled Bronze #65 (`25.51`, 41W–18L–1D, 5.0% early deaths); CR-002 settled #237 (`23.05`, 39W–21L) · [Attribution](products/code_royale/history/attribution.json) | Keep frozen for regressions and comparisons. |
| [Troll Farm](products/troll_farm/README.md) | [42045743.cpp](products/troll_farm/releases/42045743.cpp) · TF-001 (`0a8b83cb7c03`) | Silver **#290 / 726**, rating `12.16`, Boss 4 `20.48` · [TF-001.md](products/troll_farm/experiments/TF-001.md) | Default [bot.cpp](products/troll_farm/bot.cpp) stays frozen for parity. |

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
python3 -m products.troll_farm.experiments.tf001
cmp build/troll_farm/tf001.cpp products/troll_farm/releases/42045743.cpp
sha256sum products/code_royale/bot.cpp products/code_royale/releases/*.cpp products/troll_farm/releases/42045743.cpp legacy/code_royale.py
```

Expected SHA-256 prefixes: `c08e5e0bb52e` (`code_royale/bot.cpp`), `b3af6832ea1c` (`42047344.cpp`), `f922371ba8dc` (`42051591.cpp`), `57f0450c6c6b` (`42109100.cpp`), `35cd81c66f0b` (`42109365.cpp`), `0a8b83cb7c03` (`42045743.cpp`), and `8001828a4332` (`legacy/code_royale.py`).

## Next recommended work (after CR-005 settles)

1. **Observe settled CR-005 (`42109365`) ranked results:** Once authentication is restored on the new machine, run:
   ```sh
   python3 -m factory.observe ingest code_royale --min-requests 10
   python3 -m factory.observe report code_royale --write
   python3 -m factory.publish arena code_royale
   ```
   Check whether CR-005 promoted from Bronze into Silver (it swept `8W–0L` vs. `42109100` including `2–0` vs. Princess Boss, plus `6W–0L` on the interrupted pre-restart cohort).
2. **If continuing Code Royale into Silver / Gold+ (`CR-006`):** Pin the official Kotlin referee locally to close the simulator damage discrepancies documented in [cr005/validation.md](products/code_royale/experiments/cr005/validation.md) (especially clustered Knight contacts, spawn offsets, and tower targeting), and consider the two minor P3 hardening items from Gemini Neon High's CR-005 review (`candidate.cpp:148-160`, `277-290`).
3. **Or switch to Troll Farm (`TF-002`):** Queued at P3 in [products/troll_farm/tickets.json](products/troll_farm/tickets.json) (Silver `#290 / 726`, gap `8.32` to Boss 4).

## Operating agreement

- Keep finished work on GitHub `master`; run `python3 -m factory.publish hygiene --staged` before every commit. Never commit tokens, `runs/`, `build/`, raw replay logs, opponent nicknames, or absolute home paths.
- Keep implementer and reviewer distinct (e.g. `gpt-6.3-astra` ↔ `gemini-4-neon`). Always freeze candidates, run `verify --sanitize`, record pre-play plan SHA-256 before `run-plan`, and verify release readback SHA-256.
- `factory/job.py` refuses `--unattended` while `cost_meter` is `"unknown"`. Keep jobs bounded with explicit attempt/time/game/submit budgets.

## Prompt for the next agent

> Read HANDOFF.md, factory/SPEC.md and factory/IMPLEMENTATION_PLAN.md on master. Run `make check-all` and `python3 -m unittest -b factory.portal.test_server`. If tokens are configured, check live progress and archive settled CR-005 (`42109365`) via `factory.observe` and `factory.publish arena`. Then either plan CR-006 for Silver/Gold+ (starting by pinning the Kotlin referee to close the damage gap in `products/code_royale/experiments/cr005/validation.md`) or pick up `TF-002` in Troll Farm.
