// LOCM-001, single lane, VERY_EASY. No items, charge or on-play effects.
#include <algorithm>
#include <array>
#include <chrono>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
using namespace std;
using Clock = chrono::steady_clock;

struct Card {
    int id, cost, attack, defense;
    int value() const { return 12 * attack + 5 * defense + 10; }
};

struct Frame {
    int hp, mana, draftIndex, foe, foeRune, foeDeck, foeHand;
    vector<Card> hand, own, enemy;
};

bool readFrame(Frame& f) {
    string line;
    auto read = [&]() {
        getline(cin, line);
#ifdef TRACE_INPUT
        cerr << "LOCM_IN " << line << '\n';
#endif
        return istringstream(line);
    };
    int x, n;
    if (!(read() >> f.hp >> f.mana >> f.draftIndex)) return false;
    read() >> f.foe >> x >> f.foeDeck >> f.foeRune;
    read() >> f.foeHand >> n;
    while (n-- > 0) read();
    read() >> n;
    while (n-- > 0) {
        Card c;
        int loc, kind;
        read() >> x >> c.id >> loc >> kind >> c.cost >> c.attack >> c.defense;
        if (kind == 0) (loc == 0 ? f.hand : loc == 1 ? f.own : f.enemy).push_back(c);
    }
    return true;
}

struct Draft {
    array<int, 13> counts{};
    int pick(const Frame& f) {
        if (f.draftIndex == 0) counts.fill(0);
        // Prefer creatures that deploy immediately and survive common 2/3 trades.
        // Penalize a glut at four mana and avoid missing the opening two turns.
        auto rate = [&](Card c) {
            int k = c.cost;
            int value = 11*c.attack + 6*c.defense + 9;
            int score = value*20/(k+2) + (c.defense >= 3 ? 14 : 0)
                      + (c.defense >= 4 ? 8 : 0) - 6*k;
            if (k == 1 && counts[1] < 5) score += 62;
            if (k == 2 && counts[1]+counts[2] < 11) score += 36;
            if (k == 3 && counts[3] < 6) score += 19;
            score -= max(0, counts[k] - (k <= 4 ? 6 : 2))*13;
            if (k >= 5 && f.draftIndex < 20) score -= 15;
            return score;
        };
        int best = 0;
        for (int i = 1; i < int(f.hand.size()); ++i)
            if (rate(f.hand[i]) > rate(f.hand[best])) best = i;
        if (!f.hand.empty()) ++counts[f.hand[best].cost];
        return best;
    }
};

struct Deployment {
    int value = 0, power = 0, mask = 0;
};

// In Wood 3 summons commute and cannot attack. Defer them until all attacks
// have resolved, then use the exact best affordable subset for the free slots.
struct Search {
    const Frame& f;
    Clock::time_point deadline;
    array<Deployment, 7> deploy{};
    array<int, 6> targets{}, bestTargets{};
    int bestMask = 0, bestScore = -1000000, nodes = 0;
    bool stopped = false;

    void subsets() {
        for (int mask = 1; mask < (1 << f.hand.size()); ++mask) {
            Deployment d;
            d.mask = mask;
            int cost = 0, slots = 0;
            for (int i = 0; i < int(f.hand.size()); ++i) if (mask & (1 << i)) {
                Card c = f.hand[i];
                d.value += c.value();
                d.power += c.attack;
                cost += c.cost;
                ++slots;
            }
            if (cost > f.mana) continue;
            for (int i = slots; i <= 6; ++i)
                if (d.value > deploy[i].value) deploy[i] = d;
        }
    }

    struct Position {
        array<int, 6> defense{};
        int hp, rune, extra = 0, slots, power = 0, value = 0;

        void attack(Card u, int dst, const Frame& f) {
            if (dst == -1) {
                hp -= u.attack;
                while (rune && hp <= rune) {
                    ++extra;
                    rune -= 5;
                }
            } else {
                defense[dst] -= u.attack;
                u.defense -= f.enemy[dst].attack;
            }
            if (u.defense > 0) {
                power += u.attack;
                value += u.value();
            } else ++slots;
        }
    };

    void evaluate(const Position& s) {
        const Deployment& d = deploy[s.slots];
        int incoming = 0, danger = 0;
        for (int j = 0; j < int(f.enemy.size()); ++j) if (s.defense[j] > 0) {
            Card e = f.enemy[j];
            e.defense = s.defense[j];
            incoming += e.attack;
            danger += e.value();
        }
        // Opponent acts first and can trade away our fragile attackers.
        int next = s.power + d.power;
        int score = s.value + d.value - danger - 6*incoming - 7*s.hp;
        score -= 14 * min(s.extra, max(0, 7 - f.foeHand));
        if (incoming >= f.hp) score -= 50000;
        if (next >= s.hp) score += 65 + 5*min(10, next-s.hp);
        if (next - incoming >= s.hp) score += 40;
        if (f.foeDeck <= s.extra && s.rune == 0) score += 60000;
        if (score > bestScore) {
            bestScore = score;
            bestTargets = targets;
            bestMask = d.mask;
        }
    }

    // One target per ready attacker. Since each defender retaliates at full
    // strength, permutations with the same assignment have identical damage.
    void dfs(int i, Position s) {
        if ((++nodes & 127) == 0 && (nodes >= 16384 || Clock::now() >= deadline)) {
            stopped = true;
            return;
        }
        if (i == int(f.own.size())) return evaluate(s);
        for (int j = -1; j < int(f.enemy.size()) && !stopped; ++j) {
            if (j >= 0 && s.defense[j] <= 0) continue;
            Position child = s;
            child.attack(f.own[i], j, f);
            targets[i] = j;
            dfs(i + 1, child);
        }
    }

    string run() {
        string moves;
        int damage = 0;
        for (Card c : f.own) damage += c.attack;
        if (damage >= f.foe) {
            int remaining = f.foe;
            for (Card c : f.own) {
                if (!moves.empty()) moves += ";";
                moves += "ATTACK " + to_string(c.id) + " -1";
                if ((remaining -= c.attack) <= 0) break;
            }
            return moves;
        }
        subsets();
        Position initial{};
        initial.slots = 6 - int(f.own.size());
        initial.hp = f.foe;
        initial.rune = f.foeRune;
        for (size_t j = 0; j < f.enemy.size(); ++j) initial.defense[j] = f.enemy[j].defense;
        dfs(0, initial);
        if (bestScore == -1000000) return "PASS";
        for (size_t i = 0; i < f.own.size(); ++i) {
            int dst = bestTargets[i];
            moves += "ATTACK " + to_string(f.own[i].id) + " "
                   + to_string(dst < 0 ? -1 : f.enemy[dst].id) + ";";
        }
        for (size_t i = 0; i < f.hand.size(); ++i)
            if (bestMask & (1 << i)) moves += "SUMMON " + to_string(f.hand[i].id) + ";";
        if (moves.empty()) return "PASS";
        moves.pop_back();
        return moves;
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    Draft draft;
    for (;;) {
        Frame f{};
        if (!readFrame(f)) break;
        string answer = "PASS";
        if (!f.mana) answer = "PICK " + to_string(draft.pick(f));
        else if (f.hp > 0) answer = Search{f, Clock::now()+chrono::milliseconds(25)}.run();
        cout << answer << '\n' << flush;
    }
}
