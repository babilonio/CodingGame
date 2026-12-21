# Bot Factory · Project story

## The purpose of the factory

We set out to build a repeatable way to investigate a problem, change software, test it independently and decide whether the evidence justifies a release. Code Royale gives us a small C++ product and an external referee. The longer-term test is whether the same process helps a team working in a large legacy C++ repository with proprietary scripting, Jira tickets and existing QA practices.

In this experiment a strategy issue plays the role of a Jira ticket. Game rules define requirements, replays provide regression cases, a bot submission is a release and battle logs show what happened after release. Promotion adds requirements to a working product. The long-term goal is to give the factory a measurable objective and a budget, then let it propose, implement and verify changes under the owner’s release instructions.

## 2016–2018 · The original puzzle collection

The CodingGame repository began in October 2016. Early work included Python puzzles and Ghost in the Cell in C++. In 2018, Babilonio progressed from Wood 3 to Wood 1 in Code Royale. The Python bot used simple priorities for barracks, mines, towers, fleeing danger and training knights. It became the reference for later comparisons.

## 18 December 2026 · Phases 0 and 1

We kept the legacy solutions and ported Code Royale to C++17. Make builds the bot. Python runs programs, generates controlled inputs, compares decisions and saves evidence. The reusable process runner lives apart from the game rules. The initial suite passed 10 tests, 14 named examples and 11,000 synthetic decisions with no differences from Python.

We moved the work into Codex Cloud and reproduced the baseline from the GitHub checkout at 088d153. A clean checkout lets a reviewer repeat an experiment without relying on the original working directory.

The first live replay reproduced the historical seed-2026 victory, 29–0 in 115 turns. The C++ submission 42038298 reached Bronze. Our first saved snapshot contained 60 Wood 1 wins and a Bronze record of 42 wins and 18 losses. That snapshot is historical. The Arena tab reads the current submission separately.

## The first hypothesis failed a reality check

CR-001 proposed defending before rebuilding missing barracks. In the two-site example, the queen left a friendly tower despite a knight nearby. The behavior was reproducible. It also appeared very rarely in our synthetic data. Only 12 of 11,000 turns included both a missing barracks and a knight within 420 units.

We compared the commands in all 60 Bronze games, covering 5,962 turns. **Every barracks order belonged to the opening sequence.** The proposed rebuild behavior could not explain these losses. We kept the example as a validation case and deferred the strategy change.

Fifteen of the 18 losses ended with the queen destroyed, including 11 by turn 100. The other three ended at the turn limit with less health. Bronze randomizes starting health from 25 to 100. The bot reads health but ignores it when choosing actions. CR-002 asks whether that contributes to early deaths. Ranked logs lack the full state needed to answer this.

## 19 December · Phase 2 tested the tests

An early experiment exposed a serious blind spot. Removing the C++ output flush left every batch comparison green. With stdin open, the bot returned no bytes for 1.5 seconds. A real opponent waits for the response before the next turn. Batch execution hid the problem by closing the stream.

**FACT-001** added a bounded interactive runner. It checks each reply while the program is still running. The Code Royale adapter allows 1,000 ms on the first turn and 50 ms thereafter. It records errors and enforces output limits.

**FACT-002** separated exact port parity from strategy checks. Protected examples guard important behavior. The under-attack decision may change if orders remain valid and repeatable. A three-turn training sequence catches a candidate that only plays the opening. A reviewer can supply additional private cases against a frozen executable.

**FACT-003** added offline paired evaluation. It checks source hashes, rules, seats, opponents and game options before comparing two fresh replays. A win earns one point and a draw earns half a point. Missing or mismatched evidence is inconclusive. An attributable candidate fault fails. A passing screen still needs judgment about sample size and a human release decision.

## Independent reviewers can make mistakes too

We divided the work between implementation and independent review. The two reviewers supplied their own edge cases and checked the same frozen candidate. They shared a machine, so the independence came from who designed the tests. The saved reports record the evidence those agents produced. A report is a record of finished work and does not imply a reviewer is currently running.

The first private review failed on the ordering of two affordable barracks. Checking the distances to the enemy queen showed that the expected order was reversed. One expectation changed, the candidate stayed fixed, and the corrected eight cases passed. A second reviewer supplied six fresh cases that passed on the first run. We preserve the first failure separately from the corrected rerun.

The clean checkout passed **42 tests**. Both validation modes passed 11,000 synthetic turns each. All four temporary defects were detected. A deliberately different defensive choice passed strategy mode and failed port parity, as intended. A five-batch benchmark measured 57.524 ms in Python and 11.126 ms in C++ per 1,000 turns. That is about 5.2× faster locally. It does not predict arena strength.

## The second ranked run

