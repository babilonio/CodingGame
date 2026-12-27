# CR-011 · Legend master plan and architecture

**Recommendation — build a clean-sheet CR-011 engine, retain CR-005 as the production control, and qualify the new arena before tuning the new bot.**

The most consequential difference in the replay evidence is **how opponents combine economic preparation, concentrated Knight pressure and defensible positioning**. CR-005 regularly trains earlier, yet opponents produce their second wave sooner relative to their first, maintain better-connected defenses and sustain pressure when our Queen is displaced.

CR-010 improved individual survival decisions without solving that strategic interaction.

I inspected the frozen sources at `8765b99`, verified all 32 earlier replay hashes, matched the nine CR-010 reports against their planned identities and source hashes, examined the ten additional ranked replays, queried telemetry read-only, and verified all nine Kotlin referee file hashes. I also ran in-memory C++ reconstructions and diagnostic proxy matches.

**No repository files were modified, no commits were made, and no network or CodinGame calls were issued.**

---

# 1. Forensic diagnosis

## 1.1 What the evidence establishes

The live logs record commands, referee warnings and terminal scores. They omit the complete turn inputs.

I distinguish three evidence levels throughout this report.

- **Observed** means directly recorded commands, warnings, scores or telemetry.
- **Reconstructed** means the result of replaying both recorded command streams through the audited Gold simulator.
- **Inferred** means a behavioral interpretation consistent with the first two evidence sources.

This distinction matters particularly for mine income, successful construction and the precise cause of combat divergence.

### Production failure distribution

The 100 recorded Gold battles for CR-005 contain 59 wins, 40 losses and one draw, including six opponent-fault wins.

| Failure | Games | Key evidence |
|---|---:|---|
| Queen destroyed | 20 | Mean T172.8, 7.30 training commands, 37.6 tower orders |
| Behind at T250 | 20 | Mean terminal HP 36.30–55.55, 12.95 training commands |
| Death by T100 | 2 | Both seat 1 |
| Lost to repeatedly encountered opponents | 34 | 34 losses across 66 games against repeat opponents |

The two principal objectives deserve equal engineering priority.

1. Prevent the first or second serious attack from dismantling our economy and forcing an unrecoverable retreat.
2. Convert economic advantage and surviving Queen HP into actual enemy damage.

A pure survival improvement addresses only part of the production problem.

## 1.2 The opening and economy gap

I used one baseline game from each of the 20 completed live pairs to avoid counting the same opening twice. These are selected diagnostic matchups, not an unbiased ladder sample.

| Metric | CR-005 | Opponents |
|---|---:|---:|
| Median first Knight barracks request | T5 | T10 |
| Median reconstructed first Knight barracks completion | T8.5 | T11.5 |
| Median first TRAIN | T9.5 | T12.5 |
| Median reconstructed mines at first TRAIN | 1 | 2 |
| Median reconstructed income at first TRAIN | 3 | 4 |
| Median reconstructed cash before first TRAIN | 116 | 147 |
| Median interval to second valid TRAIN | 10 turns | 5 turns |
| Same-barracks first two purchases exactly five turns apart | **1/20** | **12/20** |
| Median explicit MOVE orders through T20 | 2 | 11 |
| Reconstructed BUILD travel turns through T20, total | 178 | 48 |
| Median first three-tower target count by T40 | 2.5 | 2 |
| Median distinct tower targets over game | 5 | 6 |

The ten additional ranked replays independently reproduce the opening pattern. CR-005 executed the five-turn opening double-punch once, opponents six times. Median second-purchase intervals were 12 versus five turns.

**CR-005 spends its starting gold too automatically.** Starting earlier is useful against exposed opponents. Against stronger defenders, frequently delivering four isolated Knights makes it easier to absorb the attack, repair and resume mining before the next wave.

There is an important qualification. Median reconstructed T15 income is actually **5 for CR-005 versus 4 for opponents** in the 20 baseline games. Buying more mines indiscriminately would misunderstand the problem. Our economy often develops adequately after the initial purchase. Its timing, protection and persistence are deficient.

### Opponent-specific findings

The following opening values are reconstructed from the indicated baseline maps, with actual TRAIN timing taken from the logs. Different values separated by `/` correspond to different maps.

| Agent | Maps | Mines / income at first TRAIN | First completed Knight barracks | First two valid TRAIN turns | Characteristic behavior |
|---|---:|---|---|---|---|
| `7048639` | 2 | 3/5 and 2/4 | T14 / T10 | 15→20, 11→18 | Economic preparation, sustained single-barracks pressure, later relocation |
| `7047973` | 2 | 2/6 and 3/6 | T12 / T13 | 13→18, 14→19 | Consistent five-turn double-punch, adaptive siege |
| `1934990` | 1 | 2/3 | T19 | 20→25 | Forward investment and later synchronized two-barracks orders |
| `7002915` | 2 | 1/3 and 1/2 | T41 / T29 | 42→47, 30→35 | Tower-first defense, substantial bank, very forward producer |
| `7050693` | 1 | 2/3 | T10 | 11→21 | Variable opening, rapid site repurposing and aggressive pressure |
| `1887747` | 1 | 2/2 | T9 | 10→33 | Early heavy tower investment, protected kiting, economical harassment |
| `1886843` | 5 | 2 mines, income 3–6 | T10–11 | First T11–12, second valid T17–24 | Explicit movement, compact tower system, Knight-only purchases |

The opponent classes are materially different. A bot optimized against a single generic fortress or rush opponent has little reason to learn all seven interactions.

### Where the economy becomes decisive

Using warning-filtered TRAIN IDs and the barracks types indicated by the command history, the following are spending estimates. Knight-only sequences are especially reliable because each valid purchase costs exactly 80.

| Match against CR-005 | Our estimated spend | Opponent estimated spend | Our result |
|---|---:|---:|---|
| `7048639`, T199 | 480 | 1,660 | 0–75 |
| `7048639`, T250 | 720 | 1,520 | 22–28 |
| `7047973`, T250 | 940 | 1,420 | 11–79 |
| `1934990`, T212 | 800 | 1,040 | 0–7 |
| `7002915`, T190 | 480 | 1,200 | 0–50 |
| `7050693`, T97 | 320 | 880 | 0–1 |

Against `7048639` on the T199 map, both sides had bought three batches through T40. By T150, the comparison was five versus thirteen.

That is a **midgame economic survival and production failure**, extending well beyond opening timing.

## 1.3 Wave stacking and unit mix

### A five-turn double-punch does not require holding 160 gold

The referee gives a player 100 starting gold. A Knight purchase costs 80, produces four Knights and occupies its barracks for five turns.

A purchase on turn `t` advances its training immediately. The batch spawns during structure processing on `t+4`, moves for the first time on `t+5`, and the barracks is available for another purchase on `t+5`.

For uninterrupted income `I`, the earliest two-purchase condition is

\[
G_t \ge 80,\qquad G_t+5I\ge160.
\]

| Secure income | Cash required before first purchase |
|---:|---:|
| 2 | 150 |
| 3 | 145 |
| 4 | 140 |
| 5 | 135 |
| 6 | 130 |
| 8 | 120 |

This directly explains the stronger economic openings.

- `7047973` starts its first purchases with reconstructed cash 148 and 156, income six.
- `7048639` opens one map with 149 cash and income five.
- `1934990` holds approximately 146 at income three.

CR-005's median 116 cash at income three cannot finance the same sequence without a substantial intervening income increase.

### Simultaneous TRAIN must be counted carefully

Against `1934990`, the first baseline replay contains 29 requested barracks IDs. Nine referee warnings reject entire training commands, leaving **13 inferred valid purchases**, including successful simultaneous orders on T103, T125, T148, T168 and T196.

The candidate-side replay contains another three simultaneous orders.

The opponent attempts an intentional synchronized production strategy, but blindly imitating its command stream would reproduce illegal orders.

