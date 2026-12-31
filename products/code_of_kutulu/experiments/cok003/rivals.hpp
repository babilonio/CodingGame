// Distinct, deterministic one-turn rival policies. No access to other actions
// or the referee's random stream. The prediction assumes stationary rivals.
int rival(const State &s, int id, const string &family) {
    const auto &p = s.p[id];
    if (s.stuck(id))
        return WAIT;
    bool camp = family == "camper", trap = family == "trapper", endure = family == "endurance",
         kite = family == "kiter", rush = family == "rusher";
    if (!(camp || trap || endure || kite || rush))
        throw runtime_error("unknown rival");
    vector<int> moves = {WAIT};
    for (int q : b.nb[p.pos])
        if (q >= 0)
            moves.push_back(q);
    if (!p.busy()) {
        if (p.plans && p.hp < 236)
            moves.push_back(PLAN);
        if (p.lights && s.count)
            moves.push_back(LIGHT);
    }
    int targets = s.victims(id);
    if (targets)
        moves.push_back(YELL);
    int pick = WAIT;
    double best = -1e9;
    for (int act : moves) {
        State t = s;
        t.rng.state = 337 + id + 71 * s.turn;
        Actions a = {WAIT, WAIT, WAIT, WAIT};
        a[id] = act;
        advance(t, a);
        auto &me = t.p[id];
        int q = me.pos;
        int near = 30, pack = 0, foeLoss = 0, trapValue = 0;
        for (int j = 0; j < 4; ++j)
            if (j != id && s.p[j].hp) {
                int d = b.dist[q][s.p[j].pos];
                near = min(near, d);
                pack += d <= 2;
                foeLoss += s.p[j].hp - t.p[j].hp;
                if (targets & (1 << j)) {
                    for (int k = 0; k < s.count; ++k) {
                        auto &m = s.mobs[k];
                        int r = s.p[j].pos;
                        if (m.slash && b.los[m.pos][r] &&
                            (m.phase == RUSHING || (m.phase == STALKING && m.timer == 1)))
                            trapValue += 11;
                        if (!m.slash && m.phase == WANDERING && b.dist[r][m.pos] <= 2)
                            trapValue += 9;
                    }
                }
            }
        double score = me.hp + (rush ? 0.34 : 0.1) * foeLoss;
        if (act == PLAN)
            score += (endure ? 4 : 1) + pack * 2 - (p.hp > 95 && !pack ? 10 : 0);
        if (act == LIGHT)
            score -= endure ? 0.1 : 2;
        if (act == YELL)
            score += (trap ? 1.5 : 0.55) * trapValue - (trap ? 1 : 4);
        double shelter = 0;
        for (size_t k = 0; k < b.shelters.size(); ++k) {
            int d = b.dist[q][b.shelters[k]];
            if (s.energy[k])
                shelter = max(shelter, 18. - 1.8 * d);
            if (s.turn % 50 >= 40)
                shelter = max(shelter, 12. - d);
        }
        score += shelter * (camp ? 2 : rush ? 0.1 : 0.65);
        score -= (rush ? 2.4 : trap ? 1.3 : 0.5) * near;
        score += (kite ? 1.8 : 0.5) * b.degree[q];
        for (int k = 0; k < t.count; ++k) {
            auto &m = t.mobs[k];
            int dist = b.dist[q][m.pos];
            if (!m.slash && m.phase == WANDERING)
                score -= max(0, 4 - dist) * (kite ? 5.0 : 1.75);
            if (m.slash && b.los[m.pos][q] && m.phase != STUNNED)
                score -= m.phase == RUSHING ? 13 : (kite ? 3 : 1);
        }
        if (score > best) {
            best = score;
            pick = act;
        }
    }
    return pick;
}
