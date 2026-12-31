// Two offline rivals. Share the wire protocol and observations only.
#include <algorithm>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>
using namespace std;
struct Pt {
    int x, y;
};
double dist(Pt a, Pt b) { return hypot(a.x - b.x, a.y - b.y); }
int P, M, D, Z, t, own[8], pts[4], last[11], eta[4][11][8], intent[4][11];
Pt z[8], pos[4][11], old[4][11];
using Team = vector<int>;
Team freeBy(int j, const Team &a) {
    Team v;
    for (int i = 0; i < D; i++)
        if (a[i] < 0)
            v.push_back(i);
    sort(v.begin(), v.end(), [&](int i, int k) {
        auto cost = [&](int n) {
            return eta[M][n][j] * 100 + dist(pos[M][n], z[j]) * .01 - 20 * (last[n] == j);
        };
        return cost(i) < cost(k);
    });
    return v;
}
// Sentinel matches every threatened guard against a reachable enemy deadline.
// It then chooses the closest viable strict majority, including joint strikes.
Team sentinel() {
    Team a(D, -1);
    vector<pair<int, int>> attacks;
    for (int j = 0; j < Z; j++)
        if (own[j] == M) {
            int need = 0;
            for (int h = 1; h <= min(200 - t, 10); h++) {
                int top = 0;
                for (int p = 0; p < P; p++)
                    if (p != M) {
                        int n = 0;
                        for (int i = 0; i < D; i++)
                            n += eta[p][i][j] <= h && (eta[p][i][j] <= 4 || intent[p][i] == j);
                        top = max(top, n);
                    }
                while (need < top) {
                    attacks.emplace_back(h, j);
                    need++;
                }
            }
        }
    sort(attacks.begin(), attacks.end());
    bool lost[8] = {};
    for (auto [h, j] : attacks) {
        if (lost[j])
            continue;
        Team v = freeBy(j, a);
        if (!v.empty() && eta[M][v[0]][j] <= h)
            a[v[0]] = j;
        else
            lost[j] = true;
    }
    bool done[8] = {};
    for (int r = 0; r < Z; r++) {
        double best = 1e6;
        int goal = -1;
        Team fleet;
        for (int j = 0; j < Z; j++)
            if (own[j] != M && !done[j]) {
                Team v = freeBy(j, a);
                int committed = 0;
                for (int i = 0; i < (int)v.size(); i++) {
                    committed += (last[v[i]] == j);
                    int h = eta[M][v[i]][j], top = 0;
                    for (int p = 0; p < P; p++)
                        if (p != M) {
                            int n = 0;
                            for (int k = 0; k < D; k++)
                                n += eta[p][k][j] <= h && (intent[p][k] == j || eta[p][k][j] <= 2);
                            top = max(top, n);
                        }
                    if (i + 1 <= top || h > 200 - t)
                        continue;
                    double cost = h + 3.1 * i - 1.6 * committed / (i + 1) - 1.0 * (own[j] >= 0);
                    if (cost < best) {
                        best = cost;
                        goal = j;
                        fleet = Team(v.begin(), v.begin() + i + 1);
                    }
                    break;
                }
            }
        if (goal < 0)
            break;
        done[goal] = true;
        for (int i : fleet)
            a[i] = goal;
    }
    for (int i = 0; i < D; i++)
        if (a[i] < 0) {
            int j = intent[M][i];
            for (int k = 0; k < Z; k++)
                if (eta[M][i][k] - 2 * (own[k] == M) < eta[M][i][j] - 2 * (own[j] == M))
                    j = k;
            a[i] = j;
        }
    return a;
}
// Sweep auctions territory by discounted scoring time per committed drone.
// Each lot simulates a wave of arrivals against the strongest *single* rival.
Team sweep() {
    Team a(D, -1);
    bool sold[8] = {};
    int horizon = min(200 - t, 24);
    for (int r = 0; r < Z; r++) {
        double best = 0;
        Team lot;
        int goal = -1;
        for (int j = 0; j < Z; j++)
            if (!sold[j]) {
                Team v = freeBy(j, a);
                int pressure[25] = {};
                for (int p = 0; p < P; p++)
                    if (p != M) {
                        int arrivals[25] = {}, n = 0;
                        for (int i = 0; i < D; i++) {
                            int h = eta[p][i][j];
                            if (h <= horizon && (h == 1 || intent[p][i] == j))
                                arrivals[h]++;
                        }
                        for (int h = 1; h <= horizon; h++) {
                            n += arrivals[h];
                            pressure[h] = max(pressure[h], n);
                        }
                    }
                double inertia = 0;
                for (int k = 1; k <= (int)v.size(); k++) {
                    int due = eta[M][v[k - 1]][j];
                    if (due > horizon)
                        break;
                    inertia += (last[v[k - 1]] == j ? .8 : 0) - due * .24;
                    bool hold = own[j] == M, passive = hold;
                    double value = 0;
                    for (int h = 1, n = 0; h <= horizon; h++) {
                        while (n < k && eta[M][v[n]][j] <= h)
                            n++;
                        if (pressure[h])
                            passive = false;
                        if (n != pressure[h])
                            hold = n > pressure[h];
                        if (hold && !passive)
                            value += 1.3 - .028 * h;
                    }
                    if (own[j] >= 0 && own[j] != M)
                        value *= 1 + min(.3, pts[own[j]] * .00085);
                    double bid = (value + inertia) / (1 + .58 * (k - 1));
                    if (bid > best) {
                        best = bid;
                        goal = j;
                        lot = Team(v.begin(), v.begin() + k);
                    }
                }
            }
        if (goal < 0)
            break;
        sold[goal] = true;
        for (int i : lot)
            a[i] = goal;
    }
    int load[8] = {};
    for (int j : a)
        if (j >= 0)
            load[j]++;
    for (int i = 0; i < D; i++)
        if (a[i] < 0) {
            double cost = 1e9;
            for (int j = 0; j < Z; j++) {
                double x = eta[M][i][j] + 1.7 * load[j] - 2 * (last[i] == j) - 3 * (own[j] != M);
                if (x < cost) {
                    a[i] = j;
                    cost = x;
                }
            }
            load[a[i]]++;
        }
    return a;
}
// Relay repeatedly reroutes individual drones and pairs until no local
// exchange increases its territory score. Defenders get full credit on ties.
// Incoming pressure decays with distance unless the rival is heading here.
Team relay() {
    int h = min(200 - t, 26);
    int wave[8][27] = {};
    for (int j = 0; j < Z; j++)
        for (int p = 0; p < P; p++)
            if (p != M) {
                int count[27] = {};
                for (int i = 0; i < D; i++) {
                    int u = eta[p][i][j];
                    if (intent[p][i] != j && u > 2)
                        u += 18;
                    for (int k = u; k <= h; k++)
                        count[k]++;
                }
                for (int k = 1; k <= h; k++)
                    wave[j][k] = max(wave[j][k], count[k]);
            }
    Team a(D);
    for (int i = 0; i < D; i++)
        a[i] = last[i] >= 0 ? last[i] : intent[M][i];
    auto utility = [&](int j) {
        int events[27] = {};
        double v = 0;
        for (int i = 0; i < D; i++)
            if (a[i] == j) {
                int u = eta[M][i][j];
                if (u <= h)
                    events[u]++;
                v += .65 * (last[i] == j) - .13 * u;
            }
        bool mine = own[j] == M;
        for (int k = 1, n = 0; k <= h; k++) {
            n += events[k];
            if (n != wave[j][k])
                mine = n > wave[j][k];
            if (mine)
                v += 1 + .2 * (own[j] == M);
            else if (n && n == wave[j][k])
                v += .04;
        }
        return v;
    };
    double current[8];
    for (int j = 0; j < Z; j++)
        current[j] = utility(j);
    for (int pass = 0; pass < 2; pass++)
        for (int i = 0; i < D; i++) {
            int from = a[i], to = from, partner = i;
            double best = .01;
            for (int k = i; k < D; k++)
                if (a[k] == from)
                    for (int j = 0; j < Z; j++)
                        if (j != from) {
                            a[i] = a[k] = j;
                            double gain = utility(from) + utility(j) - current[from] - current[j];
                            if (gain > best) {
                                best = gain;
                                partner = k;
                                to = j;
                            }
                            a[i] = a[k] = from;
                        }
            a[i] = a[partner] = to;
            current[from] = utility(from);
            current[to] = utility(to);
        }
    return a;
}
int main(int argc, char **argv) {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    if (!(cin >> P >> M >> D >> Z))
        return 0;
    for (int j = 0; j < Z; j++)
        cin >> z[j].x >> z[j].y;
    fill(last, last + D, -1);
    for (; cin >> own[0]; t++) {
        for (int j = 1; j < Z; j++)
            cin >> own[j];
        for (int j = 0; j < Z; j++)
            if (own[j] >= 0)
                pts[own[j]]++;
        for (int p = 0; p < P; p++)
            for (int i = 0; i < D; i++) {
                Pt &x = pos[p][i];
                cin >> x.x >> x.y;
                double best = -1e9;
                for (int j = 0; j < Z; j++) {
                    double d = dist(x, z[j]);
                    eta[p][i][j] = max(1, int(ceil(d / 100)) - 1);
                    double val = (t ? dist(old[p][i], z[j]) - d : 0) - .014 * d + 160 * (d <= 100);
                    if (val > best) {
                        best = val;
                        intent[p][i] = j;
                    }
                }
                old[p][i] = x;
            }
        bool edge = argc > 1 && string(argv[1]) == "sweep";
        Team a = edge ? sweep() : (argc > 1 && string(argv[1]) == "relay" ? relay() : sentinel());
        for (int i = 0; i < D; i++) {
            int j = a[i];
            last[i] = j;
            Pt q = z[j];
            if (edge && dist(q, pos[M][i]) <= 100) {
                int next = -1;
                for (int k = 0; k < Z; k++)
                    if (k != j && (next < 0 || dist(q, z[k]) < dist(q, z[next])))
                        next = k;
                double scale = 97 / dist(q, z[next]);
                q = {int(round(q.x + scale * (z[next].x - q.x))),
                     int(round(q.y + scale * (z[next].y - q.y)))};
            }
            cout << q.x << ' ' << q.y << '\n';
        }
        cout.flush();
    }
}