CR-005 itself issued **12 simultaneous two-Knight-barracks orders across four of its six baseline wins and zero across its 14 losses**. These are highly outcome-selected observations. They support testing synchronized pressure and producer resilience, while providing no causal proof that purchasing a second barracks creates the win.

### Knights dominate actual production

Across the ten Boss streams on five maps, all 134 warning-filtered TRAIN IDs correspond to Knight production.

Across the four completed CR-010 candidate games, all **38 purchases** were Knight purchases. Neither the repeated Giant orders against the Boss nor the Giant construction requests in Pair 2 produced a Giant purchase.

Other strong opponents use Giants selectively.

- `7048639` has approximately 68 Knight and two Giant purchases in four streams.
- `7047973` has approximately 55 Knight and three Giant purchases.
- `7002915` has approximately 51 Knight and one Giant purchase.
- `1887747` uses Knights throughout both streams.

Archer barracks requests occur in the variable `7050693` strategies, but site repurposing makes some exact unit-type attribution ambiguous. There is no convincing evidence here for routine Archer production.

**CR-011 should begin Knight-only.** Giant support should earn admission through a bounded, independently ablated siege mechanism.

## 1.4 Tower geometry and explicit routing

The Boss results reveal more than tower counts.

Across all ten Boss streams, the Boss issued **1,673 MOVEs across 2,488 turns**, approximately 67.2%. Its first 20 turns contained 112 explicit MOVEs and zero reconstructed BUILD travel turns.

CR-005 issued seven explicit MOVEs across its five corresponding baseline openings, with 51 reconstructed BUILD travel turns.

The distinction has tactical consequences. A distant `BUILD` moves the Queen straight toward the site center. It does not navigate around a blocking site or an enemy tower.

On the new Boss map, the reconstructed tower target geometry is particularly informative.

| Side | First three distinct tower targets | First request turns | Pairwise center distances |
|---|---|---|---|
| Boss | 18, 5, 7 | 15, 24, 43 | 237, 256, 255 |
| CR-010 | 9, 20, 17 | 14, 23, 58 | 298, 256, 449 |
| CR-005 | 9, 20, 4 | 14, 23, 60 | 298, 739, 638 |

The Boss creates a compact triangle. CR-010 improves the shape, but its third target comes 15 turns later and leaves a substantially longer edge.

Across the five baseline Boss maps, the median turn of the third distinct tower request is **T35 for the Boss versus T57 for CR-005**. The median largest edge of those first three targets is approximately **282 versus 626 pixels**.

These are target-site geometry measurements. They do not establish that every requested tower was completed or remained alive.

The design implication is nevertheless strong. Evaluate the safety of a **connected kiting region**, including the ability to get from one protected position to another during pursuit.

## 1.5 CR-010 failure A — the 33 Giant orders

The exact same-target request episodes are recoverable from the live log.

| Episode | Target | Turns | Orders |
|---|---:|---|---:|
| 1 | 1 | 106 | 1 |
| 2 | 1 | 115–119 | 5 |
| 3 | 1 | 127–130 | 4 |
| 4 | 1 | 139–145 | 7 |
| 5 | 1 | 162–163 | 2 |
| 6 | 1 | 171–177 | 7 |
| 7 | 0 | 178–179 | 2 |
| 8 | 0 | 185–189 | 5 |
| **Total** | | | **33** |

The target switch on T178 splits two adjacent episodes. There are seven uninterrupted chronological Giant-order sequences and eight same-target trips.

Results:

- 26 orders point at site 1, seven at site 0.
- All 17 training purchases use Knight barracks 3.
- No Giant TRAIN occurs.
- The nominal command reconstruction treats all 33 Giant orders as travel.
- Five of the first five episodes end immediately in a MOVE.

### Code-level cause

The frozen `candidate.cpp` combines the following independent decisions.

1. At line 205, siege becomes desirable whenever enemy tower count is at least three, income is at least six and the turn is below 214.
2. The purchase scheduler makes its choices independently of the proposed construction.
3. At line 269, a missing Giant barracks becomes the requested structure once higher-priority checks clear.
4. Goal selection evaluates distance and static site properties. The existing target receives a 65-point bonus.
5. The danger branch interrupts the macro plan as soon as the nearest Knight enters the danger radius.
6. A later safe turn re-evaluates the same siege predicate and often chooses the same distant site.
7. `commit` permanently activates the comeback mode. It does **not** commit the Queen to a construction project.
8. The anti-stall logic measures small displacement. A Queen moving continuously back and forth can waste dozens of turns without ever becoming "stalled."

The first reconstructed trip starts with approximately 77 gold. The next starts with 51. A Giant costs 140 and requires ten training turns. There is no joint check that traversal, funding, training, Giant arrival and a following Knight wave are feasible.

The T106–T189 interval contains 84 turns. Giant construction requests consume **39.3%** of that period.

The candidate finishes 44–66 despite buying 17 Knight batches. The Boss buys 12 and preserves 66 HP. The problem is the effectiveness of the pressure and the wasted Queen actions.

**Mandatory regression condition:** a failed discretionary project must leave a durable rejection record. It cannot immediately restart merely because the same global economic predicate becomes true again.

## 1.6 CR-010 failure B — Pair 3, T220 to T87

This is the best evidence for replacing the current dodge architecture.

The two bots issue identical commands through T26. The opponent's commands remain identical through T72.

| Turn | CR-005 | CR-010 |
|---|---|---|
| T10 | TRAIN 19 | TRAIN 19 |
| T16–20 | BUILD 7 TOWER | BUILD 7 TOWER |
| T24 | TRAIN 19 | TRAIN 19 |
| T27 | MOVE 1567 970 | MOVE 1562 947 |
| T40–41 | BUILD 15 MINE | BUILD 15 MINE |
| T42 | BUILD 15 MINE | MOVE 1281 892 |
| T43–45 | BUILD 15 TOWER ×3 | MOVE, BUILD 7 TOWER, MOVE |
| T52–57 | BUILD 7 TOWER ×6 | Retreat, including WAIT on T55 and T57 |
| Third TRAIN | T71 | T74 |
| T85 | Fourth TRAIN | Still three purchases |
| Death | T220 | **T87** |

The opponent establishes tower 22 beginning on T13 and orders seven consecutive tower constructions/upgrades. Its first three distinct tower targets have edges approximately 265, 287 and 241 pixels.

The candidate's first three tower targets have edges approximately 457, 624 and 234 pixels.

### What changes in the engine

CR-010 activates its five-substep defensive model once the Queen falls sufficiently behind, with a persistent five-HP deficit trigger. Otherwise it retains the earlier approximation.

The nominal reconstruction at T27 has:

- Queen near `(1506,970)`.
- Approximately 49 versus 55 HP.
- Four pursuing Knights, nearest approximately 51 pixels.
- One 172-HP tower, outside whose range the Queen is already retreating.

At that position, changing the substep setting changes the preferred escape heading dramatically. In a separate in-memory sensitivity test, shifting all four pursuing Knights within a ±2-pixel grid caused CR-010's chosen heading to split between two materially different directions. With the Queen at `(1507,970)`, 16 of 25 perturbations produced the live candidate's T27 target, and nine selected a vertical escape instead.

This is strong evidence of a sensitive defensive decision boundary.

There is also a second mechanism. CR-010 lowers the second-tower income gate under pressure and changes tower geometry preferences. Once the trajectories separate, different touched sites, target eligibility and danger decisions compound.

### The critical failure is the continuation

The Commander spends the first raid escaping toward the bottom-right corner. During the second attack, CR-005 creates and reinforces the nearby tower at 15. CR-010 leaves the site earlier, subsequently issues only one tower order at 7 and spends most of T45–62 moving or waiting.

The next defensive investment is the distant tower at site 3.

