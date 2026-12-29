// Feed only the player's public observations to the standalone bot.
#include "../cr011/w0/physics/sim_adapter.hpp"
#include "../cr011/w0/contracts/public_view.hpp"
#include <iomanip>
#include <iostream>

int main() {
    using namespace std;
    int64_t seed;
    int seat, turns;
    if (!(cin >> seed >> seat >> turns)) return 1;
    cin.ignore(1000, '\n');
    cr011::physics::Game game(seed, cr011::physics::Profile::Gold);
    cout << setprecision(17);
    for (int t = 1; t <= turns; ++t) {
        if (game.done()) return 2;
        auto view = cr011::observe_public_view(game, seat);
        if (t == 1) {
            cout << view.sites.size() << '\n';
            for (auto& s : view.sites)
                cout << s.id << ' ' << s.x << ' ' << s.y << ' ' << s.r << '\n';
        }
        cout << '\n' << view.gold << ' ' << view.touched << '\n';
        for (auto& s : view.sites)
            cout << s.id << ' ' << s.gold << ' ' << s.cap << ' ' << s.kind << ' '
                 << s.side << ' ' << s.value << ' ' << s.sub << '\n';
        cout << view.units.size() << '\n';
        for (auto& u : view.units)
            cout << u.x << ' ' << u.y << ' ' << u.side << ' ' << u.type << ' ' << u.hp << '\n';
        if (t == turns) break;
        array<cr011::physics::Order, 2> orders;
        for (auto& o : orders)
            if (!getline(cin, o.action) || !getline(cin, o.train)) return 3;
        game.step(orders);
    }
}
