// Differential test against the pinned referee, using post-command speeds.
#define main bot_main
#include "candidate.cpp"
#undef main

int main() {
    init();
    int n, turns = 0;
    while (cin >> n) {
        if (n < 2 || n > 6) return 1;
        Fleet f{};
        Orders orders{};
        for (int i = 0; i < n; ++i) {
            int x, y, d, v, target;
            if (!(cin >> x >> y >> d >> v >> target)) return 2;
            f[i] = {at(x, y), d, v};
            orders[i] = d == target ? COAST : (d + 1) % 6 == target ? LEFT : RIGHT;
        }
        resolve(f, n, orders, [&](const Fleet &stage, int step) {
            for (int i = 0; i < n; ++i) {
                int x, y, d, v;
                if (!(cin >> x >> y >> d >> v) || stage[i].p != at(x, y) ||
                    stage[i].dir != d || stage[i].speed != v) {
                    cerr << "Motion mismatch at sample " << turns << " stage " << step << '\n';
                    exit(3);
                }
            }
        });
        ++turns;
    }
    cout << turns << '\n';
}