The reconstruction predicts CR-010 dying on T61 and CR-005 on T163. Actual deaths were T87 and T220. The reconstructed policy first diverges from recorded actions on T21.

Consequently, a precise claim that the T27 heading alone cost 133 survival turns would exceed the evidence. The verified failure sequence is **a sensitive micro branch followed by failure to preserve a connected second defense and recover production**.

CR-011 needs search that jointly considers immediate hits, coverage after the retreat, structure opportunities and the next incoming attack.

## 1.7 Why 11/11 offline gates failed to transfer

There are three separate problems.

### A. Physics fidelity remains insufficient

The official Kotlin snapshot and inferred current Gold behavior differ.

| Mechanic | Kotlin snapshot | Audited Gold model |
|---|---:|---:|
| Maximum turns | 200 | 250 |
| Knight starting HP | 30 | 25 |
| Spawn collision resolution | Up to 999 sweeps | One sweep in nominal profile |
| Movement fifths | 5 | 5 |

The 250-turn horizon is directly observed. Knight HP and the birth profile are empirical simulator choices supported by the historical audit.

My in-memory replay reproduced the earlier published fidelity results and extended them to CR-010.

| Corpus | Games | Summed absolute terminal HP error | Exact HP pairs | Exact duration | Outcome agreement |
|---|---:|---:|---:|---:|---:|
| CR-007 and CR-008 | 32 | 376 | 0 | 18 | 25 |
| Additional ranked sample | 10 | 162 | 0 | 4 | 8 |
| CR-010 completed games | 8 | 51 | 0 | 4 | 7 |
| **Combined** | **50** | **589** | **0** | **26** | **40** |

For CR-010, the eight matching-policy prefixes under nominal physics are 23, 23, 32, 32, 15, 16, 20 and 20 turns. The median is 21.5.

The converged profile gets all eight CR-010 outcome signs correct but increases their summed HP error from 51 to 64. Both profiles fail to reproduce the actual trajectories.

The existing uncertainty experiment varies one mechanic. It leaves many correlated sources of error unchanged.

### B. Opponent-model error is at least as important

The canonical six-opponent panel contains only three implementation families.

- `empress`, `rampart` and `grow` share the CR-009 opponent engine.
- `wall` and `blitz` share the CR-008 engine.
- `empress_v3` is independent.

The independent Boss proxy's own qualification report acknowledges substantial misses. Against CR-005 it scored approximately 27%, averaged 10.38 training requests, and suffered repeated mine destruction and income collapse.

CR-010 subsequently scored 79.92% against this proxy on qualification. That is a warning that one supposedly important adversary is too exploitable.

I additionally ran the frozen proxies on the four new live diagnostic maps, preserving the recorded seats.

On the Boss map:

| Opponent | CR-005 HP | CR-010 HP | CR-010 Giant orders |
|---|---|---|---:|
| Actual Boss | 14–70 | **44–66** | **33** |
| `empress`, nominal | 60–69 | 67–63 | 5 |
| `empress_v3`, nominal | 27–69 | 54–71 | 0 |
| `empress`, converged | 59–65 | 69–48 | 12 |
| `empress_v3`, converged | 47–66 | 48–67 | 0 |

Neither proxy reproduces the observed Giant-thrashing exposure.

Across the four layouts and six proxies under nominal physics, CR-005 and CR-010 each scored 13/24. Under converged physics, they scored 6/24 and 7/24. These are diagnostic results, excluded from future evaluation.

The live Pair 3 map is equally revealing. Nominal `empress` predicts a CR-010 win by T172, while nominal `blitz` predicts a T53 death. The decisive variable is the opposing policy as much as the collision profile.

### C. Selection and evidence limitations

The hardened arena established a precise advantage **within its specified opponent and physics distribution**. Its confidence intervals describe layout uncertainty.

They provide no confidence interval for the difference between that distribution and live Gold.

Other limitations include:

- The earlier Wave 1 calibration explicitly returned `FAIL` on opponent trust.
- CR-007 and CR-008 retained large simulated gains on that panel.
- The CR-010 gate against CR-007 required improvement over CR-005's score. A 38.20% head-to-head score passed.
- CR-010 scored only 34.69% against CR-008 under nominal physics.
- The live screen stopped after four completed pairs, all baseline losses.
- Three of those four pairs were selected previously lost ranked matchups.
- The five recorded Boss maps all reconstruct to 75 starting HP, with the Boss occupying seat 1.
- In Pair 2, the opponent's first command difference occurs on T3. Our own first difference occurs on T16. The two games already contain distinct opponent decisions.

As an illustration, even a genuine 20% conversion probability on baseline losses yields a 41% probability of converting none of four. The live result is concerning and insufficient to estimate the general advantage precisely.

**The right conclusion is that the arena has not demonstrated transfer reliability.** The four live pairs also reveal specific engineering failures that the qualification did not penalize.

---

# 2. CR-011 bot architecture

## 2.1 Clean-sheet engine

Retain the production parser conventions, observation contract, audited mechanic formulas and frozen bots as references.

Replace the policy implementation.

The current shell's primary weakness is its decision ordering. It calculates purchases, interrupts for danger, greedily selects a structure, and then decides how to travel. These decisions cannot consistently optimize a multi-turn opportunity together.

### Proposed standalone source allocation

| Component | Target source size |
|---|---:|
| Input, observations, geometry primitives | 6 KB |
| Spatial graph and role planning | 12 KB |
| Memory, economy, enemy inference | 9 KB |
| Macro planning and commitment | 11 KB |
| Production scheduler | 8 KB |
| Tactical physics | 18 KB |
| Search and evaluation | 14 KB |
| Integration, legality and fallback | 5 KB |
| **Target** | **83 KB** |

Hard acceptance limit below 100,000 bytes. Reserve approximately 17 KB for necessary corrections.

C++17, standard library only, deterministic ordering, fixed-capacity search storage and no runtime file or network dependencies.

### Core interfaces

```cpp
struct Observation {
    int turn, gold, touched;
    Queen queen[2];
    Site sites[MAX_SITES];
    Unit units[MAX_UNITS];
    int siteCount, unitCount;
};

struct Memory {
    SiteHistory sites[MAX_SITES];
    EnemyEstimate enemy;
    Project active;
    PurchaseSchedule purchases;
    int startHP;
};

struct Decision {
    QueenAction queen;
    TrainAction train;
};

Decision decide(const Observation& o, Memory& m) {
    updateMemory(o, m);
    ThreatForecast danger = forecast(o, m);
    MacroSet goals = proposeProjects(o, m, danger);
    ScheduleSet waves = scheduleWaves(o, m, danger);
    RootSet roots = combine(goals, waves, danger);
    Decision d = search(o, m, roots, danger);
    return validateOrFallback(o, m, d);
}
```

The planner must use the same public observations that a submitted bot receives.

## 2.2 Turn-0 spatial and role planner

### Build a reusable navigation graph

Model the Queen as a radius-30 circle. Inflate every construction site by its radius plus 30, with an additional 3–5-pixel routing margin except at intentional contact endpoints.

Generate:

- 12 boundary waypoints per site.
- Approach points aimed toward each relevant neighboring site.
- A limited number of tangent candidates around blocking sites.
- Home-side escape points and map-edge corridors.
- An explicit approach ring at approximately `site.radius + 31..33` for building.

Connect locally visible points using segment-circle intersection tests. Cache static geometry and shortest-path distances. Reweight dynamic edges each turn.

For each edge calculate:

\[
C(e)=L(e)/60 + 12D_Q(e)+4P_{\mathrm{contact}}(e)
           +2P_{\mathrm{trap}}(e)+P_{\mathrm{exposure}}(e).
\]

Here `D_Q` is predicted enemy tower damage and the remaining terms estimate incoming Knight interception, limited escape directions and unprotected travel. These are initial engineering weights for ablation.

