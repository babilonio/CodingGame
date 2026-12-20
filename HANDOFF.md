# Agent handoff · Game bot factory

**Start here.** The owner wants a reusable system that can investigate a software problem, make a change, challenge its own conclusions and deliver a measurable improvement. CodinGame supplies two test products and an external referee. **Code Royale CR-003** just shipped as ranked Bronze C++ submission **42051591** (replacing `42047344`, actively ranking; readback SHA-256 `f922371b`). Next Code Royale priority is **CR-004** (P2, building on `42051591.cpp`); next Troll Farm priority is **TF-002** (P3). Phase 3.3's bounded single-ticket job runner ([job.py](factory/job.py)) is operational and proven live on CR-002 and CR-003; next factory milestones are **3.3b/3.3e** (automated snapshot publication / role dispatch) and **Phase 4** (post-release attribution).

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

These checks work offline. The ticket CLI initializes a local database on first use. Expect 26 shared tests, 56 Code Royale tests, 29 Troll Farm tests and 7 separate portal tests. Make runs the shared suite twice. Each product must detect four deliberate defects. Some negative tests print failure examples. Check the command exit status and the final suite results.

Run `python3 factory/portal/server.py --cached` in a separate terminal for the [offline portal](http://127.0.0.1:3000/?product=code_royale#tickets). If already running, reuse it. **Run checks** tests a Git archive of local `master`. For uncommitted changes, run the CLI directly. See [portal operation](factory/portal/README.md) for private previews and the optional arena reader.

## Which files actually played?

Recheck live progress, league rules and the current submission before an online experiment.

| Product | Published ranked source | Baseline / Released status | What to preserve |
| --- | --- | --- | --- |
| [Code Royale](products/code_royale/README.md) | [42051591.cpp](products/code_royale/releases/42051591.cpp) · CR-003 (prior [42047344.cpp](products/code_royale/releases/42047344.cpp)) | `42051591` actively ranking in Bronze (prior `42047344` snapshot: [Bronze 237/2,327](products/code_royale/history/arena.json), 39W–21L, rating 23.05; boss 27.43) | The default [bot.cpp](products/code_royale/bot.cpp) is the older `42040767` parity baseline. Compare CR-004 against `42051591.cpp`. |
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

[Ticket](products/code_royale/tickets.json) · [Events](products/code_royale/history/tickets.json) · [CR-003 report](products/code_royale/experiments/CR-003.md) · [Released source](products/code_royale/releases/42051591.cpp) · [Job runner](factory/job.py)

1. **Check settled ranking of `42051591`** (and update `history/arena.json` once `percentage == 100` and `in_progress == false`; re-read rules if promoted to Silver!).
2. **Start a bounded job for CR-004** through `python3 -m factory.job --actor coordinator start CR-004 --max-games 16 --max-submits 1` (keep `bot.cpp` and `42047344.cpp` frozen and compare against `42051591.cpp`).
3. **Address Astra 6.3 High's non-blocking CR-003 review items:** stale committed 2nd `BARRACKS-KNIGHT` funding check (`cr003.cpp:439`), offensive pressure regression on `947735139` (`56–0 W → 0–29 L`, zero training after T70), early-death exposure on `947735254`, and sustained-pressure conversion (`947735032`, Boss `seed=404`). Record the pre-play plan SHA-256 before `run-plan`, evaluate on a fresh unseen cohort including Princess Boss seeds, require independent review, and release if it passes.

TF-001, CR-002 and CR-003 are done. [CR-004](products/code_royale/tickets.json) (P2) and [TF-002](products/troll_farm/tickets.json) (P3) are queued.

## Where the last session ended

- The queue was published with five tickets (TF-001, CR-002 and CR-003 done; CR-004 queued at P2; TF-002 queued at P3). No agent is assigned to either open ticket in the published queue.
- CR-003 v3 (`f922371b`) shipped via `job-1797754269907590471-a8de849b` as Bronze C++ submission `42051591` (readback verified, 2–0 unseen Princess Boss sweep, `+0.25` mean gain, approved by `gpt-6.3-astra` high after catching a P0 `SIGSEGV` in v2 job `job-1797753502151070683-5bfd8413`). At publication time, `42051591` was 23% placed in Bronze (`in_progress: true`); `history/arena.json` retains the settled `42047344` snapshot until `42051591` finishes ranking.
- To inspect the historical runs, use [Code Royale history](products/code_royale/history/) and [Troll Farm history](products/troll_farm/history/). A local database or the live arena may already be newer. Do not overwrite newer records with the snapshot.

## Operating agreement and continuity

- Keep finished work on GitHub `master`. Verify local HEAD against `git ls-remote origin refs/heads/master` after pushing. Update the product guide, portal evidence, ticket history and coverage matrix alongside behavior changes.
- The owner gave standing authorization for ranked submissions to these project bots. No repeated confirmation is needed for an eligible improvement. This does not grant API scopes or permission to edit IDE code, change account settings or deploy to other systems. Avoid resubmitting unchanged code just to restart ranking.
- A fresh agent may have no credentials. Follow the [CodinGame agent instructions](https://www.codingame.com/api/v1/docs/llms.txt) and official device flow if needed. Keep tokens out of Git, logs and chat. Offline work can continue without them.
- No background scheduler or cost meter ships with this checkout. `factory/job.py` refuses `--unattended` while `cost_meter` is `"unknown"`. Keep experiments bounded and report unmeasured usage as unknown. Discuss a large orchestration framework with the owner before adopting one.
- Record work with `python3 -m factory.tickets --actor investigator update CR-003 note "…"` and execute bounded experiments through `python3 -m factory.job`. Completion and publication are separate operations.
- Git restores published history only into an empty queue. Existing SQLite records remain local. There is no automatic export or merge. Follow the [publication checklist](factory/SPEC.md#publishing-a-handoff). Private inputs and raw replay reports are absent from Git, so a fresh clone can inspect the published TF-001 and CR-002 verdicts but cannot recompute them from raw logs alone.

## Prompt for the next agent

> Read HANDOFF.md, factory/SPEC.md and factory/IMPLEMENTATION_PLAN.md on master. Verify the checkout, tickets and offline checks. Pick up CR-003 via `python3 -m factory.job` with the goal of beating the Bronze Boss and reaching Silver in Code Royale. Compare against ranked release 42047344.cpp while keeping bot.cpp frozen. Use an independent reviewer, publish the decision (including negative findings), and update GitHub master, the ticket record and the portal.
