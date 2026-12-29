# CR-012 work allocation

Use the [factory playbook](../../../../factory/ONBOARDING.md) with Astra as
design lead, Kimi K3.1 Pro as strategy implementer and DeepSeek Flash as the
implementation and testing team. The initial shares below estimate effort.
They are adjustable and do not impose token quotas.

| Model | Share | First assignment |
|---|---:|---|
| Astra 6.3 | 20% | Define the Queen's legal actions, evaluation criteria, timing budget and fallback. Assign an independent reviewer for qualification. |
| Kimi K3.1 Pro | 40% | Build the search that compares movement, repairs and construction. Implement and compare alternative action generators and adversarial opponent policies. Investigate losses and recommend which changes to retain. |
| DeepSeek Flash | 40% | Build simulator parity tests, synthetic raid scenarios, regression fixtures and repeatable benchmark scripts. |

## First experiment

Use [revision 11](../cr011/r11/README.md) as the control. Follow the
[strategy research](../cr011/research/README.md) to compare movement alone
with movement plus construction in the same simulator. Hold the opening and
training rules fixed. Kimi owns the integrated prototype and the comparison.
Use scripts for repeated games and scoring. Astra reviews the first playable
version before further tuning.

Use development layouts only for this comparison. Keep CR-005 ranked and
preserve the existing qualification and live review requirements.

## Development comparison protocol

Before seeing the first result, fix three treatments. The control is the frozen
CR-011 revision 11 bot. The two CR-012 variants share the tactical simulator and
the raid trigger after turn 25. Mode 1 searches movement. Mode 2 can also choose
legal construction, upgrades and repairs. Mode 0 is a compatibility check for
the original behavior. The bot may use only the public turn input and its own
memory. The first 25 turns and recruitment policy must remain unchanged.

Use both seats of the same 96 development layouts. The primary Gold comparison
is mode 2 against mode 1, giving equal weight to compact fortress, economic
double punch, CR-008 and CR-010. Compare each variant with revision 11 as well.
Report the other eight opponents separately as a transfer check. Count draws
as half a win and resample whole layouts for paired 95% intervals. Record
previous wins lost, losses converted, early deaths, mine losses, protected
income, effective Knight batches, enemy damage, repeated projects and all
warnings and faults. Split outcomes by the initial HP lead when a Knight
first comes within 430 units after turn 25, before responding to that raid.

Use deterministic bounded search and retain a legal fallback. The standalone
C++17 source must fit below 100,000 bytes. Check protocol equivalence,
sanitizers and the existing 25 ms p99, 35 ms maximum and 500 ms first-turn
limits. Review the first build before tuning. Investigate losses before
expanding to more physics profiles. No automatic release or access to held-out
layouts is part of this experiment.