Use Dijkstra or A* over cached adjacency. Evaluate the first movement step with the tactical simulator before issuing it.

An enemy tower should normally make a route inadmissible when the Queen can be targeted. Crossing its range is permissible only when a separately evaluated tactical sequence justifies the risk.

### Assign roles jointly

Generate the best 8–12 candidate opening layouts from a bounded enumeration of home-side roles.

| Role | Placement objective |
|---|---|
| M1 | Accessible within roughly two turns, known or likely sustainable yield |
| M2 | Accessible shortly after M1, protected from the likely attack line |
| M3 | High-return reserve with a safe exit and manageable opening cost |
| K1 | Short route to the opposing Queen's likely defensive area, protected from Queen demolition |
| T1 | Intercepts the earliest probable Knight path |
| T2 | Overlaps T1 and protects a second retreat route |
| T3 | Completes a defensible pocket or covers a material approach gap |
| K2 | Creates a distinct useful arrival line or simultaneous pressure opportunity |

Rank layouts using predicted first-wave arrival, first two purchase times, minimum safe income after a raid, tower overlap, available escape directions, and Queen travel burden.

Starting spatial preferences:

- Adjacent core tower center distances around 230–330 pixels when available.
- Prefer a three-tower system whose largest edge is below approximately 450 pixels.
- Require at least two navigable exits from the planned kiting pocket.
- Penalize routes along a wall that lose friendly coverage while a faster pursuing force remains alive.
- Prefer mined sites off the anticipated Knight/Queen pursuit corridor.

These are soft geometric objectives. Maps with poor available sites must still produce a viable plan.

### Visibility discipline

At turn zero the bot knows site positions and radii but cannot inspect every site's mine cap or reserve.

Maintain remembered cap and depletion information from public observations. Exact initial mine capacities may be inferred from a confidently identified rotational partner whose capacity was observed. Remaining enemy reserve cannot be inferred identically once extraction begins.

Use the generator's publicly supported center bonus as an expectation when selecting unexplored sites. Never give the production planner a seed or hidden simulator state.

### Construction contract

**Emit BUILD only when `touched == target` and the target remains legal.**

All travel uses `MOVE`. The approach planner selects an exact contact endpoint, validates the path, and rechecks the following observation.

This removes the ambiguity between an intended construction and a turn spent attempting to reach it.

## 2.3 Economy, threat inference and commitment

### Opening modes

Select an opening by predicting the first useful attack and first incoming threat.

| Mode | Entry condition | Objective |
|---|---|---|
| Stable double-punch | Two productive sites available and first enemy contact permits setup | Income 4–6, K1 around T9–14, two purchases five turns apart |
| Protected boom | Rich third mine is safe and enemy production is delayed | Income 6–8, connected wall, paired pressure |
| Fast pressure | Exposed enemy economy, low HP race or unusually strong forward route | One immediate batch with a credible follow-up |
| Anti-rush | Enemy barracks or bank permits contact before planned defenses | Preserve secure income, establish T1 early, avoid exposed mine detours |

The initial default is the stable double-punch.

A third mine requires positive projected return over a 30–45-turn horizon after accounting for travel, upgrades, exposure and delayed production.

A mine producing two gold for only four turns before predictable demolition is generally a poor investment.

### Enemy economy estimator

Maintain bounded uncertainty rather than a single guessed cash value.

```cpp
struct EnemyEstimate {
    int cashLow, cashHigh;
    int incomeLow, incomeHigh;
    MineEstimate mine[MAX_SITES];
    int earliestPurchase[3];
    int earliestContact;
};
```

Track:

- Initial enemy cash of 100.
- Public barracks construction and training timer transitions.
- Inferred purchase expenses when a ready barracks starts training.
- Enemy mine creation, changes, disappearance and visible production.
- Plausible hidden production bounds derived from age and capacity.
- A small set of consistent economy hypotheses.

A newly observed hidden mine starts at rate one. Its maximum possible rate increases only on turns where the enemy Queen could have upgraded it.

Maintain approximately 8–16 deterministic hypotheses, pruning those inconsistent with observed purchases and visible state.

Use the aggressive affordable hypothesis to schedule defense. Use the central estimate for offensive trade-offs.

The most useful outputs are:

- Earliest possible next opposing purchase.
- Probability or feasibility of another batch five turns later.
- Earliest plausible simultaneous purchase.
- Expected lane arrival distribution of already training batches.

### Persistent projects

Every macro action is a project.

```cpp
struct Project {
    Role role;
    int site;
    int started;
    int deadline;
    int eta;
    int bestRemaining;
    int stagnantTurns;
    int interruptions;
    int promisedGold;
    int usefulBy;
    bool discretionary;
};
```

Required invariants:

1. A project retains its target until completed, invalidated or explicitly abandoned.
2. Switching between discretionary targets requires a meaningful utility improvement after subtracting switching cost.
3. Two consecutive turns without meaningful route progress trigger replanning.
4. After three ineffective turns, abandon the project and apply a 12-turn site-and-role cooldown.
5. After two interrupted attempts at the same discretionary project within 30 turns, suppress it for at least 25 turns.
6. A discretionary project cannot start unless its route, construction, funding and useful completion fit before its deadline.
7. Emergency evasions suspend a project briefly. They do not erase its elapsed travel or previous interruptions.
8. A single interrupted route cannot consume more than its planned travel budget plus three turns without explicit reauthorization from the planner.
9. Never replace the last functioning Knight barracks for optional construction.
10. Never sacrifice the last sustainable income source for a speculative tower when a viable protected alternative exists.

Count progress using shortest safe route cost to the intended approach point, independent of raw Queen displacement.

### Second barracks policy

A second barracks is valuable when the economic constraint is pressure concentration, timing or lane access.

Build it when all of the following hold:

- K1 remains available.
- A second position improves predicted contact timing, survivability or attack geometry.
- A synchronized 160-gold purchase is feasible within approximately 8–12 turns, or K1 is at credible risk of demolition.
- The required trip does not sacrifice an imminent defensive opportunity.
- The new barracks can generate at least one useful batch before the horizon.

At income six, an 80-gold purchase every five turns is unsustainable. The primary value of K2 at that income is a staged burst, redundancy or positioning.

### Giants and Archers

**Initial production default: zero Giants and zero Archers.**

Run a separate Giant experiment after the Knight-only engine passes its structural tests.

Permit one Giant only when:

- The opponent has a durable tower barrier across likely Knight routes.
- A legal site is reachable within a validated safe route.
- The Giant's 140-gold purchase and a following 80-gold Knight purchase are forecast to be affordable.
- A trained Giant can reach a tower while a follow-up Knight wave can still exploit the opening.
- The projected incremental enemy damage exceeds the alternative Knight sequence.
- No active or training Giant already consumes the budget.

A Giant has speed 50 and removes 80 tower HP per contact turn. Its expected lifetime, approach direction, enemy repairs and incoming Archer fire matter.

Archers remain disabled unless a separate experiment establishes positive value against a recurring observed threat. Their attacks target enemy creeps, with two damage normally and ten against Giants. They cannot directly damage the opposing Queen.

## 2.4 Training and pressure scheduler

The scheduler should evaluate a small set of future purchase sequences instead of greedily iterating ready barracks.

### Candidate schedules

1. Immediate single Knight purchase.
2. Wait up to five turns for a same-barracks double-punch.
3. Purchase now and reserve the follow-up at `t+5`.
4. Wait for 160 gold and simultaneously purchase from two barracks.
5. Stagger two barracks to align arrival times.
6. Emergency counterattack.
7. Optional Giant-assisted attack.
8. Hold cash where no useful attack can arrive.

Use a 20–35-turn economy and arrival forecast, recomputed every turn.

```cpp
for (Schedule s : feasibleSchedules) {
    projectGuaranteedIncome(s);
    enforceReadyTimers(s);
    predictSpawnAndArrival(s);
    estimateTowerInterception(s);
    estimateQueenDamage(s);
    penalizeUnspentUsefulOpportunities(s);
}
```

