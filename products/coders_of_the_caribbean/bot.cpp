#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

struct Point { int x, y; };
struct Ship { Point center; int heading, speed; };

int distance(Point a, Point b) {
    int dx = a.x - a.y / 2 - b.x + b.y / 2;
    int dy = a.y - b.y;
    return std::max({std::abs(dx), std::abs(dy), std::abs(dx + dy)});
}

bool straightAhead(Ship ship, Point target) {
    // Two steps restore the original row parity.
    constexpr int dx[] = {2, 1, -1, -2, -1, 1};
    constexpr int dy[] = {0, -2, -2, 0, 2, 2};
    return target.x == ship.center.x + dx[ship.heading]
        && target.y == ship.center.y + dy[ship.heading];
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int count, entities;
    while (std::cin >> count >> entities) {
        std::vector<Ship> ships;
        std::vector<Point> barrels;
        while (entities--) {
            int id, a, b, c, owner;
            std::string kind;
            Point p;
            if (!(std::cin >> id >> kind >> p.x >> p.y >> a >> b >> c >> owner)) return 1;
            if (kind == "SHIP" && owner) ships.push_back({p, a, b});
            if (kind == "BARREL") barrels.push_back(p);
        }
        for (auto ship : ships) {
            Point target{};
            int best = 100;
            for (auto p : barrels) {
                int d = distance(ship.center, p);
                if (d < best) {
                    best = d;
                    target = p;
                }
            }
            if (barrels.empty()) std::cout << "WAIT";
            else if (!ship.speed && best == 2 && straightAhead(ship, target)) std::cout << "FASTER";
            else std::cout << "MOVE " << target.x << ' ' << target.y;
            std::cout << '\n';
        }
        std::cout.flush();
    }
}
