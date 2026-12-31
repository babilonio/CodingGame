#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <limits>
#include <string>
#include <unordered_map>
#include <vector>

namespace {

const int DX[4] = {0, 1, 0, -1};   // up, right, down, left
const int DY[4] = {-1, 0, 1, 0};
const int INF = 1000000000;
const int MAX_WANDERERS = 64;
const int MAX_OTHERS = 3;
const int BEAM_WIDTH = 72;
const int MAX_DEPTH = 4;
const int SPAWN_PERIOD = 5;

struct Explorer {
    int id, x, y, sanity;
};
struct Wanderer {
    int id, x, y, timer, state, target;
};
struct SimWanderer {
    int x, y, timer, state;
};
struct Node {
    int turn = 0;
    bool finished = false;
    bool ownAlive = true;
    int ownX = 0, ownY = 0, ownSan = 0, ownDeathTurn = -1;
    int oId[MAX_OTHERS] = {-1, -1, -1};
    int oX[MAX_OTHERS] = {0, 0, 0};
    int oY[MAX_OTHERS] = {0, 0, 0};
    int oSan[MAX_OTHERS] = {0, 0, 0};
    int oDeath[MAX_OTHERS] = {-1, -1, -1};
    bool oAlive[MAX_OTHERS] = {false, false, false};
    int wc = 0;
    SimWanderer w[MAX_WANDERERS];
};

struct Solver {
    int width = 0, height = 0, cells = 0;
    std::vector<std::string> grid;
    std::vector<char> walkable;
    std::vector<std::array<int, 4>> neighbours;
    std::vector<int> degree;
    std::vector<int> openDist;
    std::vector<int16_t> dist;     // [target * cells + cell]
    std::vector<uint8_t> stepMask; // [target * cells + start]
    std::vector<std::pair<int, int>> spawns;
    int sanityLonely = 3, sanityGroup = 1, spawnTime = 3, lifeTime = 40;
    static const int MODEL_COUNT = 6;
    int slotModel[MAX_OTHERS] = {4, 4, 4};
    std::unordered_map<int, std::array<int, MODEL_COUNT>> oppScores;
    Node prevState;
    bool hasPrev = false;

    int cellOf(int x, int y) const { return y * width + x; }
    int getDist(int a, int b) const {
        if (a < 0 || b < 0 || a >= cells || b >= cells) return -1;
        return dist[b * cells + a];
    }
    int manhattan(int ax, int ay, int bx, int by) const {
        return std::abs(ax - bx) + std::abs(ay - by);
    }

    void initMap() {
        cells = width * height;
        walkable.assign(cells, 0);
        neighbours.assign(cells, std::array<int, 4>{-1, -1, -1, -1});
        degree.assign(cells, 0);
        for (int y = 0; y < height; ++y) {
            for (int x = 0; x < width; ++x) {
                int c = cellOf(x, y);
                walkable[c] = grid[y][x] != '#';
                if (grid[y][x] == 'w') spawns.emplace_back(x, y);
                if (!walkable[c]) continue;
                for (int d = 0; d < 4; ++d) {
                    int nx = x + DX[d], ny = y + DY[d];
                    if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
                    if (grid[ny][nx] == '#') continue;
                    neighbours[c][degree[c]++] = cellOf(nx, ny);
                }
            }
        }
        openDist.assign(cells, 99);
        std::vector<int> queue(cells);
        int head = 0, tail = 0;
        for (int c = 0; c < cells; ++c) {
            if (walkable[c] && degree[c] >= 3) {
                openDist[c] = 0;
                queue[tail++] = c;
            }
        }
        while (head < tail) {
            int c = queue[head++];
            for (int k = 0; k < degree[c]; ++k) {
                int nb = neighbours[c][k];
                if (openDist[nb] > openDist[c] + 1) {
                    openDist[nb] = openDist[c] + 1;
                    queue[tail++] = nb;
                }
            }
        }
        dist.assign(static_cast<size_t>(cells) * cells, static_cast<int16_t>(-1));
        stepMask.assign(static_cast<size_t>(cells) * cells, 0);
        std::vector<int> d(cells), q(cells);
        for (int target = 0; target < cells; ++target) {
            if (!walkable[target]) continue;
            std::fill(d.begin(), d.end(), -1);
            int qh = 0, qt = 0;
            d[target] = 0;
            q[qt++] = target;
            while (qh < qt) {
                int c = q[qh++];
                for (int k = 0; k < degree[c]; ++k) {
                    int nb = neighbours[c][k];
                    if (d[nb] < 0) {
                        d[nb] = d[c] + 1;
                        q[qt++] = nb;
                    }
                }
            }
            for (int s = 0; s < cells; ++s) {
                dist[static_cast<size_t>(target) * cells + s] = static_cast<int16_t>(d[s]);
                if (!walkable[s] || d[s] <= 0) continue;
                int sx = s % width, sy = s / width;
                uint8_t mask = 0;
                for (int dir = 0; dir < 4; ++dir) {
                    int nx = sx + DX[dir], ny = sy + DY[dir];
                    if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
                    int nc = cellOf(nx, ny);
                    if (walkable[nc] && d[nc] == d[s] - 1) mask |= static_cast<uint8_t>(1u << dir);
                }
                stepMask[static_cast<size_t>(target) * cells + s] = mask;
            }
        }
    }