### Arrival timing

For a purchase at turn `t`, duration `B`, and estimated post-spawn travel `L`:

\[
T_{\text{first attack}}\approx
t+B-1+\lceil L/v\rceil.
\]

Use simulated movement and collision corrections for final scoring.

A farther barracks may therefore need to buy first. If two routes differ by 300 pixels, a roughly three-turn purchase offset may concentrate contact better than simultaneous TRAIN.

### Tower-breaking calculation

The audited tower radius is

\[
R(H,r)=\left\lfloor\sqrt{\frac{1000H+\pi r^2}{\pi}}\right\rfloor.
\]

For a radius-75 site:

| Tower HP | Approximate attack radius |
|---:|---:|
| 196 | 260 |
| 400 | 364 |
| 600 | 443 |
| 796 | 508 |

A tower attacks one target per turn. Its damage against a creep at center distance `d` is

\[
3+\left\lfloor\frac{R-d+r}{200}\right\rfloor.
\]

Against the Queen the base is one.

Each live-Gold Knight begins with approximately 25 HP and also loses one HP per turn. A four-Knight batch has 100 aggregate initial HP. Eight simultaneous Knights have 200, but actual damage depends on how long they remain exposed, target selection and pursuit collisions.

For illustration, four Knights spending ten turns in transit lose 40 aggregate HP to aging. If two towers then obtain five shots each at average damage four, another 40 is lost. Remaining potential is small before accounting for subsequent fire.

An eight-Knight burst increases the chance that some attackers survive long enough to make repeated Queen contact. The scheduler should evaluate target-level survival rather than dividing total HP by average tower DPS.

### Emergency purchases

Knights pursue the opposing Queen. They do not actively defend ours.

An emergency Knight purchase is justified by a credible faster lethal race, forced enemy retreat, demolition pressure or tower distraction. If our Queen is about to die and the enemy is unreachable, reserve the survival action and consider genuine defensive options.

### Endgame

Use remaining turns and HP difference continuously.

- **Leading:** minimize worst-case incoming damage, preserve connected escape space, avoid unnecessary Queen exposure, and maintain attacks that constrain the opposing Queen.
- **Trailing:** prioritize damage that can arrive before T250, including measured risk-taking and protected forward production.
- **Close finish:** evaluate terminal HP and attack races directly.

Remove purely cosmetic late purchases. On the Boss candidate game, the T249 Knight purchase cannot generate a moving batch before the horizon. Pair 1 includes an equally ineffective T250 purchase.

Track both purchases and **useful completed batches that actually reach an engagement**.

## 2.5 Real multi-turn search

### Recommended algorithm

Use **hierarchical receding-horizon search**.

The macro planner proposes economy, construction, defense and production alternatives. A collision-aware beam search evaluates Queen trajectories jointly with those alternatives.

Full game-tree minimax over 250 turns is unnecessary and computationally unrealistic. Fully independent static heading rollouts are too restrictive.

### State representation

Use fixed-size, contiguous structures.

```cpp
struct TacticalState {
    Queen q[2];
    Unit units[MAX_LOCAL_UNITS];
    SiteState sites[MAX_SITES];
    int unitCount;
    int gold[2];
    int turn;
    Objective objective;
    ScoreComponents score;
};
```

Separate immutable geometry from mutable unit/site data. Preserve simulator entity ordering even when using a spatial acceleration structure.

### Search budget

| Situation | Root actions | Beam width | Successors | Horizon |
|---|---:|---:|---:|---:|
| Quiet economy | 6–8 | 4 | 3 | 4 turns |
| Approaching raid | 10–14 | 6 | 4 | 6 turns |
| Contact and retreat | 14–18 | 8 | 4–5 | 7–8 turns |
| Critical endgame | 12–16 | 6 | 4 | Up to 10 turns |

Generate actions from:

- Current project approach.
- Two alternate tangent routes.
- Friendly tower overlap centers.
- Escape corridor directions.
- Tangential kiting around the nearest friendly site.
- Immediate legal mine, tower or barracks construction.
- Staying still when beneficial.
- A small set of additional headings.

Allow the beam to change direction at every simulated turn. Preserve diversity by first action, coverage region and macro objective.

### Tactical mechanics

Port the audited model with the following ordering.

1. Validate and charge training.
2. Apply Queen movement and schedule legal builds.
3. Execute builds and resolve contested site parity.
4. Move creeps for five fifth-turn steps with ordered collision sweeps.
5. Apply attacks and structure demolition.
6. Apply creep aging.
7. Process structures in site order.
8. Resolve spawning, remove dead units and snap positions.

Important details include new towers having zero attack radius on their first action, strict Knight contact below 55, tower damage including site radius, and dead creeps remaining eligible for tower target selection until cleanup.

CR-010's local pursuit model omits or approximates several of these interactions.

### Evaluation function

Use a lexicographic terminal component followed by a bounded heuristic.

\[
\begin{aligned}
V(s) ={}& V_{\rm terminal}
+ 100(H_{\rm own}-H_{\rm enemy})\\
&- 110D_{\rm own,next}
+ 95D_{\rm enemy,next}\\
&+ 18I_{\rm secure}
+ 0.15G_{\rm usable}\\
&+ 12C_{\rm escape}
+ 8C_{\rm overlap}\\
&+ 20W_{\rm arriving}
- 15R_{\rm trapped}
- 8T_{\rm wasted}.
\end{aligned}
\]

These coefficients are suggested initial values. Normalize components, document units, and ablate them.

A forced death must dominate all nonterminal rewards. When a win is unavoidable, prefer the safest continuation.

Use a continuation evaluator beyond the tactical horizon. In particular, estimate whether a seemingly safe endpoint becomes trapped when the next batch arrives.

### Opponent responses

Use three bounded opponent Queen forecasts.

- Continue current travel or repair behavior.
- Retreat toward protected space.
- Execute the most credible aggressive interception or demolition.

Creeps follow referee movement rules. Predicted production comes from the enemy economy estimates.

Use a central estimate plus weighted downside across opponent responses. Avoid full adversarial branching at every simulated turn.

### Robustness to micro-drift

Evaluate leading root decisions under a small deterministic ensemble.

- Nominal Gold mechanics.
- Converged spawn separation when a birth occurs.
- Two coherent ±2-pixel local contact perturbations.
- One additional adverse perturbation around a near-threshold contact when warranted.

Ranking can use

\[
V_{\rm robust}=0.6\,\mathrm{mean}(V)+0.4\,\min(V).
\]

Give priority to avoiding death across plausible variations. Penalize actions whose entire value depends on a one-pixel touch, tower boundary or dodge threshold.

Re-anchor all predicted state from actual public input every turn.

### Latency engineering

Set an initial cap of approximately 250–350 nominal tactical state transitions per danger turn, followed by bounded robust re-evaluation of the top three or four roots.

| Work | Initial budget |
|---|---:|
| Observation, state update and threat forecast | 0.5 ms |
| Macro and route generation | 1.5 ms |
| Purchase scheduling | 1 ms |
| Main beam search | 12 ms |
| Robust finalist evaluation | 5 ms |
| Validation and reserve | 3 ms |
| **Target danger-turn budget** | **23 ms** |

Use fixed deterministic work quotas, preallocated arrays, cached geometry, stable tie-breaking, no per-node allocation, and cheap safe fallback actions computed before expensive work.

Require measured release-build p99 ≤25 ms, observed maximum ≤35 ms on adversarial testing, and turn-zero p99 ≤300 ms with maximum ≤500 ms.

Absolute zero TLE risk cannot be guaranteed from an architectural specification or local benchmark. These are conservative acceptance targets with substantial reserve below the stated platform limits.

---

# 3. CR-011 offline arena and anti-mirage calibration

