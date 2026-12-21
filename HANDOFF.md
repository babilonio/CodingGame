# Agent handoff · Game bot factory

**Start here.** The owner wants a reusable system that can investigate a software problem, make a change, challenge its own conclusions and deliver a measurable improvement. CodinGame supplies two test products and an external referee. **Code Royale CR-003** (`42051591`, SHA-256 `f922371b`) settled at **Bronze 65 / 2,327** (global **770 / 6,368**, rating **25.51**, gap **1.92** to Princess Boss `27.43`, **41W–18L–1D**), climbing **+172 Bronze ranks** and cutting early deaths from **15.0% → 5.0%** vs. `42047344`. Factory **Phase 3.3e** ([publish.py](factory/publish.py)), hardened **3.3c** ([job.py](factory/job.py)), and **Phase 4.1** ([observe.py](factory/observe.py)) are now complete (**16 complete, 3 partial, 3 planned**). Next Code Royale priority is **CR-004** (P2, building on `42051591.cpp`); next Troll Farm priority is **TF-002** (P3).

[Factory specification](factory/SPEC.md) · [Plan and coverage](factory/IMPLEMENTATION_PLAN.md) · [Operating commands](factory/README.md) · [Project history](factory/portal/public/story.md)

## Resume in a clean checkout

Use [babilonio/CodingGame](https://github.com/babilonio/CodingGame) on `master`. Commands below run from the repo root on Linux with Git, GNU Make, g++ with C++17 and Python 3.12+ including SQLite. No pip dependencies are required.

```sh
git status -sb
git log -1 --oneline
python3 -m factory.tickets list
python3 -m factory.tickets show CR-003
make check-all
python3 -m unittest -b factory.portal.test_server
python3 -m products.code_royale case under-attack
python3 -m products.code_royale case safe
```

These checks work offline. The ticket CLI initializes a local database on first use. Expect 63 shared tests, 67 Code Royale tests, 29 Troll Farm tests and 9 separate portal tests. Make runs the shared suite twice. Each product must detect four deliberate defects. Some negative tests print failure examples. Check the command exit status and the final suite results.

Run `python3 factory/portal/server.py --cached` in a separate terminal for the [offline portal](http://127.0.0.1:3000/?product=code_royale#tickets). If already running, reuse it. **Run checks** tests a Git archive of local `master`. For uncommitted changes, run the CLI directly. See [portal operation](factory/portal/README.md) for private previews and the optional arena reader.

## Which files actually played?

Recheck live progress, league rules and the current submission before an online experiment.

| Product | Published ranked source | Baseline / Released status | What to preserve |
| --- | --- | --- | --- |
| [Code Royale](products/code_royale/README.md) | [42051591.cpp](products/code_royale/releases/42051591.cpp) · CR-003 (prior [42047344.cpp](products/code_royale/releases/42047344.cpp)) | [Bronze 65/2,327](products/code_royale/history/arena.json) · 41W–18L–1D, rating 25.51 (global 770/6,368; boss 27.43, gap 1.92) · [Attribution](products/code_royale/history/attribution.json) | The default [bot.cpp](products/code_royale/bot.cpp) is the older `42040767` parity baseline. Compare CR-004 against `42051591.cpp`. |
| [Troll Farm](products/troll_farm/README.md) | [42045743.cpp](products/troll_farm/releases/42045743.cpp) · TF-001 | [Silver 288/726](products/troll_farm/history/arena.json) · 68 wins, 54 losses | The default [bot.cpp](products/troll_farm/bot.cpp) is the older 42044367 parity baseline. Use the released version for the next strength comparison. |

The old handover's `python.royale` module was replaced by `products.code_royale`. The current shared code is under [factory/](factory/). Keep [legacy/](legacy/) frozen. Verify the exact submitted sources offline with the following commands.

```sh
python3 -m products.code_royale.experiments.cr003
cmp build/code_royale/cr003.cpp products/code_royale/releases/42051591.cpp
python3 -m products.code_royale.experiments.cr002
cmp build/code_royale/cr002.cpp products/code_royale/releases/42047344.cpp
python3 -m products.troll_farm.experiments.tf001
cmp build/troll_farm/tf001.cpp products/troll_farm/releases/42045743.cpp
sha256sum products/code_royale/bot.cpp products/code_royale/releases/42047344.cpp products/code_royale/releases/42051591.cpp products/troll_farm/releases/42045743.cpp
```

Expected SHA-256 prefixes are `c08e5e0bb52e` (`code_royale/bot.cpp`), `b3af6832ea1c` (`42047344.cpp`), `f922371ba8dc` (`42051591.cpp`), and `0a8b83cb7c03` (`42045743.cpp`). The [CR-003 report](products/code_royale/experiments/CR-003.md), [CR-002 report](products/code_royale/experiments/CR-002.md) and [TF-001 report](products/troll_farm/experiments/TF-001.md) document all three reviewed releases.

## Next assignment · CR-004

[Ticket](products/code_royale/tickets.json) · [Events](products/code_royale/history/tickets.json) · [CR-003 report](products/code_royale/experiments/CR-003.md) · [Attribution](products/code_royale/history/attribution.json) · [Released source](products/code_royale/releases/42051591.cpp) · [Job runner](factory/job.py)

1. **Check the existing CR-004 job before resuming.** The published ticket is active under `coordinator`. The [v3 paired results](products/code_royale/experiments/CR-004.paired.json) show 4W–4L for both versions, mean gain 0.000 against a required +0.125. Keep `42051591.cpp` as the ranked baseline. Check the original workspace for the job state and remaining budget. The Git snapshot contains no private job database. Verify the live rules before testing a revised candidate on fresh games.
2. **Address Astra 6.3 High's non-blocking CR-003 review items and post-release conversion signal:** stale committed 2nd `BARRACKS-KNIGHT` funding check (`cr003.cpp:439`), offensive pressure regression on `947735139` (`56–0 W → 0–29 L`, zero training after T70), early-death exposure on `947735254`, and converting surviving games into kills (`HP at turn limit` rose `14 → 28`, `enemy queen destroyed` fell `31 → 20` on `42051591`; diagnostic cases `947735032`, Boss `seed=404`).
3. **Use the hardened Phase 3.3c/3.3e/4.1 gates:** run `verify <job_id> --count 5000 --seed 995 --sanitize`, let `run-plan` record the immutable pre-play cohort digest and check `/limits`, obtain independent review, release if passing, and publish via `factory.publish` and `factory.observe`.

## Where the last session ended

- TF-001, CR-002 and CR-003 are done. [CR-004](products/code_royale/history/tickets.json) is active at P2. [TF-002](products/troll_farm/tickets.json) is queued at P3.
- `42051591` (CR-003 v3, `f922371b`) settled in Bronze at **65 / 2,327** (global **770 / 6,368**, rating **25.51**, gap **1.92** to Princess Boss `27.43`, **41W–18L–1D**, early death **5.0%** vs. `15.0%` on `42047344`). Both [arena.json](products/code_royale/history/arena.json) and [attribution.json](products/code_royale/history/attribution.json) (covering `42038298`, `42047344` and `42051591`, 60 Bronze battles each) are published and verified clean.
- Factory Phase 3.3c hardening (`preplay_plan`, `/limits` pre-check, `--sanitize` ASan/UBSan gate), Phase 3.3e ([factory/publish.py](factory/publish.py)), and Phase 4.1 ([factory/observe.py](factory/observe.py) + portal Release attribution view) passed independent Astra 6.3 High review (zero P0–P3 findings) and are published on master.
- To inspect the historical runs, use [Code Royale history](products/code_royale/history/) and [Troll Farm history](products/troll_farm/history/). A local database or the live arena may already be newer. Do not overwrite newer records with the snapshot.

## Operating agreement and continuity

- Keep finished work on GitHub `master`. Verify local HEAD against `git ls-remote origin refs/heads/master` after pushing. Update the product guide, portal evidence, ticket history and coverage matrix alongside behavior changes.
- The owner gave standing authorization for ranked submissions to these project bots. No repeated confirmation is needed for an eligible improvement. This does not grant API scopes or permission to edit IDE code, change account settings or deploy to other systems. Avoid resubmitting unchanged code just to restart ranking.
- A fresh agent may have no credentials. Follow the [CodinGame agent instructions](https://www.codingame.com/api/v1/docs/llms.txt) and official device flow if needed. Keep tokens out of Git, logs and chat. Offline work can continue without them.
- No background scheduler or cost meter ships with this checkout. `factory/job.py` refuses `--unattended` while `cost_meter` is `"unknown"`. Keep experiments bounded and report unmeasured usage as unknown. Discuss a large orchestration framework with the owner before adopting one.
- Record work with `python3 -m factory.tickets --actor investigator update CR-003 note "…"` and execute bounded experiments through `python3 -m factory.job`. Completion and publication are separate operations.
- Git restores published history only into an empty queue. Existing SQLite records remain local. There is no automatic export or merge. Follow the [publication checklist](factory/SPEC.md#publishing-a-handoff). Private inputs and raw replay reports are absent from Git, so a fresh clone can inspect the published TF-001 and CR-002 verdicts but cannot recompute them from raw logs alone.

## Prompt for the next agent

> Read HANDOFF.md, factory/SPEC.md and factory/IMPLEMENTATION_PLAN.md on master. Verify the checkout, tickets and offline checks. Pick up CR-004 via `python3 -m factory.job` with the goal of beating the Bronze Boss (gap 1.92 from 25.51 to 27.43) and reaching Silver in Code Royale. Compare against ranked release 42051591.cpp while keeping bot.cpp and 42047344.cpp frozen. Run `--sanitize`, rely on `run-plan`'s pre-play cohort freeze and `/limits` check, use an independent reviewer, publish via `factory.publish` and `factory.observe`, and update GitHub master, the ticket record and the portal.