We pushed three commits to factory/phase-2-validation on GitHub, ending at 5d20977. The bot itself stayed unchanged. After the first ranking finished, a new submission was explicitly requested. Submission 42040767 used byte-identical C++ code. The new run finished in Bronze with **38 wins, 21 losses and 1 draw** across 60 battles, a 63.3% win rate. At the end of the run the bot ranked 853rd of 2,327 in Bronze and 1,557th of 6,366 overall. Game 947356757 ended 55–0 after 146 turns. A different score or rank on this run can reflect opponents, maps and starting conditions. The IDE retains the original Python code.

## A second product · Troll Farm

We moved the archived bots and puzzles to **legacy/**, the reusable Python tools to **factory/** and the two C++17 bots to **products/**. All three are on **master**. Each game supplies its own input format, move checks, examples, deliberate defects and replay rules. The two products share the same execution and evidence tools.

The Troll Farm IDE source matched Python submission 40728240. The ranked endpoint reported another ID, 40649521, whose source could not be retrieved. We used the IDE copy as the reference and added a clean exit for local tests. The C++ port matched all 11,000 synthetic decisions. A clean export of the two products passed **60 distinct tests**, including nine shared tests. Each product caught all four of its deliberately broken variants.

## Four official Silver test games

We ran Python and C++ on the same two maps, in both player seats. All **573 replies matched**. Both versions lost 129–278 in 273 turns and won 192–120 in 300 turns. The losing game had 32 blocked moves and the winning game had two. Two games cannot establish a cause, but they suggest checking how trolls choose paths when they compete for a cell. These four tests left the ranked Python bot and the IDE unchanged.

## Silver · A two-point loss

After approval, C++ submission **42044367** finished 120 ranked Troll Farm games with **63 wins, 55 losses and two draws**. In the 159–161 loss in game 947602935, troll 0 repeated the same blocked move for 287 turns. We also won a game with a 271-turn block.

Across all 120 games, the median number of blocked moves was 35 in losses and three in wins. A single troll was blocked at least 20 times in a row in 13 losses and four wins. TF-001 asks whether another legal route could preserve deliveries. The association alone cannot tell us how many games a change would win.

## Phase 3.1 · A queue that survives restarts

The Tickets tab gives each experiment an owner, evidence, acceptance criteria and a history. TF-001 comes first, followed by CR-002. Run checks from a ticket to connect its results to an exact revision. Work stays in the queue until someone changes its status. A restart preserves the history and marks interrupted checks inconclusive.

## Phase 3.2 · The first reviewed candidate

TF-001 followed a blocked worker through two diagnostic replays. The candidate tries another drop-off after two consecutive returns without progress. A separate reviewer rebuilt both versions and identified a risk when another troll moves through the alternative cell. TF-002 tracks that case.

We then compared the two bots in six pairs of fresh Silver tests. The 159–161 loss turned into a **207–161 win**. The longest block fell from 287 turns to two. The other long block fell from 271 to seven. The candidate won four games against the baseline’s three. One loss got worse when the bot switched exits just as the first one cleared.

The only changed outcome was a game used to design the fix. A larger sample chosen without seeing results would give us a better basis for a release. CodinGame accepted the reviewed candidate as Silver submission **42045743**. We fetched the submitted C++ code and confirmed that it matched the tested source byte for byte. Open TF-001 in Tickets to compare the replays.

## Phase 3.3 · Bounded job runner and CR-002

Six instrumented diagnostic replays on Code Royale (exact stdout and score parity, excluded from evaluation) established why the queen died early in Bronze: on **100% of knight-contact turns**, danger mode held the queen stationary issuing `BUILD TOWER` on a single tower while multiple knights surrounded her. Low starting HP alone did not explain the losses (`947227524` started at 50 HP).

To run CR-002 systematically, we added a reusable bounded single-ticket job runner (`factory/job.py`, 10 unit tests) with separate SQLite execution state, exclusive per-ticket claims, actor/lease fencing, atomic game/submit budgets, frozen digest verification, alternating paired-plan execution, independent reviewer separation and readback-verified release reconciliation. Both the CR-002 candidate and `factory/job.py` passed independent read-only audits (including fixing blocked-job exclusivity and readback durability before release).

On an unseen 8-pair evaluation (six lowest eligible `42040767` games across both seats and outcomes plus two unseen Bronze Boss seeds), the isolated CR-002 candidate passed at **+0.375 mean match-point gain** (**5 wins, 3 losses** against **2 wins, 6 losses** for the baseline; 0 worsened, 0 faults; **5W–1L** on Bronze ladder pairs). The job runner submitted the reviewed C++ source as Bronze submission **42047344** and confirmed a byte-for-byte SHA-256 readback match. Finished Bronze rank climbed from **853/2,327 (17.55)** to **237/2,327 (23.05, 39W–21L)**. Independent review queued **CR-003** (P1) to fix an out-of-umbrella kiting spiral observed on Boss `seed=101` (T89) and `947356751` (T79), a zero-income Giant-saving deadlock, stateless home-anchor flipping and a tower-umbrella scoring cliff.

## CR-003 · Cross-provider review caught a P0 crash before shipping

CR-003 built on `42047344.cpp` with persistent state, a turn-0 `home` anchor, forced retreat back into friendly tower umbrellas, smooth coverage scoring, multi-knight shelter checks, Giant training hysteresis, and synchronized double waves. Two exact-parity stderr traces on Bronze Boss `seed=101` and `seed=202` exposed five bottlenecks in v1 (flat knight-pressure clamping, missed Giant training when Boss converted tower `4 → 3`, enemy-half barracks walks, unfunded zero-income barracks rebuilds, and cross-map mine walks with decaying towers). CR-003 v2 turned diagnostics around (`boss_202`: `21–62 L → 57–50 W`; `947356751`: `0–57 L → 43–0 W`) and passed an unseen 8-pair screen at `+0.375` (`boss_303`: `3–43 L → 54–0 W`).

An independent cross-provider review by **Astra 6.3 High (`gpt-6.3-astra`)** blocked release of v2 (`changes_requested`) after catching a reproducible **P0 `SIGSEGV`** (blacklisting the sole critical tower at `stall == 6` left a stale boolean across the 2-iteration replan loop and dereferenced `end()` on an empty vector), a **P2** stale committed `BARRACKS-GIANT` bug, and a **P3** pre-play manifest digest gap. CR-003 v3 (`f922371b`) fixed all three, passed ASan/UBSan on every reproducer and 12,500 synthetic turns, logged its pre-play plan SHA-256 (`f66674bb`) before execution, and passed a **100% fresh unseen 8-pair screen** at **`+0.25` mean gain** (**4W–4L** vs. **2W–6L**, **2–0** unseen Princess Boss sweep on `seed=505` and `seed=606`, early deaths `4 → 1`, ladder neutral `2W–4L`, 0 faults). After Astra 6.3 High approved v3, `factory/job.py` released C++ submission **42051591** with byte-for-byte readback match and queued **CR-004** for non-blocking P2/P3 follow-ups. In Bronze ranking, **42051591** settled at **65 / 2,327** (global **770 / 6,368**, rating **25.51**, gap **1.92** to Princess Boss `27.43`, **41W–18L–1D**), cutting early queen deaths from **15.0% → 5.0%** while doubling turn-limit endings (`14 → 28`).

## CR-004 · The candidate tied the ranked bot

Both versions won four games and lost four. Across six ladder replays and two Princess Boss seeds, **all eight outcomes stayed the same**. The mean gain was **0.000** against a required **+0.125**. That is one net win short over eight pairs.

The scores tell us where to look next. On Boss seed 1111, the candidate won 75–28 compared with 72–36 for CR-003. On seed 1212, it lost 0–41 on turn 96. CR-003 lasted until turn 150 and lost 0–39. Open CR-004 in Tickets to compare the replays. The ticket remains in progress and **CR-003 remains the ranked bot**.

## Today · What is actually automated

The factory builds and validates the checked-in master revision on demand, and `python3 -m factory.job` runs one bounded ticket lifecycle (`start`, `freeze`, `verify --sanitize`, `run-plan` with immutable pre-play cohort freeze and `/limits` pre-check, `review`, `release`, `resume`, `stop`) with crash-safe reconciliation and explicit game/submit budgets. `factory/publish.py` automates ticket export with clean-SQLite restore verification, redacted paired/plan publication, anonymized arena snapshots with overwrite guards, and staged privacy hygiene checks. `factory/observe.py` idempotently ingests post-release battle metrics into `runs/factory/telemetry.sqlite3` and publishes rules-matched cross-release attribution to `products/<product>/history/attribution.json`, which the dashboard renders in the Arena view. Nothing on the web page submits code, launches an online test or changes the IDE.

For Code Royale, **42051591** (`CR-003`) settled at **Bronze 65 / 2,327** (**25.51**, gap **1.92** to Boss `27.43`, **41W–18L–1D**, early deaths **5.0%**), and **CR-004** is in progress at P2 against `42051591.cpp` to fix the stale committed Knight barracks funding check, offensive pressure regression on `947735139`, early loss on `947735254`, and kill conversion. For Troll Farm, **TF-002** remains queued at P3.

**Phase 3.3e** and **Phase 4.1** are now complete (**16 complete, 3 partial, 3 planned**). **Phase 3.3b** (unattended role dispatch) remains partial. **Phase 4.2** would generate and prioritize tickets from battle evidence. **Phase 5** would preserve lessons across runs. **Phase 6** would compare ways of operating the factory using defects caught, false alarms, time, cost and human interventions.

The five-hour allowance is not exposed here, so `factory/job.py` reports `cost_meter` as `"unknown"` and refuses `--unattended` execution until an enforceable spending control exists. No all-day agent scheduler is active.
