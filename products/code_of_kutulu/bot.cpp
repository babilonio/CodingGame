#include <cstdlib>
#include <iostream>
#include <string>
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
    (void)sanityLossLonely;
    (void)sanityLossGroup;
    (void)wandererSpawnTime;
    (void)wandererLifeTime;
    const int DX[4] = {0, -1, 1, 0};
    const int DY[4] = {-1, 0, 0, 1};
    const int INF = 1000000000;
    auto moveAction = [](int x, int y) {
        return std::string("MOVE ") + std::to_string(x) + " " + std::to_string(y);
    };
    while (true) {
        int entityCount;
        if (!(std::cin >> entityCount)) break;
        Explorer own{-1, 0, 0, 0};
        bool hasOwn = false;
        std::vector<Explorer> others;
        std::vector<Wanderer> wanderers;
        for (int i = 0; i < entityCount; ++i) {
            std::string type;
            int id, x, y, p0, p1, p2;
            if (!(std::cin >> type >> id >> x >> y >> p0 >> p1 >> p2)) return 0;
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
        if (!hasOwn) return 0;
        bool hasWanderer = false;
        int minWanderer = INF;
        for (const Wanderer& w : wanderers) {
            int distance = std::abs(w.x - own.x) + std::abs(w.y - own.y);
            if (!hasWanderer || distance < minWanderer) {
                minWanderer = distance;
                hasWanderer = true;
            }
        }
        int threat = hasWanderer ? minWanderer : INF;
        bool flee = hasWanderer && threat <= 3;
        std::string action = "WAIT";
        if (flee) {
            int bestDistance = minWanderer;
            int bestX = own.x, bestY = own.y;
            bool moved = false;
            for (int d = 0; d < 4; ++d) {
                int nx = own.x + DX[d], ny = own.y + DY[d];
                if (nx < 0 || nx >= width || ny < 0 || ny >= height || grid[ny][nx] == '#') continue;
                int candidate = INF;
                for (const Wanderer& w : wanderers) {
                    int distance = std::abs(w.x - nx) + std::abs(w.y - ny);
                    if (distance < candidate) candidate = distance;
                }
                if (candidate > bestDistance) {
                    bestDistance = candidate;
                    bestX = nx;
                    bestY = ny;
                    moved = true;
                }
            }
            if (moved) {
                action = moveAction(bestX, bestY);
            }
        } else {
            bool grouped = false;
            for (const Explorer& o : others) {
                if (std::abs(o.x - own.x) + std::abs(o.y - own.y) <= 2) {
                    grouped = true;
                    break;
                }
            }
            if (!grouped && !others.empty()) {
                const Explorer* target = nullptr;
                int bestManhattan = INF;
                for (const Explorer& o : others) {
                    int distance = std::abs(o.x - own.x) + std::abs(o.y - own.y);
                    if (distance < bestManhattan) {
                        bestManhattan = distance;
                        target = &o;
                    }
                }
                int bestDistance = bestManhattan;
                int bestX = -1, bestY = -1;
                for (int d = 0; d < 4; ++d) {
                    int nx = own.x + DX[d], ny = own.y + DY[d];
                    if (nx < 0 || nx >= width || ny < 0 || ny >= height || grid[ny][nx] == '#') continue;
                    int distance = std::abs(target->x - nx) + std::abs(target->y - ny);
                    if (distance < bestDistance) {
                        bestDistance = distance;
                        bestX = nx;
                        bestY = ny;
                    }
                }
                if (bestX >= 0) {
                    action = moveAction(bestX, bestY);
                }
            }
        }
        std::cout << action << '\n' << std::flush;
    }
    return 0;
}
