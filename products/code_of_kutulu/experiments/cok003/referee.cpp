// Offline protocol for replay parity and paired sparring.
#define KUTULU_LIBRARY
#include "candidate.cpp"
#include <sstream>
using namespace kutulu;
#include "rivals.hpp"

void entity(const string &type, int id, int q, int a, int c, int d) {
    cout << type << ' ' << id << ' ' << (q < 0 ? -1 : q % b.w) << ' ' << (q < 0 ? -1 : q / b.w)
         << ' ' << a << ' ' << c << ' ' << d << '\n';
}
void emit(const State &s) {
    for (int i = 0; i < 4; i++) {
        auto &p = s.p[i];
        if (p.hp)
            entity("EXPLORER", i, p.pos, p.hp, p.plans, p.lights);
    }
    for (int i = 0; i < s.count; i++) {
        auto &m = s.mobs[i];
        entity(m.slash ? "SLASHER" : "WANDERER", m.id, m.pos, m.timer, m.phase,
               m.target >= 0 && s.p[m.target].hp ? m.target : -1);
    }
    for (int i = 0; i < 4; i++) {
        auto &p = s.p[i];
        if (p.plan)
            entity("EFFECT_PLAN", -1, p.pos, p.plan, i, -1);
        if (p.light)
            entity("EFFECT_LIGHT", -1, p.pos, p.light, i, -1);
        for (int j = 0; j < 4; j++)
            if ((p.locked & (1 << j)) && s.p[j].hp)
                entity("EFFECT_YELL", -1, -1, 1, i, j);
    }
    for (size_t k = 0; k < b.shelters.size(); ++k)
        if (s.energy[k])
            entity("EFFECT_SHELTER", -1, b.shelters[k], s.energy[k], -1, -1);
    cout << ".\n" << flush;
}
int parse(const string &line, int pos) {
    istringstream input(line);
    string op;
    input >> op;
    for (char &c : op)
        c = toupper(static_cast<unsigned char>(c));
    if (op == "WAIT")
        return WAIT;
    if (op == "YELL")
        return YELL;
    if (op == "PLAN")
        return PLAN;
    if (op == "LIGHT")
        return LIGHT;
    if (op == "MOVE") {
        int x, y;
        if (input >> x >> y)
            return b.step(pos, b.cell(x, y));
    }
    const string directions[] = {"UP", "RIGHT", "DOWN", "LEFT"};
    for (int i = 0; i < 4; i++)
        if (op == directions[i])
            return b.nb[pos][i] < 0 ? pos : b.nb[pos][i];
    throw runtime_error("unrecognized action");
}
void play() {
    State s;
    int start = 0;
    b.rows.resize(b.h);
    for (int y = 0; y < b.h; y++) {
        cin >> b.rows[y];
        for (int x = 0; x < b.w; ++x)
            if (b.rows[y][x] == 'S') {
                s.p[start++] = {y * b.w + x, 250, 2, 3};
                b.rows[y][x] = '.';
            }
    }
    cin >> b.lonely >> b.group >> b.delay >> b.life >> s.rng.state;
    string line;
    getline(cin, line);
    b.init();
    Actions scores{};
    emit(s);
    while (s.alive() && s.turn <= 200) {
        Actions acts{WAIT, WAIT, WAIT, WAIT};
        int invalid = 0;
        for (int i = 0; i < 4; ++i)
            if (s.p[i].hp) {
                auto &p = s.p[i];
                if (!getline(cin, line))
                    throw runtime_error("truncated commands");
                if (line == "DQ") {
                    p.hp = p.plan = p.light = 0;
                    scores[i] = -1;
                    continue;
                }
                acts[i] = line[0] == '@' ? rival(s, i, line.substr(1)) : parse(line, p.pos);
                if (acts[i] == p.pos)
                    invalid |= 1 << i;
                scores[i] = s.turn;
            }
        // Single-tick counterfactual, with positions and RNG fixed.
        State dark = s;
        Actions plain = acts;
        bool lit = false;
        for (int i = 0; i < 4; i++) {
            lit |= dark.p[i].light || plain[i] == LIGHT;
            dark.p[i].light = 0;
            if (plain[i] == LIGHT)
                plain[i] = WAIT;
        }
        Events e, shadow;
        if (lit)
            advance(dark, plain, &shadow);
        advance(s, acts, &e);
        for (int i = 0; i < 4; ++i) {
            cout << "@" << i << ' ' << e.heal[i] << ' ' << e.shelter[i] << ' ' << e.slash[i] << ' '
                 << e.wander[i] << ' ' << e.passive[i] << ' ' << e.fooled[i] << ' ' << e.fatal[i]
                 << ' ' << (lit ? e.wander[i] - shadow.wander[i] : 0) << ' '
                 << ((e.blocked >> i) & 1) << ' ' << ((e.invalid >> i) & 1) << ' '
                 << ((invalid >> i) & 1) << '\n';
        }
        emit(s);
    }
    for (int i = 0; i < 4; ++i)
        cout << (i ? " " : "=") << scores[i] + s.p[i].hp;
    cout << '\n' << flush;
}
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    while (cin >> b.w >> b.h)
        play();
}
