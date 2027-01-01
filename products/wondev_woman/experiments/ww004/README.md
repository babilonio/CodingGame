# WW-004 · Legal-action mobility

[candidate.cpp](candidate.cpp) starts from WW-002 and adds a legal-action count
to the evaluation, with a large penalty for positions where we have no moves
and the opponent still does.

A first draft also scored mobility inside `move_score`. That extra work cut
search depth, reopened late-game self-traps, and was removed. The remaining
candidate still trapped on some Gold seeds. On development seeds 0–7 it went
16–0 against greedy, 9–7 against WW-002 and 11–5 against WW-001. That is not a
clear improvement over WW-002, so WW-004 is rejected.
