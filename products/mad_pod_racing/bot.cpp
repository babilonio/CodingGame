#include <cmath>
#include <iostream>

struct Pod { int x, y, vx, vy, angle, cp; };
int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int laps, n, cx[8], cy[8];
    if (!(std::cin >> laps >> n)) return 0;
    for (int i = 0; i < n; ++i) std::cin >> cx[i] >> cy[i];
    bool boost = true;
    while (true) {
        Pod pods[4];
        for (auto &p : pods)
            if (!(std::cin >> p.x >> p.y >> p.vx >> p.vy >> p.angle >> p.cp)) return 0;
        for (int i = 0; i < 2; ++i) {
            auto [x,y,vx,vy,angle,cp] = pods[i];
            double dx = cx[cp]-x, dy = cy[cp]-y;
            int tx = cx[cp] - 3*vx, ty = cy[cp] - 3*vy;
            double error = angle == -1 ? 0 :
                std::abs(std::remainder(std::atan2(ty-y,tx-x)*180/M_PI-angle,360));
            std::cout << tx << ' ' << ty << ' ';
            if (boost && dx*dx+dy*dy >= 64000000 && error < 6) {
                std::cout << "BOOST";
                boost = false;
            } else std::cout << (error < 80 ? 100 : 0);
            std::cout << '\n';
        }
        std::cout.flush();
    }
}