## 3.1 Arena architecture

Keep the existing exact matrix validation, source manifests, compiler dependency hashes, warning checks, exact half-point scores and whole-layout bootstrap machinery.

Replace the assumption that passing a fixed legacy panel establishes competitive readiness.

Every new opponent must implement a narrow interface:

```cpp
Decision play(const PublicView& view);
```

The interface exposes only:

- Current turn and remaining turns.
- Own gold and touched site.
- Public sites and units.
- Public observations remembered from earlier turns.

It must not expose the seed, enemy gold, hidden reserves, simulator internals, future state or candidate identity.

Verify this with paired hidden-state mutations that preserve the public observation and require identical opponent actions.

## 3.2 Independent opponent families

Implement at least six strategically distinct families, including independently written Boss-style implementations.

| Family | Required behavior | Evidence |
|---|---|---|
| Economic double-punch | 2–3 mines, income 4–6, delayed first purchase, projected five-turn repeat | `7048639`, `7047973` |
| Synchronized producer | Forward K1, bank for K2, synchronized or arrival-aligned eight-Knight pressure | `1934990` |
| Compact fortress | Explicit MOVE, two early mines, K1 around T10–11, compact tower triangle and pursuit-aware repair | `1886843` |
| Delayed forward pressure | Early towers, one protected initial mine, bank 150–220, K1 around T29–41 | `7002915` |
| Aggressive adaptive | Multiple plausible openings, early site conversion, forward pressure, selective Giant | `7050693` |
| Heavy defensive counterattack | Early tower reinforcement toward 700–800 HP, protected movement, intermittent attacks while expanding the tower system | `1887747` |

Add one independently implemented Boss stress variant with a different movement algorithm and economy recovery policy. Do not have the independent version call the candidate's search or the other Boss model.

Keep actual opponents' identifiers exclusively in diagnostic provenance. The submitted bot must not identify, recognize or specialize against named agents.

### Behavioral qualification before opponent strength

For each family, predeclare observable distributions and event frequencies:

- First two training times.
- First Knight barracks and tower cadence.
- Explicit MOVE fraction through T20.
- Unique tower targets and early target geometry.
- Validity-adjusted simultaneous TRAIN frequency.
- Late purchase exposure and pressure continuity.
- Time spent without secure income after raids.
- Recovery after losing a mine or forward barracks.

Measure these against multiple control policies.

Approximate Boss-style opening targets include:

- First mine request on T1 in at least 90% of games.
- Median first Knight barracks in T9–13.
- Median first TRAIN in T10–14.
- Median first tower in T13–18.
- Approximately 8–14 MOVEs in the first 20 turns.
- A connected early tower system with materially overlapping coverage.
- Knight-dominated production and continued economic recovery.

Do not force a proxy to match exact live command counts regardless of board state. Evaluate heavy pressure and uncontested economy separately.

A proxy that achieves its opening signature but repeatedly loses all income under ordinary control attacks is unsuitable as the primary qualification opponent.

## 3.3 Physics and uncertainty profiles

Use four fixed profiles.

| Profile | Purpose |
|---|---|
| `gold` | Audited nominal Gold mechanics |
| `converged` | Alternative post-birth collision convergence |
| `drift_a` | Deterministic small spawn-position and separation perturbation |
| `drift_b` | Complementary adverse perturbation, especially around threshold-sensitive contact |

The drift profiles are uncertainty stress tests. Label them accordingly. Do not present their parameters as discovered live referee mechanics.

Use identical perturbation generation for candidate and controls, derived from layout, seat, turn and event index. Preserve rotational fairness and the order of public observations.

Keep a separate Kotlin-pinned mechanics suite at 200 turns and 30 Knight HP for referee-port verification.

### Fidelity acceptance

Before changing physics, reproduce the 50-game audit:

- 589 summed absolute HP error.
- 26/50 exact durations.
- 40/50 outcome signs.
- Zero exact terminal HP pairs.

Measure command-prefix length, first divergence category, terminal error, game duration, warnings and score sign separately.

A proposed physics modification should improve aggregate error and maintain performance across earlier screens, CR-010 and the ranked sample. Reject improvements caused by one isolated split or unsupported mechanics.

If no better model emerges, retain the audited simulator and propagate uncertainty into qualification.

## 3.4 Historical control matrix

Freeze the exact source identities for CR-005, CR-007, CR-008, CR-009 and CR-010.

Every control runs against:

1. Every new opponent family.
2. Both independent Boss-style policies.
3. The other frozen controls.
4. Both seats.
5. Every physics profile.
6. All predeclared starting-HP and map-geometry strata.

Report absolute score and paired gain against CR-005 separately.

### Anti-mirage criteria

The earlier calibration attempted to compare proxy gains with a two-map Boss delta of −50 percentage points. That evidence is far too sparse for precise numeric matching.

Replace it with the following tests.

#### Test A — failure-mode detection

The evaluator must detect the actual risks exhibited by known controls.

| Control | Required diagnostic |
|---|---|
| CR-007 | Enemy HP inflation or insufficient offensive conversion under resistant opponents |
| CR-008 | Late Knight/pressure losses, lost baseline wins or economic interruption |
| CR-009 | Real uncertainty around the modest overall advantage, without assigning an invented live result |
| CR-010 | Discretionary-project thrashing, susceptibility to early defensive collapse, or failure to convert against strong families |

Use scenario suites to verify that the measurement system detects these mechanisms. Do not require exact replay outcomes.

#### Test B — synthetic negative controls

Create deliberately damaged variants with one known weakness each:

- Disable useful late training.
- Remove route avoidance.
- Reintroduce unlimited interrupted siege pursuit.
- Disable second-wave reservation.
- Replace tactical search with a fixed heading when threatened.

Each must fail its applicable structural gate on purpose-built scenarios. A gate that cannot detect its own injected fault is invalid.

#### Test C — historical false-positive audit

Apply the same complete proposed release gate to the frozen historical candidates.

- CR-007 and CR-008 should not both receive unconditional release recommendations.
- CR-010 should not receive automatic endorsement solely because it beats legacy proxies.
- CR-009 has no live comparison and must remain an unlabeled control.

If historical candidates still clear every new gate, investigate missing opponent behavior and insensitive metrics. Do not tune a threshold solely until a named historical candidate fails.

#### Test D — leave-family-out stability

For each control and new candidate, recompute gains after removing each opponent family in turn.

Require positive overall gains after removal of every individual family for a release candidate. Report the worst removed family, HP band, seat and layout geometry.

Use equal family weights. Multiple variants of the same opponent implementation must share one family's weight.

#### Test E — genuine predictive validation

Freeze the arena before strategy tuning. Preserve fresh live evidence for subsequent prospective validation.

Historical replay analysis can expose false confidence. It cannot prove that the simulator predicts a new live opponent distribution.

## 3.5 Structural metrics missing from CR-010

Add turn-event telemetry.

| Metric | Definition |
|---|---|
| Project abandonment | Planned construction abandoned before successful completion |
| Wasted project travel | Travel turns spent on abandoned objectives |
| Repeated failed project | Same site and role restarted within cooldown |
| Useful Knight batch | Completed batch obtaining engagement before death or horizon |
| Pressure gap | Longest period without an approaching or engaged useful Knight batch |
| Raid recovery | Turns to restore secure income after a mine loss |
| Protected income | Income from mines not forecast to be demolished shortly |
| Connected defense | Time with a reachable overlapping tower region |
| Unprotected retreat | Pursuit turns spent outside useful friendly tower cover |
| Fragile decision | Tactical root whose preferred action changes under small perturbation |
| Early catastrophe | Queen death by T100, including paired survival regression |
| Conversion | Baseline loss becoming a draw or win |
| Retention | Baseline win remaining a win |

Record both accepted purchases and actual completed batches. Continue to report requested orders for comparison to live logs.

