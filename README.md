# Game bot factory

**Taking over this project?** Start with the [agent handoff](HANDOFF.md), then read the [factory specification](factory/SPEC.md) and [implementation plan with coverage](factory/IMPLEMENTATION_PLAN.md).

Start with a game to see how it plays. Open the factory to see how we test it.

| Folder | What belongs here | Start here |
| --- | --- | --- |
| [legacy/](legacy/) | Archived puzzle solutions and frozen Python references | [Inventory](legacy/README.md) |
| [factory/](factory/) | Shared Python tools for running bots, comparing versions and checking evidence | [Pipeline and adapter guide](factory/README.md) |
| [products/code_royale/](products/code_royale/) | Code Royale C++ bot, strategy rules, map, examples and tests | [Guide](products/code_royale/README.md) · [Bot](products/code_royale/bot.cpp) |
| [products/troll_farm/](products/troll_farm/) | Troll Farm C++ bot, league rules, decision examples, replay history and tests | [Ranked version](products/troll_farm/experiments/TF-004.md) · [Baseline](products/troll_farm/bot.cpp) |
| [products/wondev_woman/](products/wondev_woman/) | Wondev Woman C++ bot, local referee, release candidate and arena log | [Guide](products/wondev_woman/README.md) · [WW-002](products/wondev_woman/experiments/ww002/candidate.cpp) |

## Explore the portal

[Portal setup and controls](factory/portal/README.md) · [Project history](factory/portal/public/story.md) · [Troll Farm referee comparison](products/troll_farm/referee.md)

