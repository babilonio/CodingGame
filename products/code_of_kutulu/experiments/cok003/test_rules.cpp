#define KUTULU_LIBRARY
#include "candidate.cpp"
#include <cassert>
using namespace kutulu;

int main() {
    b.w = b.h = 10;
    b.rows.assign(10, string(10, '.'));
    b.rows[1][2] = '#';
    b.rows[2][2] = 'U';
    b.rows[0][0] = b.rows[9][9] = 'w';
    b.lonely = 6;
    b.group = 1;
    b.life = 35;
    b.delay = 4;
    b.init();
    Actions idle{WAIT, WAIT, WAIT, WAIT};
    State s;
    s.turn = 1;
    s.p[0] = {11, 220, 2, 3};
    s.p[1] = {13, 220, 2, 3};
    advance(s, {PLAN, WAIT, WAIT, WAIT});
    // Walls block PLAN, while nearby explorers still reduce passive loss.
    assert(s.p[0].hp == 222 && s.p[1].hp == 219 && s.p[0].plan == 3);
    s.p[1].pos = 11;
    advance(s, {YELL, YELL, WAIT, WAIT});
    assert(s.p[0].hp == 227 && s.p[1].hp == 221 && s.stuck(0) && s.stuck(1));
    advance(s, {21, 21, WAIT, WAIT});
    assert(s.p[0].pos == 11 && !s.stuck(1) && !s.victims(0));
    s.turn = 50;
    advance(s, idle);
    assert(s.energy[0] == 10 && s.p[0].plan == 0);
    s.energy[0] = 1;
    s.p[0].pos = s.p[1].pos = 22;
    int before = s.p[0].hp;
    advance(s, idle);
    assert(s.p[0].hp == before + 4 && s.energy[0] == 0);
    State z;
    z.p[0] = {44, 199, 2, 3};
    z.p[1] = {55, 199, 2, 3};
    advance(z, idle);
    assert(z.count == 4 && z.mobs[0].timer == 5 && z.mobs[2].timer == 3);
    assert(z.mobs[2].pos == 0 && z.mobs[3].pos == 99);
    State r;
    r.turn = 1;
    r.p[0] = {34, 230, 2, 3};
    r.p[1] = {45, 230, 2, 3};
    r.mobs[r.count++] = {4, 44, 2, STALKING, 0, 34, true};
    advance(r, idle);
    assert(r.mobs[0].target == 0);
    advance(r, {33, 35, WAIT, WAIT});
    assert(r.mobs[0].phase == RUSHING && r.mobs[0].last == 34);
    advance(r, idle);
    assert(r.mobs[0].pos == 34 && r.mobs[0].phase == STUNNED);
    State l;
    l.turn = 1;
    l.p[0] = {30, 210, 2, 3};
    l.p[1] = {39, 210, 2, 3};
    l.mobs[l.count++] = {4, 34, 32, WANDERING, -1, 34, false};
    auto dark = l;
    advance(dark, idle);
    advance(l, {LIGHT, WAIT, WAIT, WAIT});
    assert(dark.mobs[0].target == 0 && l.mobs[0].target == 1);
    assert(l.p[0].light == 1 && l.p[0].lights == 2);
}
