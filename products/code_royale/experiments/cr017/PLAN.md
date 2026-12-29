# CR-017 nearest Knight ties

Neon's review of CR-015 found that an earlier wave at the eighth distance
can displace nearer Knights in a later wave. Change only that selection.
When distances tie, take the earliest visible Knights that fit after all
strictly nearer Knights have a slot. Preserve public input order during
collision simulation. Keep the 690-unit radius inclusive and the cap at 8.

Compare against CR-015 on the 96 original development maps in both seats
on Gold. Report the two existing opponent groups, the number of differing
rows and the pooled score. No validation layouts or online games.
