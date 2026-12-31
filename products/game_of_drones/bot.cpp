#include <climits>
#include <iostream>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int P = 0, ID = 0, D = 0, Z = 0;
    if (!(std::cin >> P >> ID >> D >> Z)) return 0;
    int zx[8] = {}, zy[8] = {};
    for (int i = 0; i < Z; ++i) {
        std::cin >> zx[i] >> zy[i];
    }
    long long pos[4 * 12][2] = {};
    while (true) {
        for (int i = 0; i < Z; ++i) {
            int owner = 0;
            if (!(std::cin >> owner)) return 0;
        }
        for (int p = 0; p < P; ++p) {
            for (int d = 0; d < D; ++d) {
                if (!(std::cin >> pos[p * D + d][0] >> pos[p * D + d][1])) return 0;
            }
        }
        for (int i = 0; i < D; ++i) {
            long long px = pos[ID * D + i][0], py = pos[ID * D + i][1];
            long long best = LLONG_MAX;
            int bx = zx[0], by = zy[0];
            for (int z = 0; z < Z; ++z) {
                long long dx = px - zx[z], dy = py - zy[z];
                long long d2 = dx * dx + dy * dy;
                if (d2 < best) {
                    best = d2;
                    bx = zx[z];
                    by = zy[z];
                }
            }
            std::cout << bx << " " << by << '\n';
        }
        std::cout.flush();
    }
}