    void copyNode(const Node& src, Node& dst) const {
        dst.turn = src.turn;
        dst.finished = src.finished;
        dst.ownAlive = src.ownAlive;
        dst.ownX = src.ownX;
        dst.ownY = src.ownY;
        dst.ownSan = src.ownSan;
        dst.ownDeathTurn = src.ownDeathTurn;
        for (int i = 0; i < MAX_OTHERS; ++i) {
            dst.oId[i] = src.oId[i];
            dst.oX[i] = src.oX[i];
            dst.oY[i] = src.oY[i];
            dst.oSan[i] = src.oSan[i];
            dst.oDeath[i] = src.oDeath[i];
            dst.oAlive[i] = src.oAlive[i];
        }
        dst.wc = src.wc;
        for (int i = 0; i < src.wc; ++i) dst.w[i] = src.w[i];
    }

    int chooseAdversarialStep(int wx, int wy, int targetCell, int ownX, int ownY,
                              bool ownAlive) const {
        int wcell = cellOf(wx, wy);
        if (wcell == targetCell) return wcell;
        uint8_t mask = stepMask[static_cast<size_t>(targetCell) * cells + wcell];
        if (!mask) return wcell;
        int ownCell = ownAlive ? cellOf(ownX, ownY) : -1;
        int bestCell = wcell;
        int bestDist = INF, bestMan = INF, bestDir = 9;
        for (int dir = 0; dir < 4; ++dir) {
            if (!(mask & (1u << dir))) continue;
            int nx = wx + DX[dir], ny = wy + DY[dir];
            if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
            int nc = cellOf(nx, ny);
            int db = ownCell >= 0 ? getDist(nc, ownCell) : 0;
            if (db < 0) db = INF;
            int man = ownAlive ? manhattan(nx, ny, ownX, ownY) : 0;
            if (db < bestDist || (db == bestDist && man < bestMan) ||
                (db == bestDist && man == bestMan && dir < bestDir)) {
                bestDist = db;
                bestMan = man;
                bestDir = dir;
                bestCell = nc;
            }
        }
        return bestCell;
    }

    static void modelDirection(int order, int index, int& dx, int& dy) {
        static const int MDX[5][4] = {
            {0, -1, 1, 0},   // up, left, right, down (baseline)
            {-1, 1, 0, 0},   // left, right, up, down (turtle)
            {1, 0, -1, 0},   // right, down, left, up (shadow)
            {0, 1, -1, 0},   // down, right, left, up (kiter)
            {0, 1, 0, -1},   // up, right, down, left (chaser)
        };
        static const int MDY[5][4] = {
            {-1, 0, 0, 1},
            {0, 0, -1, 1},
            {0, 1, 0, -1},
            {1, 0, 0, -1},
            {-1, 0, 1, 0},
        };
        int m = order;
        if (m < 0) m = 0;
        if (m > 4) m = 4;
        dx = MDX[m][index];
        dy = MDY[m][index];
    }

    int maxDegreeAround(int x, int y) const {
        int deg = 0;
        for (int d = 0; d < 4; ++d) {
            int nx = x + DX[d], ny = y + DY[d];
            if (nx >= 0 && nx < width && ny >= 0 && ny < height &&
                walkable[cellOf(nx, ny)]) ++deg;
        }
        return deg;
    }

