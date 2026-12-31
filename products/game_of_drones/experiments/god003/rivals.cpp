// Independent hill climbers. Trade one or two drones at a time between zones.
#include <algorithm>
#include <cmath>
#include <iostream>
#include <string>
using namespace std;
namespace {
struct Pt {
    int x, y;
};
double distanceTo(Pt a, Pt b) { return hypot(a.x - b.x, a.y - b.y); }
int P, M, D, Z, t, own[8], score[4], last[11], eta[4][11][8], intent[4][11];
Pt z[8], pos[4][11], old[4][11];
bool fort, raid;
constexpr int H = 26;
int pressure[8][2][H + 1], horizon;
double cache[8][2048];
void observe() {
    horizon = min(200 - t, fort ? 20 : raid ? 18 : 22);
    for (int j = 0; j < Z; j++)
        if (own[j] >= 0)
            score[own[j]]++;
    for (int p = 0; p < P; p++)
        for (int i = 0; i < D; i++) {
            auto x = pos[p][i];
            double best = -1e9;
            for (int j = 0; j < Z; j++) {
                double d = distanceTo(x, z[j]);
                eta[p][i][j] = max(1, int(ceil(d / 100)) - 1);
                double v = (t ? distanceTo(old[p][i], z[j]) - d : 0) - .014 * d + 160 * (d <= 100);
                if (v > best) {
                    best = v;
                    intent[p][i] = j;
                }
            }
            old[p][i] = x;
        }
    for (int j = 0; j < Z; j++) {
        fill(cache[j], cache[j] + (1 << D), -1e9);
        for (int k = 0; k < 2; k++) {
            auto &wave = pressure[j][k];
            fill(wave, wave + H + 1, 0);
            for (int p = 0; p < P; p++)
                if (p != M) {
                    int n[H + 1] = {};
                    for (int i = 0; i < D; i++) {
                        int u = eta[p][i][j];
                        if (intent[p][i] != j && u > (k ? (fort ? 2 : raid ? 1 : 3) : 1))
                            u += k ? (fort ? 8 : 6) : H;
                        if (u <= horizon)
                            n[u]++;
                    }
                    for (int h = 1; h <= horizon; h++) {
                        n[h] += n[h - 1];
                        wave[h] = max(wave[h], n[h]);
                    }
                }
        }
    }
}
double utility(int j, int squad) {
    double &v = cache[j][squad];
    if (v > -1e8)
        return v;
    int arrival[H + 1] = {};
    v = 0;
    for (int m = squad; m; m &= m - 1) {
        int i = __builtin_ctz(m), u = eta[M][i][j];
        if (u <= horizon)
            arrival[u]++;
        v += (last[i] == j) * (fort ? .8 : raid ? .6 : .18) - u * (raid ? .28 : .15);
    }
    double weight = own[j] == M ? (fort ? 1.38 : 1.04) : 1;
    if (own[j] >= 0 && own[j] != M && score[own[j]] >= score[M])
        weight += raid ? .33 : .1;
    for (int k = 0; k < 2; k++) {
        bool mine = own[j] == M;
        double income = 0;
        for (int h = 1, n = 0; h <= horizon; h++) {
            n += arrival[h];
            int enemy = pressure[j][k][h];
            if (n != enemy)
                mine = n > enemy;
            if (mine)
                income += 1.36 - .032 * h;
        }
        double caution = fort ? .38 : raid ? .24 : .48;
        v += income * weight * (k ? caution : 1 - caution);
    }
    return v;
}
void trade() {
    int team[8] = {};
    for (int i = 0; i < D; i++)
        team[t ? last[i] : intent[M][i]] |= 1 << i;
    // Raid can merge detached units from two different squads. Pivot also
    // exchanges places across fronts when a faster reinforcement is available.
    for (int pass = 0; pass < 2 * D; pass++) {
        double best = .001;
        int after[8] = {};
        for (int a = 0; a < Z; a++)
            for (int x = team[a]; x; x &= x - 1) {
                int i = x & -x;
                for (int b = 0; b < Z; b++)
                    if (a != b) {
                        auto test = [&](int c, int u, int w, int q) {
                            double gain = utility(a, u) - utility(a, team[a]) + utility(b, w) -
                                          utility(b, team[b]);
                            if (c >= 0)
                                gain += utility(c, q) - utility(c, team[c]);
                            if (gain > best) {
                                best = gain;
                                copy(team, team + Z, after);
                                after[a] = u;
                                after[b] = w;
                                if (c >= 0)
                                    after[c] = q;
                            }
                        };
                        test(-1, team[a] ^ i, team[b] | i, 0);
                        for (int y = x & (x - 1); y; y &= y - 1) {
                            int both = i | (y & -y);
                            test(-1, team[a] ^ both, team[b] | both, 0);
                        }
                        if (raid)
                            for (int c = a + 1; c < Z; c++)
                                if (c != b)
                                    for (int y = team[c]; y; y &= y - 1) {
                                        int k = y & -y;
                                        test(c, team[a] ^ i, team[b] | i | k, team[c] ^ k);
                                    }
                        if (!fort && !raid)
                            for (int y = team[b]; y; y &= y - 1) {
                                int k = y & -y;
                                test(-1, (team[a] ^ i) | k, (team[b] ^ k) | i, 0);
                            }
                    }
            }
        if (best == .001)
            break;
        copy(after, after + Z, team);
    }
    for (int a = 0; a < Z; a++)
        for (int x = team[a]; x; x &= x - 1)
            last[__builtin_ctz(x)] = a;
}
} // namespace
int main(int argc, char **argv) {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    if (argc != 2 || !(cin >> P >> M >> D >> Z))
        return 1;
    fort = string(argv[1]) == "fort";
    raid = string(argv[1]) == "raid";
    for (int j = 0; j < Z; j++)
        cin >> z[j].x >> z[j].y;
    fill(last, last + D, -1);
    for (; cin >> own[0]; t++) {
        for (int j = 1; j < Z; j++)
            cin >> own[j];
        for (int p = 0; p < P; p++)
            for (int i = 0; i < D; i++)
                cin >> pos[p][i].x >> pos[p][i].y;
        observe();
        trade();
        for (int i = 0; i < D; i++) {
            int j = last[i];
            Pt q = z[j];
            if (distanceTo(q, pos[M][i]) <= 100) {
                int next = -1;
                for (int k = 0; k < Z; k++)
                    if (k != j && (next < 0 || distanceTo(q, z[k]) < distanceTo(q, z[next])))
                        next = k;
                double scale = 97 / distanceTo(q, z[next]);
                q = {int(round(q.x + scale * (z[next].x - q.x))),
                     int(round(q.y + scale * (z[next].y - q.y)))};
            }
            cout << q.x << ' ' << q.y << '\n';
        }
        cout.flush();
    }
}
