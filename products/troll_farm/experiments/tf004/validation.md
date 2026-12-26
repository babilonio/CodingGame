# Archive checks

Before policy development, the unmodified TF-003 replay and comparator matched
all ten old games and twelve additional games including both linked candidate
reports. The local Java checkout was clean at
`290129129db7a7539d98739ebdb0ed63ee6ceb50`. The Silver rules and archive
digests are in evidence.sha256. This checks recorded referee outcomes, without
building Java. Sorted event lists retain multiplicity and failures. Every
reported move, stationary position between frames, terminal flag, turn count
and score pair matched.

Two differences from the brief concern interpretation of the records.
In 953414364 the T88 2402 took **32** wood from our trees. **28** came from
water-adjacent cells and four from dry cells. In 953401876 the opponent
already led 254–244 after T299. We dropped one on T300 and lost 245–254.
953403370 did reverse on T300, from 168–164 to 168–180. A four-wood
deposit beats a four-point lead. In 953404095 a 312–309 lead became
312–318 on T299, ending 314–319. Late cargo matters before the last turn.
