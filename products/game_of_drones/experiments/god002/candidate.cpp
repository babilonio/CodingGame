// Game of Drones. Allocate disjoint arrival schedules to zones every round.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <vector>
using namespace std;

namespace {
using Clock = chrono::steady_clock;
constexpr int FIRST_MS = 1000, TURN_MS = 100, MAX_MASK = 1 << 11, H = 22;
struct Point {
    int x, y;
};
double distanceTo(Point a, Point b) { return hypot(a.x - b.x, a.y - b.y); }
int P, me, D, Z, turn, owner[8], points[4], last[11], eta[4][11][8], intent[4][11];
Point zone[8], pos[4][11], old[4][11];
double distanceNow[4][11][8];
int horizon;
Clock::time_point deadline;

void observe() {
    horizon = min(H, 200 - turn);
    for (int j = 0; j < Z; j++)
        if (owner[j] >= 0)
            points[owner[j]]++;
    for (int p = 0; p < P; p++)
        for (int i = 0; i < D; i++) {
            double best = -1e9;
            for (int j = 0; j < Z; j++) {
                double d = distanceNow[p][i][j] = distanceTo(pos[p][i], zone[j]);
                eta[p][i][j] = max(1, int(ceil(d / 100.0)) - 1);
                double closing = turn ? distanceTo(old[p][i], zone[j]) - d : 0;
                double v = closing - .009 * d + 180 * (d <= 100);
                if (v > best) {
                    best = v;
                    intent[p][i] = j;
                }
            }
            old[p][i] = pos[p][i];
        }
}

// Rival counts are never summed across players. When rival leaders tie,
// the existing controller remains in possession even without defenders.
struct Threat {
    int peak[H + 1] = {}, winner[H + 1] = {};
    void forecast(int j, int scenario) {
        for (int p = 0; p < P; p++)
            if (p != me) {
                int arrive[H + 1] = {};
                for (int i = 0; i < D; i++) {
                    int h = eta[p][i][j];
                    bool aiming = intent[p][i] == j;
                    if (!aiming) {
                        if (scenario == 0)
                            continue;
                        if (scenario == 1 && h > (P == 4 ? 3 : 2))
                            continue;
                        if (scenario == 2 && h > 1)
                            h += (P == 4 ? 4 : 2);
                    }
                    if (h <= horizon)
                        arrive[h]++;
                }
                int n = 0;
                for (int h = 1; h <= horizon; h++) {
                    n += arrive[h];
                    if (n > peak[h]) {
                        peak[h] = n;
                        winner[h] = p;
                    } else if (n == peak[h])
                        winner[h] = -1;
                }
            }
        for (int h = 1; h <= horizon; h++)
            if (!peak[h])
                winner[h] = -1;
    }
    double income(int j, const int *arrival) const {
        int current = owner[j], n = 0;
        double value = 0;
        for (int h = 1; h <= horizon; h++) {
            n += arrival[h];
            if (n > peak[h])
                current = me;
            else if (n < peak[h] && winner[h] >= 0)
                current = winner[h];
            if (current == me)
                value += 1.38 - .038 * h;
        }
        return value;
    }
};
struct Bid {
    int mask;
    double value;
};
double dp[9][MAX_MASK];
int choice[9][MAX_MASK];
vector<Bid> bids(int j) {
    Threat model[3];
    int empty[H + 1] = {};
    double passive[3];
    for (int k = 0; k < 3; k++) {
        model[k].forecast(j, k);
        passive[k] = model[k].income(j, empty);
    }
    vector<int> near;
    for (int i = 0; i < D; i++)
        if (eta[me][i][j] <= horizon)
            near.push_back(i);
    auto cost = [&](int i) {
        return eta[me][i][j] + .0002 * distanceNow[me][i][j] - .6 * (last[i] == j);
    };
    sort(near.begin(), near.end(), [&](int i, int k) { return cost(i) < cost(k); });
    int possible = 0;
    for (int i : near)
        if (__builtin_popcount(possible) < 7)
            possible |= 1 << i;
    int rival = 0;
    for (int p = 0; p < P; p++)
        if (p != me)
            rival = max(rival, points[p]);
    double urgency = 1;
    if (owner[j] == me)
        urgency += .12 + (points[me] > rival ? .08 : 0);
    if (P > 2 && owner[j] >= 0 && owner[j] != me && points[owner[j]] == rival)
        urgency += P == 4 ? (turn > 160 ? .8 : .32) : (turn > 160 ? .44 : .15);
    vector<Bid> result;
    double best[MAX_MASK];
    best[0] = 0;
    // Reject supersets that add no value. Iterate in increasing mask order.
    for (int mask = (-possible) & possible; mask; mask = (mask - possible) & possible) {
        int arrival[H + 1] = {};
        double penalty = 0, subset = 0;
        for (int m = mask; m; m &= m - 1) {
            int i = __builtin_ctz(m), h = eta[me][i][j];
            arrival[h]++;
            penalty += .20 * h + .00013 * distanceNow[me][i][j] + .38;
            if (last[i] == j)
                penalty -= .82;
            subset = max(subset, best[mask ^ (1 << i)]);
        }
        double value = 0;
        const double weight[3] = {.40, .38, .22};
        for (int k = 0; k < 3; k++)
            value += weight[k] * (model[k].income(j, arrival) - passive[k]);
        value = urgency * value - penalty * min(1.0, horizon * .12);
        best[mask] = max(subset, value);
        if (value > subset + .01)
            result.push_back({mask, value});
    }
    return result;
}

bool allocate(int *dest) {
    int full = (1 << D) - 1;
    for (int j = 0; j < Z; j++) {
        if (Clock::now() > deadline)
            return false;
        auto options = bids(j);
        copy(dp[j], dp[j] + full + 1, dp[j + 1]);
        fill(choice[j + 1], choice[j + 1] + full + 1, 0);
        for (auto bid : options) {
            int remaining = full ^ bid.mask;
            for (int m = remaining;; m = (m - 1) & remaining) {
                int combined = m | bid.mask;
                double value = dp[j][m] + bid.value;
                if (value > dp[j + 1][combined]) {
                    dp[j + 1][combined] = value;
                    choice[j + 1][combined] = bid.mask;
                }
                if (!m)
                    break;
            }
        }
    }
    int load[8] = {};
    int unused = full;
    for (int j = Z; j > 0; j--) {
        int mask = choice[j][unused];
        unused ^= mask;
        for (; mask; mask &= mask - 1) {
            dest[__builtin_ctz(mask)] = j - 1;
            load[j - 1]++;
        }
    }
    // Reserve drones stage near the next plausible contest.
    for (int i = 0; i < D; i++)
        if (unused & (1 << i)) {
            double best = 1e9;
            for (int j = 0; j < Z; j++) {
                double cost = eta[me][i][j] + .0004 * distanceNow[me][i][j] + 2.5 * load[j] -
                              2 * (last[i] == j) - 1.5 * (owner[j] != me);
                if (cost < best) {
                    best = cost;
                    dest[i] = j;
                }
            }
            load[dest[i]]++;
        }
    return Clock::now() < deadline;
}

Point aim(int i, int j) {
    Point q = zone[j];
    if (distanceNow[me][i][j] > 100 || owner[j] != me)
        return q;
    int next = -1;
    double best = 1e9;
    for (int k = 0; k < Z; k++)
        if (k != j) {
            double cost = distanceTo(q, zone[k]) + 350 * (owner[k] == me);
            if (cost < best) {
                best = cost;
                next = k;
            }
        }
    double scale = 97.5 / max(100., distanceTo(q, zone[next]));
    return {int(round(q.x + scale * (zone[next].x - q.x))),
            int(round(q.y + scale * (zone[next].y - q.y)))};
}
} // namespace
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    if (!(cin >> P >> me >> D >> Z) || P < 2 || P > 4 || me < 0 || me >= P || D < 3 || D > 11 ||
        Z < 4 || Z > 8)
        return 0;
    for (int j = 0; j < Z; j++)
        cin >> zone[j].x >> zone[j].y;
    fill(last, last + D, -1);
    for (; turn < 200 && cin >> owner[0]; turn++) {
        deadline = Clock::now() + chrono::milliseconds((turn ? TURN_MS : FIRST_MS) / 2);
        for (int j = 1; j < Z; j++)
            cin >> owner[j];
        for (int p = 0; p < P; p++)
            for (int i = 0; i < D; i++)
                if (!(cin >> pos[p][i].x >> pos[p][i].y))
                    return 0;
        observe();
        int dest[11] = {};
        bool valid = allocate(dest);
        for (int i = 0; i < D; i++) {
            int j = valid ? dest[i] : intent[me][i];
            Point q = valid ? aim(i, j) : zone[j];
            cout << clamp(q.x, 0, 3999) << ' ' << clamp(q.y, 0, 1799) << '\n';
            last[i] = j;
        }
        cout.flush();
    }
}