Run `python3 factory/portal/server.py` from a trusted clone with Python 3.12+ and open [the local dashboard](http://127.0.0.1:3000/). Switch games to inspect tickets, individual runs, contracts, test replays and ranked results. The dashboard runs the current local **master** revision.

## Tickets and portal history

A fresh clone opens with the published ticket states, notes, linked checks and cached arena results. The [portal source](factory/portal/) includes the server and [web interface](factory/portal/public/). Run `python3 factory/portal/server.py --cached` to explore this snapshot offline.

| Ticket | Published state | Details | History |
| --- | --- | --- | --- |
| [TF-001](products/troll_farm/experiments/TF-001.md) | Done | Stop repeated blocked moves · [Prior C++ source](products/troll_farm/releases/42045743.cpp) (settled Silver #288 / 724, `68W–56L`) | [Events](products/troll_farm/history/tickets.json) · [Checks](products/troll_farm/history/portal.json) |
| [TF-002](products/troll_farm/tickets.json) | Done | Check incoming traffic at alternate drop-offs (subsumed by `TF-003`) | [Events](products/troll_farm/history/tickets.json) |
| [TF-003](products/troll_farm/experiments/TF-003.md) | Done | Multi-worker landing assignment & renewable lumber · [Prior C++ source](products/troll_farm/releases/42115749.cpp) (settled **Silver #1 / 724**, `20.92`, `79W–41L`, `0.0` blocked) | [Events](products/troll_farm/history/tickets.json) |
| [TF-004](products/troll_farm/experiments/TF-004.md) | Done | Prospective `2 4 0 2` specialist, regret bidding & zero-cycle routing · [Ranked C++ source](products/troll_farm/releases/42117105.cpp) (**Legend #138 / 344**, 85W–74L–1D in Legend) | [Events](products/troll_farm/history/tickets.json) |
| [CR-002](products/code_royale/experiments/CR-002.md) | Done | Queen survival, tower crossfire and anti-turtle siege · [Prior C++ source](products/code_royale/releases/42047344.cpp) | [Events](products/code_royale/history/tickets.json) · [Checks](products/code_royale/history/portal.json) |
| [CR-003](products/code_royale/experiments/CR-003.md) | Done | Forced uncovered retreat, persistent targets and Giant hysteresis · [Prior C++ source](products/code_royale/releases/42051591.cpp) | [Events](products/code_royale/history/tickets.json) |
| [CR-004](products/code_royale/experiments/CR-004.md) | Done | Stale Knight fix, economy recovery, mine preservation & 3rd-tower tempo · [Prior C++ source](products/code_royale/releases/42109100.cpp) (settled `42109113`: 43W–17L, Bronze #70) | [Events](products/code_royale/history/tickets.json) |
| [CR-005](products/code_royale/experiments/CR-005.md) | Done | Simulation-backed 3-step tactical search & economy opening · [Ranked C++ source](products/code_royale/releases/42109365.cpp) (**Gold #10 / 362**, Global #155, `59W–40L–1D`) | [Events](products/code_royale/history/tickets.json) |
| [CR-006](products/code_royale/experiments/cr006/README.md) | Hold (offline) | Gold → Legend Kotlin-ported holdout (`+2.03 pp`, CI crosses 0, Denial `−18.36 pp`, combat drift); kept `42109365` live | [Validation](products/code_royale/experiments/cr006/validation.md) |
| [CR-007](products/code_royale/experiments/cr007/README.md) | Blocked | Gold test 2–6 vs 3–5 (−0.125) | [Live results](products/code_royale/experiments/CR-007.paired.json) |
| [CR-008](products/code_royale/experiments/cr008/README.md) | Blocked | Gold test 3–5 vs 3–5 (0.000) | [Live results](products/code_royale/experiments/CR-008.paired.json) · [Analysis](products/code_royale/experiments/Gold-screens.md) |
| [CR-009](products/code_royale/experiments/cr009/README.md) | Hold (offline) | Gains of 4.06 percentage points overall and 0.78 against the simulated Empress missed the required 5 and 3 points. CR-005 remains live. | [Results](products/code_royale/experiments/cr009/results.json) · [Replay analysis](products/code_royale/experiments/cr009/diagnosis.md) |

[Code Royale arena snapshot](products/code_royale/history/arena.json) · [Code Royale attribution](products/code_royale/history/attribution.json) · [CR-015 Gold](products/code_royale/history/cr015-gold.json) · [CR-015 Legend](products/code_royale/history/cr015-legend.json) · [Troll Farm arena snapshot](products/troll_farm/history/arena.json) · [Silver comparison](products/troll_farm/history/attribution.json) · [Gold](products/troll_farm/history/tf004-gold.json) · [Legend](products/troll_farm/history/tf004-legend.json)

## Explore the Factory Atlas (offline learning site)

Open [docs/factory-atlas/index.html](docs/factory-atlas/index.html) directly or serve it with `python3 -m http.server -d docs/factory-atlas 8080`. It is a standalone, zero-dependency interactive guide visualizing the four-plane factory architecture, pipeline failure-injection simulator, real case studies (`CR-003`, `CR-004`, `TF-001`, mutation testing), agent trust boundaries, coverage matrix, and a domain translator for adapting the factory to Web API, Data/ML, or CLI projects.

## Phase 3.3c/3.3e & Phase 4.1 · Hardened job gates, publishing and attribution

[factory/job.py](factory/job.py) now binds an immutable pre-play paired cohort digest, checks `/limits` before reserving online games, and supports fail-closed ASan/UBSan strategy gating (`--sanitize`). [factory/publish.py](factory/publish.py) automates ticket history export with clean-SQLite restore verification, redacted paired/plan artifacts, anonymized arena snapshots with overwrite guards, and staged privacy hygiene checks. [factory/observe.py](factory/observe.py) idempotently ingests post-release battle metrics into `runs/factory/telemetry.sqlite3` via product `analyze_battle` hooks and exports rules-matched cross-release attribution to `products/<product>/history/attribution.json` (surfaced in the portal Arena view).

Across three settled Code Royale Bronze releases (60 battles each), early queen deaths dropped from **18.3%** (`42038298`) → **15.0%** (`42047344`, CR-002, #237, `23.05`) → **5.0%** (`42051591`, CR-003, **#65 / 2,327**, **25.51**, gap **1.92** to Boss `27.43`).

## Phase 3.3 · Bounded job automation and CR-002/CR-003 releases

[factory/job.py](factory/job.py) automates one bounded single-ticket lifecycle (`start`, `freeze`, `verify`, `run-plan`, `review`, `release`, `resume`, `stop`) with SQLite exclusivity, lease fencing, explicit game/submit budgets, independent reviewer binding, and readback-verified release reconciliation. [Code Royale CR-002](products/code_royale/experiments/CR-002.md) shipped as **42047344** (`+0.375` mean gain, 5W–3L vs. 2W–6L), and [CR-003](products/code_royale/experiments/CR-003.md) shipped as **42051591** (`+0.25` mean gain, 2–0 unseen Princess Boss sweep, independent Astra 6.3 High review). Run `python3 -m products.code_royale.experiments.cr003` to reproduce `42051591.cpp`.

## Phase 3.2 · First reviewed candidate

[Troll Farm TF-001](products/troll_farm/experiments/TF-001.md) tested an alternate drop-off after repeated blocked moves. The candidate won four of six selected test games against three for the original. One losing margin grew. The tested C++ version entered Silver as ranked submission **42045743**. The default build preserves the port for parity checks. Run `python3 -m products.troll_farm.experiments.tf001` to reproduce the ranked version.

## Phase 3.1 · Track experiments

Open [Troll Farm tickets](http://127.0.0.1:3000/?product=troll_farm#tickets) or [Code Royale tickets](http://127.0.0.1:3000/?product=code_royale#tickets) on a running local portal. The first experiment is [TF-001](products/troll_farm/tickets.json), a repeated blocked move in a two-point loss. [CR-002](products/code_royale/tickets.json) follows up on early queen deaths.

Use `python3 -m factory.tickets list` for the queue across both games. [Queue operations and recovery](factory/README.md#phase-31--ticket-queue) explains claiming work, recording evidence and resuming after interruptions.

## Run the factory

Use Linux, Python 3.10 or later, Git, GNU Make and a C++17 compiler. The checks use the Python standard library. Run from this directory. Use trusted candidates because they inherit your local permissions.

```sh
make check-all                       # Phase 2 for every product; reports all failures
make PRODUCT=troll_farm phase2       # One product only
make PRODUCT=code_royale phase2
make PRODUCT=wondev_woman candidate  # Checks the declared release candidate
```

All Make targets work offline. Select a product with `PRODUCT=`. The default remains `code_royale`. Executables go in `build/<product>/` and private evidence in `runs/<product>/`. Existing reports under `runs/` remain untouched. Git ignores both output directories.

| Stage | Command | Evidence |
| --- | --- | --- |
| Phase 0 | `make build` | One standalone C++ executable |
| Phase 1 | `make verify` | Tests, interactive port parity and a strict batch comparison |
| Phase 1 | `make benchmark` or `make history` | Five timed comparisons or recorded replay targets |
| Phase 2 | `make strategy` | Protected decisions, legal orders, multi-turn behavior and repeatability |
| Phase 2 | `make mutations` | A passing control and four disposable defects rejected for specific reasons |
| Phase 2 | `make phase2` | Verification, strategy and mutation checks together |
| Candidate | `make candidate` | Strategy, applicable mutations, latency and self-play on the declared release candidate |

For a quick walkthrough, run these commands.

```sh
make PRODUCT=troll_farm build
python3 -m products.troll_farm case train
python3 -m products.troll_farm probe 301 --seed 995
python3 -m products.troll_farm check --mode strategy --count 1000
```

An example shows a single decision. A probe reproduces the relevant earlier turns so a stateful bot reaches the right decision point. The checks use synthetic states. Arena strength needs separate evidence from real games.

## Current scope

Both products support the Phase 2 checks. Private reviewer cases and paired comparisons run on demand. Online tests require explicit access and an `--online` argument. These tools cannot submit ranked code or edit the CodinGame IDE. The owner has granted standing authorization for ranked submissions to the bots in this project. The portal remains read-only toward CodinGame. Phase 3.1 tracks work and offline checks. Scheduling agents remains future work.