Late-game metrics should include:

- T181+ purchases per exposed turn.
- T181+ completed Knight batches.
- T181+ Knight contact damage.
- Unproductive late purchases.
- Separate figures for common surviving pairs and all baseline-exposed pairs.

This prevents survivor-only comparisons from hiding early deaths.

## 3.6 Clean splits

Create new splits with an auditable exclusion registry.

| Split | Layouts | Purpose |
|---|---:|---|
| Diagnostic | Historical replay maps only | Physics and failure reproduction |
| Arena calibration | 96 | Opponent qualification and historical controls |
| Strategy development | 96 | Bounded candidate experiments |
| Integration validation | 160 | Single frozen integration comparison |
| Final qualification | 480 | One-shot sealed qualification |

Generate fresh effective 48-bit Java RNG seeds. Exclude every previously used seed, including all earlier development, calibration, validation, live and sealed layouts.

**Never run CR-011 tuning or qualification on `cr010/holdout.seeds`.**

Maintain a spent-split ledger. Hash both the raw seed list and effective seed identities. Freeze all sources, dependencies, scorer thresholds and selection rules before exposing the next split.

Balance final qualification across all 16 starting HP values, 30 layouts each. Include map strata for poor home income, rich home income, narrow corridors, exposed forward producers and weak tower connectivity.

An integration failure spends its split. A revised candidate receives a fresh validation split.

## 3.7 Proposed final offline gate

The following are proposed engineering acceptance thresholds, to be frozen after arena calibration and before candidate optimization.

| Gate | Requirement |
|---|---|
| Nominal overall | ≥ +8 pp vs CR-005, whole-layout 95% lower bound > +3 pp |
| Converged overall | ≥ +5 pp, lower bound > 0 |
| Drift profiles | Positive gain on each, worst ≥ +2 pp |
| Boss family | ≥55% aggregate score and ≥+5 pp gain on nominal, positive gain on each independent Boss model |
| Resistant families | Positive aggregate gain against double-punch, synchronized and heavy-defense opponents |
| Worst family | ≥−2 pp on each primary family |
| Historical H2H | ≥55% vs CR-005, ≥52% vs CR-010, report and require material improvement over baseline against CR-007/008/009 |
| Enemy terminal HP | Non-increasing overall and Boss-family mean, no primary family inflation above +1 HP |
| Early deaths | No overall increase by T100, no material seat-1 or low-HP regression |
| Win retention | ≥85% overall and ≥80% within each adequately populated primary family |
| Late production | ≥95% baseline useful Knight batch rate and late contact rate overall |
| Thrash | Zero cooldown violations and bounded wasted discretionary travel |
| Stability | Positive leave-one-family-out overall gains |
| Hygiene | Zero illegal commands, faults, missing rows, unexplained warnings or sanitizer failures |
| Latency | p99 ≤25 ms, measured maximum ≤35 ms, turn-zero maximum ≤500 ms |

Use layout-clustered bootstrap intervals, equal family weighting and predeclared subgroup sample requirements. Publish all failed gates.

The stricter gains provide engineering headroom. They are not estimates of guaranteed ladder improvement.

---

# 4. Execution roadmap

## 4.1 Ownership and common contract

Allocate approximately **90% of implementation and experiment effort to DeepSeek V4.1 Flash and 10% to Astra review**. Four DeepSeek workers maximum per wave. Astra reviews occur at explicit barriers.

All owned directories below are relative to `products/code_royale/experiments/cr011/`.

Every worker must deliver:

- A documented hypothesis and bounded configuration ledger, including negative results.
- Strict C++17 compilation with warnings treated as errors for C++ components.
- Unit and edge-case tests.
- ASan+UBSan coverage for owned C++ and integrated test harnesses.
- A deterministic repeated-run test.
- Public-observation, legality and interface contract tests.
- Release-build latency or harness throughput measurements.
- Exact dependency and artifact hashes.
- No edits to frozen controls, production sources or other workers' directories.

For Python-only workers, sanitizer requirements apply to the C++ fixtures and integration binaries they invoke.

An eight-configuration limit includes failed behavior-changing revisions. Bug fixes must be documented. No hidden adaptive sweep.

## Wave 0 — evidence and measurement foundations

**Prerequisite:** preserve CR-005 and CR-010 hashes.

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-0A | `w0/forensics/` | Sanitized 50-game replay parser, warning-aware purchase attribution and paired event tables | 1 | Reproduce observed scores, report hashes, 12/20 versus 1/20 opening doubles and 33 Giant orders |
| DS-0B | `w0/physics/` | Frozen simulator adapter, mechanics tests and bounded drift profiles | 6 | Reproduce the 589-error nominal audit and explain any proposed departures |
| DS-0C | `w0/metrics/` | Event schema, abandonment, pressure, coverage, recovery and useful-batch instrumentation | 2 | Synthetic event tests detect each prescribed positive and negative case |
| DS-0D | `w0/contracts/` | PublicView API, control adapters, split registry, exact matrix contracts and latency runner | 2 | Hidden-state mutation tests, corrupt-cache tests, duplicate effective seed rejection |

**Astra review 1 — 1.5% of total effort.** Audit evidence labeling, referee ordering, visibility boundaries, public interfaces, historical seed exclusions and the proposed marginal metrics.

Stop before opponent tuning if the arena cannot reproduce the baseline evidence.

## Wave 1 — independent opponent implementations

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-1A | `w1/economic/` | Economic double-punch and synchronized-producer families | 8 total | Both generate legal intended bursts, including delayed purchase and simultaneous orders |
| DS-1B | `w1/fortress/` | Compact explicit-MOVE Boss-style policy | 8 | Opening behavior, connected tower geometry, economy recovery and late pressure pass |
| DS-1C | `w1/pressure/` | Delayed forward-pressure and variable aggressive policies | 8 total | Distinct timing distributions, reliable forward production and legal repurposing |
| DS-1D | `w1/counter/` | Independent heavy-defense policy and second Boss-style stress opponent | 8 total | Heavy tower behavior, protected retreat and independent movement implementation verified |

Each worker must test against multiple frozen controls. A policy that defeats a single control through a narrow exploit is insufficient.

No opponent worker may import the CR-011 candidate strategy or another opponent's decision code.

## Wave 2 — arena qualification and freeze

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-2A | `w2/arena/` | Full control matrix with family weights, both seats and four profiles | 2 | Exact keys, reproducible scores and cache integrity |
| DS-2B | `w2/calibration/` | Historical false-positive assessment, behavioral distributions and leave-family-out report | 2 | Historical failures receive explicit risk evidence, no unconditional mirage verdict |
| DS-2C | `w2/negative_controls/` | Five synthetic policy faults and scenario suite | 6 | All injected failure mechanisms detected by their intended metrics |
| DS-2D | `w2/qualification/` | Frozen score specification, split manifest and end-to-end harness | 2 | Independently reproduce a sample of scores and reject malformed or incomplete matrices |

**Astra review 2 — 2% of total effort.**

This is the architecture's most important review. Check:

- Whether opponents are genuinely independent.
- Whether any policy sees hidden state.
- Whether calibration depends on the exact outcome of two historical Boss pairs.
- Whether CR-010's Giant loop and Pair 3 vulnerability are measurable.
- Whether historical controls could still pass through family weighting or survivor bias.
- Whether the final gate is frozen before candidate experiments.

**No strategic tuning until this review passes.**

## Wave 3 — clean-sheet engine components

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-3A | `w3/spatial/` | Navigation graph, explicit MOVE paths, home-side role assignment and connected defense scoring | 6 | Zero illegal contact builds, safe routing around blocking sites and tower zones, two-exit pocket scenarios |
| DS-3B | `w3/economy/` | Mine memory, opponent economy bounds, opening modes and persistent project manager | 6 | Correct hidden-income bounds, no immediate interrupted-project restart, bounded abandonment |
| DS-3C | `w3/production/` | Purchase scheduler, batch arrival alignment, endgame feasibility and optional Giant experiment | 8 | Correct 80/160-gold rules, cooldowns, no duplicate IDs, no knowingly useless late purchase |
| DS-3D | `w3/tactical/` | Compact tactical simulator and collision-aware multi-turn beam search | 8 | Audited local mechanics, direction-changing search, perturbation stability and compliance with tactical time budget |

