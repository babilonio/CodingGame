# Agent handoff · Game bot factory

**Start here.** The owner wants a reusable system that can investigate a software problem, make a change, challenge its own conclusions and deliver a measurable improvement. CodinGame supplies two test products and an external referee. The next product priority is **Code Royale, from Bronze toward Silver**. The next factory milestone is **Phase 3.3**, using a real ticket to automate one development cycle.

[Factory specification](factory/SPEC.md) · [Plan and coverage](factory/IMPLEMENTATION_PLAN.md) · [Operating commands](factory/README.md) · [Project history](factory/portal/public/story.md)

## Resume in a clean checkout

Use [babilonio/CodingGame](https://github.com/babilonio/CodingGame) on `master`. This handoff describes the code and published data at [dd937fa](https://github.com/babilonio/CodingGame/commit/dd937fa). Check for subsequent changes before acting. Commands below run from the repo root on Linux with Git, GNU Make, g++ with C++17 and Python 3.12+ including SQLite. No pip dependencies are required.

```sh
git status -sb
git log -1 --oneline
python3 -m factory.tickets list
python3 -m factory.tickets show CR-002
make check-all
python3 -m unittest -b factory.portal.test_server
python3 -m products.code_royale case under-attack
python3 -m products.code_royale case safe
```

These checks work offline. The ticket CLI initializes a local database on first use. Expect 16 shared tests, 33 Code Royale tests, 29 Troll Farm tests and 7 separate portal tests. Make runs the shared suite twice. Each product must detect four deliberate defects. Some negative tests print failure examples. Check the command exit status and the final suite results.

Run `python3 factory/portal/server.py --cached` in a separate terminal for the [offline portal](http://127.0.0.1:3000/?product=code_royale#tickets). If already running, reuse it. **Run checks** tests a Git archive of local `master`. For uncommitted changes, run the CLI directly. See [portal operation](factory/portal/README.md) for private previews and the optional arena reader.

## Which files actually played?

These are the published snapshots as of 19 December 2026. Recheck live progress, league rules and the current submission before an online experiment.

| Product | Published ranked source | Finished run | What to preserve |
| --- | --- | --- | --- |
| [Code Royale](products/code_royale/README.md) | [bot.cpp](products/code_royale/bot.cpp) · 42040767 | [Bronze 853/2,327](products/code_royale/history/arena.json) · 38 wins, 21 losses, 1 draw | Same C++ source as 42038298. Rating 17.55, boss 27.43. No strategy improvement has shipped yet. |
| [Troll Farm](products/troll_farm/README.md) | [42045743.cpp](products/troll_farm/releases/42045743.cpp) · TF-001 | [Silver 288/726](products/troll_farm/history/arena.json) · 68 wins, 54 losses | The default [bot.cpp](products/troll_farm/bot.cpp) is the older 42044367 parity baseline. Use the released version for the next strength comparison. |

The old handover's `python.royale` module was replaced by `products.code_royale`. The current shared code is under [factory/](factory/). Keep [legacy/](legacy/) frozen. Verify the exact submitted Troll Farm source offline with the following commands.

```sh
python3 -m products.troll_farm.experiments.tf001
cmp build/troll_farm/tf001.cpp products/troll_farm/releases/42045743.cpp
sha256sum products/code_royale/bot.cpp products/troll_farm/releases/42045743.cpp
```

Expected SHA-256 prefixes are `c08e5e0bb52e` and `0a8b83cb7c03`, respectively. The [TF-001 report](products/troll_farm/experiments/TF-001.md) explains the source patch, two diagnostic games, six fresh pairs, independent review, one regression and release. It is the worked example for the next agent. The extra win came from a case used to design the fix. The later arena cohorts had different opponents and maps, so neither result establishes a general win-rate increase.

## Next assignment · CR-002

[Ticket](products/code_royale/tickets.json) · [Events](products/code_royale/history/tickets.json) · [Earlier ranked data](products/code_royale/history/42038298.csv) · [Decision code](products/code_royale/bot.cpp) · [Behavior contracts](products/code_royale/contracts.py)

1. **Check ownership.** CR-002 was queued at P2. If still queued and starting work, use `python3 -m factory.tickets --actor investigator update CR-002 start`. This changes local state. Check for an existing owner before taking over work. The queue is local to one checkout.
2. **Reproduce the loss pattern.** Filter the CSV to Bronze, submission 42038298. Of the 18 losses in 60 games, 15 ended with queen destruction and 11 did so by turn 100. Do not mix these with the newer 60-game run. CR-001 was deferred because every barracks order across 5,962 Bronze turns came during the opening. The synthetic missing-barracks case alone did not justify a rebuild change.
3. **Test a hypothesis.** Bronze starting HP varies from 25 to 100. The bot reads HP but makes queen decisions without it. Investigate [947228060](https://www.codingame.com/replay/947228060) and [947227524](https://www.codingame.com/replay/947227524), both seat 1, plus comparable non-fault wins. Trace starting HP, first enemy contact, tower coverage, available escape routes, commands and HP loss. Specify what counts as contact before comparing. If the evidence does not support a change, record that finding.
4. **Fill the evidence gap.** Ranked text logs lack the full state. Use an instrumented copy for diagnostic test games and keep its stderr private. The [eight CLI targets](products/code_royale/history.json) are all seat 0 and exclude the two losses. Collect fresh metadata for eligible targets in an evaluation checkout. The replay CLI reads the adapter's source file, not a binary passed to `check --candidate`. Verify the source hash for every online request. Keep diagnostic games out of the acceptance sample.
5. **Protect the baseline.** Keep the port intact. Start an isolated experiment under `products/code_royale/experiments/` if justified. Protect the training sequence, gold boundaries and mirrored low-HP fixtures. The 419/420 distance boundary is explicitly tested. If the desired behavior conflicts with a protected case, review the rule and update its tests and mutation anchors separately. Do not loosen a check just to admit a candidate.
6. **Compare and decide.** Freeze a plan before testing, reserving independent games across seats and opponents. Include the league boss when eligible. Track early deaths, match points, remaining HP and invalid actions. Require independent review of the exact source and evidence. Follow the [validation and release procedure](factory/SPEC.md#validation-and-release). Log failures and regressions too.

TF-001 is done. [TF-002](products/troll_farm/tickets.json) is queued at P3. A rerouted carrier may choose a cell where another worker will land en route to a farther target. [947678215](https://www.codingame.com/replay/947678215) and [947679002](https://www.codingame.com/replay/947679002) had long blocks after release. Treat them as investigation leads. Their cause has not been established.

## Where the last session ended

- The queue was published with three tickets and 18 events. TF-001 is done, CR-002 and TF-002 are queued. The two products have 14 archived portal checks and 125 report summaries. No agent is assigned to either open ticket by the published queue.
- To inspect the historical runs, use [Code Royale history](products/code_royale/history/) and [Troll Farm history](products/troll_farm/history/). A local database or the live arena may already be newer. Do not overwrite newer records with the snapshot.
- The [shared replay client](factory/replay.py) can run an eligible replay with `--online`. It has no league-boss matchmaking command or ranked submit command. Earlier releases used authenticated API calls outside the repo. Follow the [service procedure](factory/SPEC.md#credentials-and-failure-handling) for those operations.

## Operating agreement and continuity

- Keep finished work on GitHub `master`. Verify local HEAD against `git ls-remote origin refs/heads/master` after pushing. Update the product guide, portal evidence, ticket history and coverage matrix alongside behavior changes.
- The owner gave standing authorization for ranked submissions to these project bots. No repeated confirmation is needed for an eligible improvement. This does not grant API scopes or permission to edit IDE code, change account settings or deploy to other systems. Avoid resubmitting unchanged code just to restart ranking.
- A fresh agent may have no credentials. Follow the [CodinGame agent instructions](https://www.codingame.com/api/v1/docs/llms.txt) and official device flow if needed. Keep tokens out of Git, logs and chat. Offline work can continue without them.
- No scheduler, background implementation agents or cost meter ship with this checkout. The owner wants economical agents and discussed a ceiling of 20% of a five-hour allowance. The available tools did not expose a reliable meter for that percentage. Keep experiments bounded and report unmeasured usage as unknown. Discuss a large orchestration framework with the owner before adopting one.
- Record work with `python3 -m factory.tickets --actor investigator update CR-002 note "…"`. Use `review`, `revise`, `block` or `complete` with a reason as appropriate. Completion and publication are separate operations.
- Git restores published history only into an empty queue. Existing SQLite records remain local. There is no automatic export or merge. Follow the [publication checklist](factory/SPEC.md#publishing-a-handoff). Private inputs and raw replay reports are absent from Git, so a fresh clone can inspect the published TF-001 verdict but cannot recompute it from raw logs alone.

## Prompt for the next agent

> Read HANDOFF.md, factory/SPEC.md and factory/IMPLEMENTATION_PLAN.md on master. Verify the checkout, tickets and offline checks. Continue CR-002 with the goal of reaching Silver in Code Royale. Start with evidence of early queen deaths and comparable wins. Preserve the baseline, use an independent reviewer, and publish the decision, including negative findings. Apply the smallest reusable Phase 3.3 improvement supported by this work. Keep game rules in the product and update GitHub master, the ticket record and the portal.