    int minWandererManhattan(const Node& state, int x, int y) const {
        int best = INF;
        for (int i = 0; i < state.wc; ++i) {
            best = std::min(best, std::abs(state.w[i].x - x) + std::abs(state.w[i].y - y));
        }
        return best;
    }

    int minSpawnDistance(int x, int y) const {
        if (spawns.empty()) return 1000;
        int best = INF;
        for (const auto& sp : spawns) {
            best = std::min(best, std::abs(sp.first - x) + std::abs(sp.second - y));
        }
        return best;
    }

    static bool lexGreater3(int a0, int a1, int a2, int b0, int b1, int b2) {
        if (a0 != b0) return a0 > b0;
        if (a1 != b1) return a1 > b1;
        return a2 > b2;
    }

    void predictOpponent(const Node& state, int slot, int model,
                         int& outX, int& outY) const {
        int ox = state.oX[slot], oy = state.oY[slot];
        outX = ox;
        outY = oy;
        if (model == 0) return; // static
        int radius = 0;
        if (model == 1) radius = 2;      // turtle
        else if (model == 2) radius = 3; // baseline
        else if (model == 3) radius = 4; // shadow
        else if (model == 4) radius = 5; // kiter
        const bool useSpawns = (model == 3 || model == 4);
        const bool degreeTie = (model != 2);
        int fleeOrder = 0;
        if (model == 1) fleeOrder = 1;
        else if (model == 2) fleeOrder = 0;
        else if (model == 3) fleeOrder = 2;
        else if (model == 4) fleeOrder = 0;
        if (model != 5) {
            int curW = minWandererManhattan(state, ox, oy);
            if (curW <= radius) {
                int bestX = ox, bestY = oy;
                int best0 = curW;
                int best1 = useSpawns ? -minSpawnDistance(ox, oy) : 0;
                int best2 = degreeTie ? maxDegreeAround(ox, oy) : 0;
                for (int d = 0; d < 4; ++d) {
                    int ndx, ndy;
                    modelDirection(fleeOrder, d, ndx, ndy);
                    int nx = ox + ndx, ny = oy + ndy;
                    if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
                    if (!walkable[cellOf(nx, ny)]) continue;
                    int k0 = minWandererManhattan(state, nx, ny);
                    int k1 = useSpawns ? -minSpawnDistance(nx, ny) : 0;
                    int k2 = degreeTie ? maxDegreeAround(nx, ny) : 0;
                    bool better = degreeTie
                        ? lexGreater3(k0, k1, k2, best0, best1, best2)
                        : (k0 > best0);
                    if (better) {
                        best0 = k0; best1 = k1; best2 = k2;
                        bestX = nx; bestY = ny;
                    }
                }
                outX = bestX; outY = bestY;
                return;
            }
        }
        // group / approach behavior
        bool grouped = false;
        if (state.ownAlive && manhattan(state.ownX, state.ownY, ox, oy) <= 2) grouped = true;
        for (int j = 0; j < MAX_OTHERS && !grouped; ++j) {
            if (j != slot && state.oAlive[j] &&
                manhattan(state.oX[j], state.oY[j], ox, oy) <= 2) grouped = true;
        }
        if (grouped) return;
        int tx = ox, ty = oy, bestMan = INF;
        bool hasTarget = false;
        if (state.ownAlive) {
            int m = manhattan(state.ownX, state.ownY, ox, oy);
            if (m < bestMan) { bestMan = m; tx = state.ownX; ty = state.ownY; hasTarget = true; }
        }
        for (int j = 0; j < MAX_OTHERS; ++j) {
            if (j == slot || !state.oAlive[j]) continue;
            int m = manhattan(state.oX[j], state.oY[j], ox, oy);
            if (m < bestMan) { bestMan = m; tx = state.oX[j]; ty = state.oY[j]; hasTarget = true; }
        }
        if (!hasTarget) return;
        int groupOrder = 0;
        if (model == 1) groupOrder = 1;
        else if (model == 2) groupOrder = 0;
        else if (model == 3) groupOrder = 2;
        else if (model == 4) groupOrder = 3;
        else if (model == 5) groupOrder = 4;
        int bestDist = bestMan;
        int bestX = ox, bestY = oy;
        for (int d = 0; d < 4; ++d) {
            int ndx, ndy;
            modelDirection(groupOrder, d, ndx, ndy);
            int nx = ox + ndx, ny = oy + ndy;
            if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
            if (!walkable[cellOf(nx, ny)]) continue;
            int m = manhattan(nx, ny, tx, ty);
            if (m < bestDist) {
                bestDist = m;
                bestX = nx;
                bestY = ny;
            }
        }
        outX = bestX; outY = bestY;
    }