Use common, frozen interfaces from Wave 0. Each component must work independently against synthetic fixtures before integration.

**Astra review 3 — 1.5% of total effort.** Review the tactical transition order, fixed-work limits, allocation bounds, deadline handling, Giant admission criteria and the interaction between emergency movement and project memory.

## Wave 4 — integration and bounded ablation

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-4A | `w4/integration/` | Standalone CR-011 assembly and decision orchestration | 8 | Complete deterministic two-line protocol, standalone source <100,000 bytes |
| DS-4B | `w4/ablation/` | Matched component-removal and interaction experiments | 8 | Identify contribution of each retained discretionary component across physics profiles |
| DS-4C | `w4/stress/` | Contact perturbations, project loops, low-HP races, economy collapse and endgame stress scenarios | 4 | No invariant violation, no recurring early catastrophe or unbounded project |
| DS-4D | `w4/performance/` | Strict compilation, standalone-vs-adapter equivalence, adversarial latency and memory testing | 4 | Zero divergent outputs, sanitizers clean, latency and source size pass |

Suggested eight integration configurations:

1. Clean-sheet core, immediate Knight purchases, deterministic safety fallback.
2. Core plus spatial planning.
3. Core plus production scheduling.
4. Core plus collision-aware tactical search.
5. Spatial planning and production scheduling.
6. Spatial planning and tactical search.
7. Full Knight-only engine.
8. Full engine with conditional Giant support.

The project manager and legality contract remain active in every configuration. The optional Giant variant must demonstrate added value after accounting for its impact on Knight continuity and Queen travel.

Choose the candidate with the best predeclared robust qualification objective. Freeze one standalone source.

**Astra review 4 — 1.5% of total effort.** Check selection bias, component interactions, source equivalence, latency and whether the winning configuration actually addresses the live failures.

## Wave 5 — fresh validation and sealed qualification

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-5A | `w5/validation/` | Single frozen candidate on 160 fresh validation layouts | 1 | All predeclared validation gates pass |
| DS-5B | `w5/sealed/` | One-shot 480-layout final qualification after validation acceptance | 1 | All final gates pass without threshold changes |
| DS-5C | `w5/audit/` | Independent recomputation of selected rows, hashes, intervals, family weights and failure classifications | 1 | No discrepancy |
| DS-5D | `w5/live_plan/` | Paired-screen manifest, rules and control identity checklist, local dry-run evidence | 1 | Frozen balanced sampling plan, no prior screen reuse |

The validation and sealed evaluation are sequential dependencies. The audit and live-plan preparation can proceed alongside the applicable stages.

**Astra review 5 — 2% of total effort.** Independent pre-live review of the exact standalone source, qualification evidence, uncertainty profiles, paired-screen design and all risk exceptions.

No live screen enters execution on a failed or incomplete offline gate.

## Wave 6 — prospective live validation

This is a future authorized execution stage. The present design task performs no live actions.

| Worker | Owned directory | Deliverable | Config cap | Go/no-go |
|---|---|---|---:|---|
| DS-6A | `w6/screen/` | Serial execution of the frozen paired plan through the existing factory workflow | 1 | Complete valid paired evidence or INCONCLUSIVE |
| DS-6B | `w6/analysis/` | Warning-aware paired comparison, pressure and trajectory diagnosis | 1 | Reconcile every result and report disagreement with offline predictions |
| DS-6C | `w6/release/` | Final source, replay and release provenance package | 1 | Exact candidate identity and no unresolved failures |

No parallel live-game launchers. Preserve the existing factory rules concerning candidate faults, incomplete evidence, quotas and frozen plans.

**Astra review 6 — 1.5% of total effort.** Final independent release review after the live evidence is complete. Confirm the candidate source is byte-identical to the qualified source and that disclosure includes all failures and exceptions.

The six Astra barriers total approximately 10% of the proposed effort.

---

## 4.2 Exact entry criteria for a live screen

All conditions must hold before any future live test:

- Independent arena calibration accepted.
- Fresh validation passed.
- One-shot sealed qualification passed.
- Seven distinct opponent implementations or families with two independent Boss-style models covered.
- Both seats and every required physics profile complete.
- No observed sanitizer, protocol, warning or fault issue.
- Standalone source below 100,000 bytes.
- Latency distribution meets the declared limits.
- CR-010 siege-loop regression and Pair 3 defensive continuation tests pass.
- Candidate, baseline, rules fingerprint, cohort and evaluation thresholds frozen.
- Astra pre-live review approved.
- Current authorized execution budget and platform limits verified.

### Proposed live paired plan

Use **32 predeclared pairs**, subject to the existing platform workflow and available authorization.

| Cohort | Pairs |
|---|---:|
| Fresh Boss maps | 8 |
| Economic double-punch and synchronized pressure | 8 |
| Fortress and delayed forward pressure | 8 |
| Aggressive and mixed top-Gold opponents | 8 |

Select ranked replay targets before observing candidate results. Include prior wins, losses and close games. Balance the seats as far as the supported test modes permit. Avoid concentrating all Boss maps on a single starting HP.

Pair every challenger with CR-005 using the same options, seat and opponent. Interleave baseline and candidate order by a frozen rule.

Preserve the current `+0.125` paired-gain minimum. With 32 complete pairs this requires at least four net point improvements.

Additional proposed release criteria:

- At least five points from the eight Boss games.
- Positive aggregate non-Boss paired gain.
- No candidate crash, timeout or protocol failure.
- At least 80% retention of baseline wins.
- No material increase in early Queen deaths.
- No recurrence of the persistent failed-project behavior.
- Full results and paired uncertainty reported.

An opponent timeout follows the factory's incomplete-evidence policy. Do not silently drop the failed game or count it as a strategic win. Any subsequent comparison must preserve predeclared handling and auditable cohort identity.

A positive screen is an entry condition for release review. It does not guarantee Legend promotion.

---

# Top five traps

| Priority | Trap | Required safeguard |
|---:|---|---|
| 1 | **Optimizing another proxy mirage** | Independent opponent families, frozen calibration, negative controls, fresh qualification and prospective live validation |
| 2 | **Mistaking issued commands for completed actions** | Record requests, legal purchases, successful builds, spawned batches, arrivals and actual damage separately |
| 3 | **Reintroducing the Giant loop under a different name** | Persistent projects, progress measurement, funding deadlines, interruption budgets and mandatory cooldowns |
| 4 | **Winning a three-turn dodge while losing the following raid** | Multi-turn continuation, future enemy batches, connected coverage, protected income and perturbed tactical evaluation |
| 5 | **Confusing survival, spending or average score with winning** | Terminal HP objectives, baseline-win retention, useful attack pressure, early-catastrophe gates and separate resistant-family results |

---

# Final recommendation

The highest-value CR-011 milestone is a **Knight-only, route-aware, pressure-scheduling engine with a persistent Queen project manager and collision-aware tactical search**.

Its first three demonstrations should be:

1. Reliably execute an economically sustainable five-turn double-punch when the opening supports it.
2. Survive two consecutive raids while maintaining a connected defensive position and recovering protected income.
3. Convert pressure into enemy Queen damage without wasting turns on infeasible siege projects.

Only after those mechanisms work should Giants, specialized denial or other optional strategies receive further tuning.

**Keep CR-005 live. Keep CR-010 archived as HOLD. Start CR-011 with the arena and measurement foundation, then build the new engine against that frozen contract.**
