# CR-008 Live Replay Forensics & Simulator Check

## 1. Forensics of the 16 live CR-007 Gold + Empress Boss games

Replaying all 8 live pairs (16 games) comparing release `42109365` against
`CR-007` explains both the **+151 own terminal HP gain** (`214 → 365`) and
the **+67 enemy terminal HP regression** (`308 → 375`, `2W–6L` vs `3W–5L`):

Pair | Seed | Seat | Start HP | 42109365 Live (Sim) | CR-007 Live (Sim) | CR-007 Trains / Giants | Live Failure Mode
---|---:|---:|---:|---|---|---|---
202612261 | 202612261 | 0 | 75 | 39–27 W (41–17) | 57–70 L (58–74) | 12 (T10..232) / G=0 | Boss holds 3–5 heavy towers (748–788 HP); CR-007 never builds Giant (`hits=1` vs `58` for `42109365` after 1 Giant cleared all towers).
953095156 | 173993932 | 1 | 95 | 0–75 L T199 (9–79) | 0–82 L T157 (2–77) | 4 (T11..124) / G=0 | Opponent fast-expands (`paid=1240–1587`, 2–3 Knight barracks + Giant); after mines fall at T50, CR-007 repairs towers to 700 HP at 0 income for 40 turns.
953046899 | 730005581 | 0 | 35 | 18–26 L (29–22) | 22–26 L (15–29) | 10 (T5..182) / G=0 | Opponent anchors behind 5×790-HP towers; CR-007 emits 13 `WAIT` turns in `dodge()` and camps a tower in `finale` while trailing by 4 HP.
952974223 | 303523289 | 1 | 90 | 11–79 L (10–73) | 84–85 L (84–77) | 14 (T7..230) / G=0 | At T201–227 (`inc=7`, 5 enemy towers, 0 threats), tower-repair scoring hijacks `want=4` (`BARRACKS-GIANT`); at T235 `finale` aborts mining and cuts training while trailing by 1 HP.
952942560 | 399739026 | 0 | 95 | 88–0 W T221 (87–13) | 94–0 W T241 (90–0) | 18 (T12..237) / G=0 | Clean economic snowball and survival upgrade (`88 → 94` HP).
952707437 | 195032638 | 1 | 35 | 0–19 L T182 (6–19) | 13–21 L (18–25) | 15 (T9..228) / G=0 | Survived full 250 turns (`0 → 13` HP), but 4-tower repair loop at T150–193 blocked `BARRACKS-GIANT` and 2nd `BARRACKS-KNIGHT` against 4–6×796-HP towers.
952999531 | 475527303 | 1 | 70 | 46–22 W (50–28) | 64–21 W (68–31) | 15 (T11..219) / G=0 | Strong survival and 2-barracks conversion (`46 → 64` HP).
202612262 | 202612262 | 0 | 75 | 12–68 L (0–74) | 31–70 L (34–74) | 6 (T11..208) / G=0 | Boss establishes 3×780-HP towers by T30; after T40 mine raid, CR-007 spends T60, T80, T130, T160 repairing towers to 700 HP at 0 income (`hits=1`).

### Six code-level root causes in `CR-007`

1. **Tower-repair score hijacking production & siege (`candidate.cpp:271–279`):**
   When `want == 2` (2nd Knight barracks) or `want == 4` (`BARRACKS-GIANT`),
   empty sites add `+1.0 * dist(s, enemy)` (`+1000..1600`), whereas friendly
   towers below `650` HP omit `dist(s, enemy)` (`score ≈ 500..880`). With 3–4
   friendly towers decaying `-12..-16` HP/turn total, any tower below `650`
   perpetually hijacks `want=2` and `want=4` (`952974223` T201–227,
   `952707437` T150–193).
2. **Zero-income tower-polishing spiral (`candidate.cpp:245`):**
   Outside `danger`, touching any friendly tower below `c.armor = 700` forces
   in-place repairs even when `income == 0`. After defending an early raid,
   the Queen spends 5 safe turns pumping a tower from `200 → 700` at zero
   income instead of restarting a mine before the next wave arrives
   (`202612262`, `953095156`).
3. **Over-restrictive Giant siege trigger (`c.giant = 4`, `income >= 6`):**
   Empress Boss and Gold fortress players anchor behind **2–3 high-HP
   overlapping towers** (`1200–2200` total tower HP, ZERO Archers across all
   16 live Gold games). Single-barracks Knights deal ~0 damage against 3
   heavy towers (`1` hit in 250 turns on both Boss replays), while a single
   Giant (`140` gold, `80` tower dmg/turn) collapses the entire tower wall.
4. **Unchecked `sync` gold hold (`candidate.cpp:189–190`):**
   Holding `cash < 160` whenever `bars > 1 && hostile.size() >= 2` did not
   even check whether two Knight barracks were simultaneously `ready`, nor
   bound the wait time or disable holding under threat / HP deficit.
5. **Passive `"WAIT"` turns inside `dodge()` (`candidate.cpp:138–145`):**
   When `i == 16` wins in `dodge()` while not touching a repairable tower,
   the Queen emits `"WAIT"` (`12–13` wasted turns in `952974223` and
   `953046899`) instead of stepping toward a repairable tower or covered mine.
6. **HP-blind `finale` turtling and training cutoff (`candidate.cpp:183, 225–238`):**
   For the last 16 turns (`T235–250`), `CR-007` aborts mining, camps a tower,
   and cuts off Knight training even when **trailing or tied in HP**
   (`84–85` in `952974223`, `22–26` in `953046899`, `57–70` in `202612261`).

## 2. Simulator calibration across all 26 live Gold replays

Evaluating `sim.hpp` across all 26 command-only Gold replays (10 prior + 16 new)
confirms `live-Gold` (`250` turns, `25` Knight HP, `1` birth separation pass)
remains the best-calibrated model without altering physics:

Dataset | Profile | Total HP Error | Exact Turns | W/D/L Agreement | Paired CR-007 Own / Enemy HP Shift
---|---|---:|---:|---:|---
16 new CR-007 Gold+Boss | `live-Gold` | 159 | 14 / 16 | 14 / 16 | `+137` (`232→369`) / `+62` (`325→387`)
16 new CR-007 Gold+Boss | `before` | 132 | 13 / 16 | 14 / 16 | `+132` (`231→363`) / `+58` (`328→386`)
16 new CR-007 Gold+Boss | `pinned` | 514 | 0 / 16 | 12 / 16 | `+65` (`162→227`) / `+17` (`253→270`)
All 26 Gold replays | `live-Gold` | **321** | **22 / 26** | **22 / 26** | matches live `+151` / `+67` direction & scale
All 26 Gold replays | `before` | 373 | 21 / 26 | 20 / 26 | —
All 26 Gold replays | `pinned` | 790 | 1 / 26 | 20 / 26 | —

The offline gap in `CR-007` came from opponent panel composition rather than
simulator physics: `cr007/panel.hpp` lacked 3-tower high-HP Knight fortresses
with 5-substep kiting and backline-protected mining.