    void applyTurn(const Node& p, int ax, int ay, Node& c) const {
        copyNode(p, c);
        // Start-of-turn positions for spawn wave selection.
        int startCount = 0;
        int startX[4], startY[4];
        if (p.ownAlive) {
            startX[startCount] = p.ownX;
            startY[startCount] = p.ownY;
            ++startCount;
        }
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (p.oAlive[i]) {
                startX[startCount] = p.oX[i];
                startY[startCount] = p.oY[i];
                ++startCount;
            }
        }
        // 1. Own explorer moves; others stay fixed in the forecast.
        if (c.ownAlive) {
            c.ownX = ax;
            c.ownY = ay;
        }
        // predicted opponent movement using the currently selected model per
        // opponent slot (learned from observed transitions).
        for (int oi = 0; oi < MAX_OTHERS; ++oi) {
            if (!p.oAlive[oi]) continue;
            int nx, ny;
            predictOpponent(p, oi, slotModel[oi], nx, ny);
            c.oX[oi] = nx;
            c.oY[oi] = ny;
        }
        // 2. Wandering minions move toward nearest alive explorer; target and
        // equal-BFS-distance path ties are resolved adversarially against us.
        for (int wi = 0; wi < c.wc; ++wi) {
            SimWanderer& w = c.w[wi];
            if (w.state != 1) continue;
            int wcell = cellOf(w.x, w.y);
            int bestDist = INF;
            int ownD = INF;
            if (c.ownAlive) {
                ownD = getDist(wcell, cellOf(c.ownX, c.ownY));
                if (ownD >= 0 && ownD < bestDist) bestDist = ownD;
            }
            int otherDist[MAX_OTHERS];
            for (int i = 0; i < MAX_OTHERS; ++i) {
                otherDist[i] = INF;
                if (!c.oAlive[i]) continue;
                int d = getDist(wcell, cellOf(c.oX[i], c.oY[i]));
                if (d >= 0) {
                    otherDist[i] = d;
                    if (d < bestDist) bestDist = d;
                }
            }
            if (bestDist >= INF) continue;
            int targetCell = -1;
            if (c.ownAlive && ownD == bestDist) {
                targetCell = cellOf(c.ownX, c.ownY);
            } else {
                for (int i = 0; i < MAX_OTHERS; ++i) {
                    if (c.oAlive[i] && otherDist[i] == bestDist) {
                        targetCell = cellOf(c.oX[i], c.oY[i]);
                        break;
                    }
                }
            }
            if (targetCell < 0) continue;
            int nc = chooseAdversarialStep(w.x, w.y, targetCell, c.ownX, c.ownY, c.ownAlive);
            w.x = nc % width;
            w.y = nc / width;
        }
        // 3. Spooks: every explorer on a wandering minion cell loses 20.
        int ownSpook = 0;
        int otherSpook[MAX_OTHERS] = {0, 0, 0};
        int kept = 0;
        for (int wi = 0; wi < c.wc; ++wi) {
            SimWanderer w = c.w[wi];
            bool hit = false;
            if (w.state == 1) {
                if (c.ownAlive && w.x == c.ownX && w.y == c.ownY) {
                    ++ownSpook;
                    hit = true;
                }
                for (int i = 0; i < MAX_OTHERS; ++i) {
                    if (c.oAlive[i] && w.x == c.oX[i] && w.y == c.oY[i]) {
                        ++otherSpook[i];
                        hit = true;
                    }
                }
            }
            if (!hit) c.w[kept++] = w;
        }
        c.wc = kept;
        // 4. Timers, conversions and removals.
        kept = 0;
        for (int wi = 0; wi < c.wc; ++wi) {
            SimWanderer w = c.w[wi];
            w.timer -= 1;
            if (w.state == 0 && w.timer <= 0) {
                w.state = 1;
                w.timer = lifeTime;
            } else if (w.state == 1 && w.timer <= 0) {
                continue;
            }
            c.w[kept++] = w;
        }
        c.wc = kept;
        // 5. Spawn wave at end of turns divisible by 5 using start-of-turn
        // alive explorer positions; all spawn points tied for max min-distance.
        if (p.turn % SPAWN_PERIOD == 0 && startCount > 0 && !spawns.empty()) {
            int bestSpawnDist = -1;
            std::vector<int> chosen;
            for (size_t si = 0; si < spawns.size(); ++si) {
                int d = INF;
                for (int k = 0; k < startCount; ++k) {
                    d = std::min(d, manhattan(spawns[si].first, spawns[si].second,
                                              startX[k], startY[k]));
                }
                if (d > bestSpawnDist) {
                    bestSpawnDist = d;
                    chosen.assign(1, static_cast<int>(si));
                } else if (d == bestSpawnDist) {
                    chosen.push_back(static_cast<int>(si));
                }
            }
            int initialTimer = std::max(0, spawnTime - 1);
            for (int si : chosen) {
                if (c.wc >= MAX_WANDERERS) break;
                c.w[c.wc++] = SimWanderer{spawns[si].first, spawns[si].second,
                                          initialTimer, 0};
            }
        }
        // 6. Passive sanity decay using post-movement grouping positions.
        int aliveStartCount = startCount;
        if (p.ownAlive) {
            bool grouped = false;
            for (int i = 0; i < MAX_OTHERS; ++i) {
                if (p.oAlive[i] &&
                    manhattan(c.ownX, c.ownY, c.oX[i], c.oY[i]) <= 2) {
                    grouped = true;
                    break;
                }
            }
            int loss = (grouped ? sanityGroup : sanityLonely) + 20 * ownSpook;
            c.ownSan = p.ownSan - loss;
            if (c.ownSan <= 0) {
                c.ownAlive = false;
                c.ownDeathTurn = p.turn;
            }
        }
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (!p.oAlive[i]) continue;
            bool grouped = false;
            if (p.ownAlive &&
                manhattan(c.ownX, c.ownY, c.oX[i], c.oY[i]) <= 2) grouped = true;
            for (int j = 0; j < MAX_OTHERS && !grouped; ++j) {
                if (j != i && p.oAlive[j] &&
                    manhattan(c.oX[j], c.oY[j], c.oX[i], c.oY[i]) <= 2) {
                    grouped = true;
                }
            }
            int loss = (grouped ? sanityGroup : sanityLonely) + 20 * otherSpook[i];
            c.oSan[i] = p.oSan[i] - loss;
            if (c.oSan[i] <= 0) {
                c.oAlive[i] = false;
                c.oDeath[i] = p.turn;
            }
        }
        // 7. Terminal state: all dead, or a sole survivor finishing its final turn.
        bool anyAlive = c.ownAlive;
        for (int i = 0; i < MAX_OTHERS; ++i) anyAlive = anyAlive || c.oAlive[i];
        c.finished = (!anyAlive) || (aliveStartCount == 1);
        c.turn = p.turn + 1;
    }

    long long evaluate(const Node& n) const {
        auto ownSurvival = [&]() -> long long {
            if (n.ownAlive) {
                if (n.finished) return static_cast<long long>(std::max(0, n.turn - 1));
                bool grouped = false;
                for (int i = 0; i < MAX_OTHERS; ++i) {
                    if (n.oAlive[i] && manhattan(n.ownX, n.ownY, n.oX[i], n.oY[i]) <= 2) {
                        grouped = true;
                        break;
                    }
                }
                int loss = grouped ? sanityGroup : sanityLonely;
                if (loss < 1) loss = 1;
                long long remaining = (static_cast<long long>(std::max(0, n.ownSan)) + loss - 1) / loss;
                return static_cast<long long>(std::max(0, n.turn - 1)) + remaining;
            }
            return static_cast<long long>(std::max(0, n.ownDeathTurn));
        };
        long long ownEst = ownSurvival();
        long long maxOpp = 0;
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (!n.oAlive[i] && n.oDeath[i] < 0) continue;
            long long est;
            if (n.finished) {
                est = n.oAlive[i] ? static_cast<long long>(std::max(0, n.turn - 1))
                                  : static_cast<long long>(std::max(0, n.oDeath[i]));
            } else if (!n.oAlive[i]) {
                est = static_cast<long long>(std::max(0, n.oDeath[i]));
            } else {
                bool grouped = false;
                if (n.ownAlive && manhattan(n.ownX, n.ownY, n.oX[i], n.oY[i]) <= 2) grouped = true;
                for (int j = 0; j < MAX_OTHERS && !grouped; ++j) {
                    if (j != i && n.oAlive[j] &&
                        manhattan(n.oX[j], n.oY[j], n.oX[i], n.oY[i]) <= 2) grouped = true;
                }
                int loss = grouped ? sanityGroup : sanityLonely;
                if (loss < 1) loss = 1;
                long long remaining = (static_cast<long long>(std::max(0, n.oSan[i])) + loss - 1) / loss;
                est = static_cast<long long>(std::max(0, n.turn - 1)) + remaining;
            }
            maxOpp = std::max(maxOpp, est);
        }
        long long value = ownEst * 100000LL + (ownEst - maxOpp) * 1200LL;
        if (!n.ownAlive) return value;

        // Grouping / buddy tethering quality at the leaf.
        int nearCount = 0;
        int nearestOtherMan = INF;
        int nearestOtherBfs = INF;
        int sameCell = 0;
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (!n.oAlive[i]) continue;
            int man = manhattan(n.ownX, n.ownY, n.oX[i], n.oY[i]);
            nearestOtherMan = std::min(nearestOtherMan, man);
            int db = getDist(cellOf(n.ownX, n.ownY), cellOf(n.oX[i], n.oY[i]));
            if (db >= 0) nearestOtherBfs = std::min(nearestOtherBfs, db);
            if (man <= 2) ++nearCount;
            if (man == 0) ++sameCell;
        }
        if (nearCount > 0) {
            value += 1600 + 220 * std::min(nearCount, 3);
            if (sameCell > 0) value -= 260; // stacked cell shares spooks
        } else if (nearestOtherBfs < INF) {
            value -= static_cast<long long>(std::min(nearestOtherBfs, 40)) * 75LL;
        }

        // Leaf danger from all wanderers (future beyond the search horizon).
        long long danger = 0;
        int minThreat = INF;
        int ownCell = cellOf(n.ownX, n.ownY);
        for (int wi = 0; wi < n.wc; ++wi) {
            const SimWanderer& w = n.w[wi];
            int d = getDist(cellOf(w.x, w.y), ownCell);
            if (d < 0) continue;
            int eff = d + (w.state == 0 ? w.timer : 0);
            minThreat = std::min(minThreat, eff);
            if (eff <= 0) danger += 2400;
            else if (eff == 1) danger += 1500;
            else if (eff == 2) danger += 520;
            else if (eff == 3) danger += 180;
            else if (eff <= 5) danger += 45;
            else if (eff <= 8) danger += 12;
        }
        if (ownEst - maxOpp > 15) danger = danger * 3 / 2;
        value -= danger;

        // Mobility / dead-end escape quality.
        int c = cellOf(n.ownX, n.ownY);
        value += std::min(degree[c], 3) * 22;
        value -= std::min(openDist[c], 8) * 30;
        if (minThreat <= 4 && degree[c] <= 1) value -= 800;
        if (minThreat <= 3 && degree[c] <= 2) value -= 180;
        return value;
    }

    struct Scored {
        Node node;
        int firstAction;
        long long value;
    };

    std::string referencePick(const Node& root) const {
        auto minWM = [&](int x, int y) {
            int best = INF;
            for (int i = 0; i < root.wc; ++i)
                best = std::min(best, manhattan(x, y, root.w[i].x, root.w[i].y));
            return best;
        };
        static const int RDX[4] = {0, -1, 1, 0};
        static const int RDY[4] = {-1, 0, 0, 1};
        if (root.wc > 0) {
            int cur = minWM(root.ownX, root.ownY);
            if (cur <= 3) {
                int best = cur, bx = root.ownX, by = root.ownY;
                bool moved = false;
                for (int d = 0; d < 4; ++d) {
                    int nx = root.ownX + RDX[d], ny = root.ownY + RDY[d];
                    if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
                    if (!walkable[cellOf(nx, ny)]) continue;
                    int dist = minWM(nx, ny);
                    if (dist > best) { best = dist; bx = nx; by = ny; moved = true; }
                }
                if (moved) return "MOVE " + std::to_string(bx) + " " + std::to_string(by);
                return "WAIT";
            }
        }
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (root.oAlive[i] && manhattan(root.ownX, root.ownY, root.oX[i], root.oY[i]) <= 2)
                return "WAIT";
        }
        int target = -1, bestMan = INF;
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (!root.oAlive[i]) continue;
            int m = manhattan(root.ownX, root.ownY, root.oX[i], root.oY[i]);
            if (m < bestMan) { bestMan = m; target = i; }
        }
        if (target >= 0) {
            int tx = root.oX[target], ty = root.oY[target];
            int best = bestMan, bx = root.ownX, by = root.ownY;
            bool moved = false;
            for (int d = 0; d < 4; ++d) {
                int nx = root.ownX + RDX[d], ny = root.ownY + RDY[d];
                if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
                if (!walkable[cellOf(nx, ny)]) continue;
                int dist = manhattan(nx, ny, tx, ty);
                if (dist < best) { best = dist; bx = nx; by = ny; moved = true; }
            }
            if (moved) return "MOVE " + std::to_string(bx) + " " + std::to_string(by);
        }
        return "WAIT";
    }

    std::string chooseAction(const Node& root, const std::vector<std::pair<int, int>>& rootCells) {
        auto startTime = std::chrono::steady_clock::now();
        auto expired = [&]() {
            return std::chrono::steady_clock::now() - startTime > std::chrono::milliseconds(24);
        };
        const int actionCount = static_cast<int>(rootCells.size());
        std::array<long long, 5> bestFinal;
        bestFinal.fill(std::numeric_limits<long long>::min());
        if (!root.ownAlive || root.finished) return "WAIT";

        std::vector<Scored> current;
        current.reserve(static_cast<size_t>(BEAM_WIDTH) * 2);
        // Depth 1: evaluate all root actions.
        for (int a = 0; a < actionCount; ++a) {
            if (expired() && a > 0) break;
            Node child;
            applyTurn(root, rootCells[a].first, rootCells[a].second, child);
            long long val = evaluate(child);
            if (bestFinal[a] == std::numeric_limits<long long>::min() || val > bestFinal[a])
                bestFinal[a] = val;
            if (child.finished || !child.ownAlive) continue;
            current.push_back({child, a, val});
        }
        if (current.empty()) {
            int bestA = 0;
            for (int a = 1; a < actionCount; ++a)
                if (bestFinal[a] > bestFinal[bestA]) bestA = a;
            return actionName(root, rootCells[bestA]);
        }
        std::stable_sort(current.begin(), current.end(),
                         [](const Scored& x, const Scored& y) { return x.value > y.value; });
        if (static_cast<int>(current.size()) > BEAM_WIDTH) current.resize(BEAM_WIDTH);

        for (int depth = 2; depth <= MAX_DEPTH && !current.empty(); ++depth) {
            std::vector<Scored> next;
            next.reserve(current.size() * 5);
            bool stop = false;
            for (const Scored& item : current) {
                if (expired()) { stop = true; break; }
                const Node& state = item.node;
                int c = cellOf(state.ownX, state.ownY);
                int actionsX[5] = {state.ownX};
                int actionsY[5] = {state.ownY};
                int count = 1;
                for (int k = 0; k < degree[c]; ++k) {
                    int nb = neighbours[c][k];
                    actionsX[count] = nb % width;
                    actionsY[count] = nb / width;
                    ++count;
                }
                for (int a = 0; a < count; ++a) {
                    if (expired()) { stop = true; break; }
                    Node child;
                    applyTurn(state, actionsX[a], actionsY[a], child);
                    long long val = evaluate(child);
                    if (child.finished || !child.ownAlive) {
                        if (val > bestFinal[item.firstAction])
                            bestFinal[item.firstAction] = val;
                        continue;
                    }
                    next.push_back({child, item.firstAction, val});
                }
                if (stop) break;
            }
            if (next.empty()) break;
            std::stable_sort(next.begin(), next.end(),
                             [](const Scored& x, const Scored& y) { return x.value > y.value; });
            if (static_cast<int>(next.size()) > BEAM_WIDTH) next.resize(BEAM_WIDTH);
            current.swap(next);
            if (stop || expired()) break;
        }
        for (const Scored& item : current) {
            long long val = evaluate(item.node);
            if (val > bestFinal[item.firstAction]) bestFinal[item.firstAction] = val;
        }
        int bestA = 0;
        for (int a = 1; a < actionCount; ++a) {
            if (bestFinal[a] > bestFinal[bestA]) bestA = a;
        }
        const std::string preferred = referencePick(root);
        for (int a = 0; a < actionCount; ++a) {
            if (actionName(root, rootCells[a]) == preferred &&
                bestFinal[a] == bestFinal[bestA]) {
                bestA = a;
                break;
            }
        }
        return actionName(root, rootCells[bestA]);
    }

    static std::string actionName(const Node& root, const std::pair<int, int>& cell) {
        if (cell.first == root.ownX && cell.second == root.ownY) return "WAIT";
        return "MOVE " + std::to_string(cell.first) + " " + std::to_string(cell.second);
    }
};

} // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Solver solver;
    if (!(std::cin >> solver.width >> solver.height)) return 0;
    solver.grid.resize(solver.height);
    for (int y = 0; y < solver.height; ++y) std::cin >> solver.grid[y];
    if (!(std::cin >> solver.sanityLonely >> solver.sanityGroup
          >> solver.spawnTime >> solver.lifeTime)) return 0;
    solver.initMap();
    long long turnIndex = 0;
    while (true) {
        int entityCount;
        if (!(std::cin >> entityCount)) break;
        Node root;
        root.turn = static_cast<int>(turnIndex);
        bool hasOwn = false;
        int otherCount = 0;
        for (int i = 0; i < entityCount; ++i) {
            std::string type;
            int id, x, y, p0, p1, p2;
            if (!(std::cin >> type >> id >> x >> y >> p0 >> p1 >> p2)) return 0;
            if (type == "EXPLORER") {
                if (!hasOwn) {
                    hasOwn = true;
                    root.ownAlive = true;
                    root.ownX = x;
                    root.ownY = y;
                    root.ownSan = p0;
                } else if (otherCount < MAX_OTHERS) {
                    root.oAlive[otherCount] = true;
                    root.oId[otherCount] = id;
                    root.oX[otherCount] = x;
                    root.oY[otherCount] = y;
                    root.oSan[otherCount] = p0;
                    ++otherCount;
                }
            } else if (type == "WANDERER") {
                if (root.wc < MAX_WANDERERS) {
                    root.w[root.wc++] = SimWanderer{x, y, p0, p1};
                }
            }
        }
        if (solver.hasPrev) {
            for (int i = 0; i < MAX_OTHERS; ++i) {
                if (!root.oAlive[i]) continue;
                int prevSlot = -1;
                for (int j = 0; j < MAX_OTHERS; ++j) {
                    if (solver.prevState.oAlive[j] && solver.prevState.oId[j] == root.oId[i]) {
                        prevSlot = j;
                        break;
                    }
                }
                if (prevSlot < 0) continue;
                auto& scores = solver.oppScores[root.oId[i]];
                for (int m = 0; m < Solver::MODEL_COUNT; ++m) {
                    int px, py;
                    solver.predictOpponent(solver.prevState, prevSlot, m, px, py);
                    if (px == root.oX[i] && py == root.oY[i]) ++scores[m];
                }
            }
        }
        for (int i = 0; i < MAX_OTHERS; ++i) {
            if (!root.oAlive[i]) { solver.slotModel[i] = 4; continue; }
            auto it = solver.oppScores.find(root.oId[i]);
            int bestModel = 4, bestScore = -1;
            if (it != solver.oppScores.end()) {
                for (int m = 0; m < Solver::MODEL_COUNT; ++m) {
                    if (it->second[m] > bestScore ||
                        (it->second[m] == bestScore && m == 4)) {
                        bestScore = it->second[m];
                        bestModel = m;
                    }
                }
            }
            solver.slotModel[i] = bestModel;
        }
        std::string action = "WAIT";
        if (hasOwn && root.ownAlive &&
            root.ownX >= 0 && root.ownX < solver.width &&
            root.ownY >= 0 && root.ownY < solver.height &&
            solver.walkable[solver.cellOf(root.ownX, root.ownY)]) {
            std::vector<std::pair<int, int>> rootCells;
            rootCells.emplace_back(root.ownX, root.ownY);
            int c = solver.cellOf(root.ownX, root.ownY);
            for (int k = 0; k < solver.degree[c]; ++k) {
                int nb = solver.neighbours[c][k];
                rootCells.emplace_back(nb % solver.width, nb / solver.width);
            }
            // With no other explorers or wanderers, any legal move is safe;
            // keep WAIT deterministic.
            action = solver.chooseAction(root, rootCells);
        }
        solver.prevState = root;
        solver.hasPrev = true;
        std::cout << action << '\n' << std::flush;
        ++turnIndex;
    }
    return 0;
}
