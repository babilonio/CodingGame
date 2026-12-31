#include <algorithm>
#include <array>
#include <chrono>
#include <functional>
#include <iostream>
#include <limits>
#include <queue>
#include <string>
#include <utility>
#include <vector>

struct Explorer {
    int id, x, y, sanity;
};
struct Wanderer {
    int id, x, y, timer, state, target;
};

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int width, height;
    if (!(std::cin >> width >> height)) return 0;
    std::vector<std::string> grid(height);
    for (int y = 0; y < height; ++y) std::cin >> grid[y];
    int sanityLossLonely, sanityLossGroup, wandererSpawnTime, wandererLifeTime;
    if (!(std::cin >> sanityLossLonely >> sanityLossGroup
          >> wandererSpawnTime >> wandererLifeTime)) return 0;
#ifdef TRACE_INPUT
    std::cerr << "COK_MAP TRACE_INPUT " << width << ' ' << height << ' '
              << sanityLossLonely << ' ' << sanityLossGroup << ' '
              << wandererSpawnTime << ' ' << wandererLifeTime;
    for (const std::string& row : grid) std::cerr << " | " << row;
    std::cerr << '\n' << std::flush;
#endif
    const int DX[4] = {0, -1, 1, 0};
    const int DY[4] = {-1, 0, 0, 1};
    const int INF = 1000000000;
    const int cells = width * height;
    auto indexOf = [width](int x, int y) { return y * width + x; };
    std::vector<char> walkable(cells, 0);
    std::vector<std::array<int, 4>> neighbours(cells);
    std::vector<int> degree(cells, 0);
    std::vector<std::pair<int, int>> spawns;
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            int cell = indexOf(x, y);
            walkable[cell] = grid[y][x] != '#';
            neighbours[cell].fill(-1);
            if (grid[y][x] == 'w') spawns.emplace_back(x, y);
            if (!walkable[cell]) continue;
            for (int d = 0; d < 4; ++d) {
                int nx = x + DX[d], ny = y + DY[d];
                if (nx < 0 || nx >= width || ny < 0 || ny >= height) continue;
                if (grid[ny][nx] == '#') continue;
                neighbours[cell][degree[cell]++] = indexOf(nx, ny);
            }
        }
    }
    std::vector<int> queue(cells);
    std::vector<int> openDist(cells, 99);
    {
        int head = 0, tail = 0;
        for (int c = 0; c < cells; ++c) {
            if (walkable[c] && degree[c] >= 3) {
                openDist[c] = 0;
                queue[tail++] = c;
            }
        }
        while (head < tail) {
            int cell = queue[head++];
            for (int k = 0; k < degree[cell]; ++k) {
                int next = neighbours[cell][k];
                if (openDist[next] > openDist[cell] + 1) {
                    openDist[next] = openDist[cell] + 1;
                    queue[tail++] = next;
                }
            }
        }
    }
    std::vector<int> dist(cells), threat(cells), scratch(cells), parent(cells);
    long long turnIndex = 0;
    while (true) {
        const auto deadlineStart = std::chrono::steady_clock::now();
        auto expired = [&deadlineStart]() {
            auto elapsed = std::chrono::steady_clock::now() - deadlineStart;
            return elapsed > std::chrono::milliseconds(35);
        };
        int entityCount;
        if (!(std::cin >> entityCount)) break;
        Explorer own{-1, 0, 0, 0};
        bool hasOwn = false;
        std::vector<Explorer> others;
        std::vector<Wanderer> wanderers;
        std::vector<std::string> traceParts;
#ifdef TRACE_INPUT
        traceParts.reserve(static_cast<size_t>(entityCount));
#endif
        for (int i = 0; i < entityCount; ++i) {
            std::string type;
            int id, x, y, p0, p1, p2;
            if (!(std::cin >> type >> id >> x >> y >> p0 >> p1 >> p2)) return 0;
#ifdef TRACE_INPUT
            traceParts.push_back(type + ":" + std::to_string(id) + ":" +
                                 std::to_string(x) + ":" + std::to_string(y) + ":" +
                                 std::to_string(p0) + ":" + std::to_string(p1) + ":" +
                                 std::to_string(p2));
#endif
            if (type == "EXPLORER") {
                if (!hasOwn) {
                    own = Explorer{id, x, y, p0};
                    hasOwn = true;
                } else {
                    others.push_back(Explorer{id, x, y, p0});
                }
            } else if (type == "WANDERER") {
                wanderers.push_back(Wanderer{id, x, y, p0, p1, p2});
            }
        }
#ifdef TRACE_INPUT
        std::cerr << "COK_IN " << turnIndex << ' ' << entityCount;
        for (const std::string& part : traceParts) std::cerr << " ; " << part;
        std::cerr << '\n' << std::flush;
#endif
        ++turnIndex;
        std::string action = "WAIT";
        if (hasOwn && own.x >= 0 && own.x < width && own.y >= 0 && own.y < height &&
            walkable[indexOf(own.x, own.y)] && !expired()) {
            int ownIdx = indexOf(own.x, own.y);
            auto bfs = [&](int start, std::vector<int>& out) {
                std::fill(out.begin(), out.end(), -1);
                if (start < 0 || start >= cells || !walkable[start]) return;
                int head = 0, tail = 0;
                out[start] = 0;
                queue[tail++] = start;
                while (head < tail) {
                    int cell = queue[head++];
                    for (int k = 0; k < degree[cell]; ++k) {
                        int next = neighbours[cell][k];
                        if (out[next] < 0) {
                            out[next] = out[cell] + 1;
                            queue[tail++] = next;
                        }
                    }
                }
            };
            std::fill(threat.begin(), threat.end(), INF);
            for (const Wanderer& w : wanderers) {
                if (expired()) break;
                if (w.x < 0 || w.x >= width || w.y < 0 || w.y >= height) continue;
                int start = indexOf(w.x, w.y);
                if (!walkable[start]) continue;
                bfs(start, scratch);
                int delay = w.state == 0 ? std::max(0, w.timer) : 0;
                for (int c = 0; c < cells; ++c) {
                    if (scratch[c] < 0) continue;
                    int effective = scratch[c] + delay;
                    if (effective < threat[c]) threat[c] = effective;
                }
            }
            int nearOwn = 0;
            for (const Explorer& o : others) {
                if (std::abs(o.x - own.x) + std::abs(o.y - own.y) <= 2) ++nearOwn;
            }
            auto predictedSpawn = [&](int cx, int cy, int& px, int& py) {
                if (spawns.empty()) return false;
                int bestNearest = -1;
                for (const auto& sp : spawns) {
                    int nearest = std::abs(cx - sp.first) + std::abs(cy - sp.second);
                    for (const Explorer& o : others) {
                        nearest = std::min(nearest,
                            std::abs(o.x - sp.first) + std::abs(o.y - sp.second));
                    }
                    if (nearest > bestNearest) {
                        bestNearest = nearest;
                        px = sp.first;
                        py = sp.second;
                    }
                }
                return true;
            };
            auto spawnRiskFor = [&](int cx, int cy) -> long long {
                int px = 0, py = 0;
                if (!predictedSpawn(cx, cy, px, py)) return 0;
                int distance = std::abs(cx - px) + std::abs(cy - py);
                if (distance > 1) return 0;
                long long risk = 250 + 80 * std::max(0, 4 - wandererSpawnTime);
                if (wandererLifeTime < 20) risk /= 2;
                if (distance == 0) risk += 250;
                return risk;
            };
            long long groupWeight = std::max(1, sanityLossLonely - sanityLossGroup);
            int currentThreat = threat[ownIdx];
            bool cornered = openDist[ownIdx] >= 2 || degree[ownIdx] <= 2;
            bool lateGame = own.sanity <= 60 || others.size() <= 1;
            bool acute = currentThreat <= (lateGame ? 4 : 3) ||
                         (currentThreat <= 5 && cornered);
            if (!expired() && acute) {
                // Acute kite: prefer escape distance, open space, and no dead ends.
                long long bestScore = std::numeric_limits<long long>::min();
                int bestX = own.x, bestY = own.y;
                std::array<std::pair<int, int>, 5> candidates;
                int candidateCount = 0;
                candidates[candidateCount++] = {own.x, own.y};
                for (int k = 0; k < degree[ownIdx]; ++k) {
                    int next = neighbours[ownIdx][k];
                    candidates[candidateCount++] = {next % width, next / width};
                }
                for (int ci = 0; ci < candidateCount; ++ci) {
                    if (expired()) break;
                    int cx = candidates[ci].first, cy = candidates[ci].second;
                    int cell = indexOf(cx, cy);
                    int t = threat[cell] >= INF ? 20 : std::min(threat[cell], 20);
                    long long score = static_cast<long long>(t) * 1000;
                    int escape = -1;
                    for (int k = 0; k < degree[cell]; ++k) {
                        int nb = neighbours[cell][k];
                        int nt = threat[nb] >= INF ? 20 : std::min(threat[nb], 20);
                        escape = std::max(escape, nt);
                    }
                    score += std::max(escape, 0) * 180;
                    score -= std::min(openDist[cell], 8) * 160;
                    score += std::min(degree[cell], 4) * 25;
                    if (degree[cell] <= 1) score -= 2500;
                    int near = 0;
                    for (const Explorer& o : others) {
                        if (std::abs(o.x - cx) + std::abs(o.y - cy) <= 2) ++near;
                    }
                    score += near * 120 * groupWeight / 2;
                    score -= spawnRiskFor(cx, cy);
                    if (score > bestScore) {
                        bestScore = score;
                        bestX = cx;
                        bestY = cy;
                    }
                }
                if ((bestX != own.x || bestY != own.y) && !expired()) {
                    action = "MOVE " + std::to_string(bestX) + " " + std::to_string(bestY);
                }
            } else if (!expired() && nearOwn == 0 && !others.empty()) {
                // Plan a danger-aware BFS route to any cell within Manhattan 2 of an explorer.
                std::fill(dist.begin(), dist.end(), INF);
                std::fill(parent.begin(), parent.end(), -1);
                typedef std::pair<int, int> Node;
                std::priority_queue<Node, std::vector<Node>, std::greater<Node>> heap;
                dist[ownIdx] = 0;
                heap.push({0, ownIdx});
                int goal = -1;
                while (!heap.empty()) {
                    if (expired()) break;
                    Node top = heap.top();
                    heap.pop();
                    int cell = top.second;
                    if (top.first != dist[cell]) continue;
                    int cx = cell % width, cy = cell / width;
                    bool grouped = false;
                    for (const Explorer& o : others) {
                        if (std::abs(o.x - cx) + std::abs(o.y - cy) <= 2) {
                            grouped = true;
                            break;
                        }
                    }
                    if (grouped && cell != ownIdx) {
                        goal = cell;
                        break;
                    }
                    for (int k = 0; k < degree[cell]; ++k) {
                        int next = neighbours[cell][k];
                        int risk = 0;
                        if (threat[next] <= 0) risk = 100000;
                        else if (threat[next] == 1) risk = 50000;
                        else if (threat[next] == 2) risk = 10000;
                        else if (threat[next] == 3) risk = 2000;
                        else if (threat[next] == 4) risk = 200;
                        int nx = next % width, ny = next / width;
                        risk += static_cast<int>(spawnRiskFor(nx, ny) / 2);
                        int cost = top.first + 1 + risk;
                        if (cost < dist[next]) {
                            dist[next] = cost;
                            parent[next] = cell;
                            heap.push({cost, next});
                        }
                    }
                }
                if (goal >= 0 && !expired()) {
                    int step = goal;
                    while (parent[step] != ownIdx && parent[step] != -1) {
                        step = parent[step];
                    }
                    if (parent[step] == ownIdx) {
                        int nx = step % width, ny = step / width;
                        action = "MOVE " + std::to_string(nx) + " " + std::to_string(ny);
                    }
                }
            }
            if (expired()) action = "WAIT";
        }
        std::cout << action << '\n' << std::flush;
    }
    return 0;
}
