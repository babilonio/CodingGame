#include <iostream>
#include <string>
#include <vector>

static int height_at(const std::vector<std::string>& grid, int x, int y) {
    const int size = static_cast<int>(grid.size());
    if (x < 0 || y < 0 || x >= size || y >= size || grid[y][x] == '.') return -1;
    return grid[y][x] - '0';
}

static void delta(const std::string& dir, int& dx, int& dy) {
    dx = dy = 0;
    if (dir.find('E') != std::string::npos) dx = 1;
    else if (dir.find('W') != std::string::npos) dx = -1;
    if (dir.find('S') != std::string::npos) dy = 1;
    else if (dir.find('N') != std::string::npos) dy = -1;
}

static int score_action(const std::string& action, const std::vector<std::string>& grid,
                        const std::vector<std::pair<int, int>>& mine) {
    const auto sp1 = action.find(' ');
    const auto sp2 = action.find(' ', sp1 + 1);
    const auto sp3 = action.find(' ', sp2 + 1);
    const std::string kind = action.substr(0, sp1);
    const int index = std::stoi(action.substr(sp1 + 1, sp2 - sp1 - 1));
    const std::string move = action.substr(sp2 + 1, sp3 - sp2 - 1);
    const std::string place = action.substr(sp3 + 1);
    int dx = 0, dy = 0, px = 0, py = 0;
    delta(move, dx, dy);
    const int x = mine[index].first, y = mine[index].second;
    if (kind == "MOVE&BUILD") {
        const int tx = x + dx, ty = y + dy;
        delta(place, px, py);
        const int dest = height_at(grid, tx, ty);
        const int built = height_at(grid, tx + px, ty + py);
        int value = dest * 20 + (dest > height_at(grid, x, y) ? 8 : 0);
        if (dest == 3) value += 1000;  // SCORE_BONUS
        if (built == 2) value += 3;
        return value;
    }
    const int dest = height_at(grid, x + dx, y + dy);
    return 12 + dest;
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    int size = 0, units = 0;
    if (!(std::cin >> size >> units)) return 0;
    while (true) {
        std::vector<std::string> grid(size);
        for (int i = 0; i < size; ++i) {
            if (!(std::cin >> grid[i])) return 0;
        }
        std::vector<std::pair<int, int>> mine(units);
        for (int i = 0; i < units; ++i) {
            if (!(std::cin >> mine[i].first >> mine[i].second)) return 0;
        }
        for (int i = 0; i < units; ++i) {
            int x = 0, y = 0;
            if (!(std::cin >> x >> y)) return 0;
        }
        int count = 0;
        if (!(std::cin >> count)) return 0;
        std::string rest;
        std::getline(std::cin, rest);
        std::vector<std::string> legal(count);
        for (int i = 0; i < count; ++i) {
            if (!std::getline(std::cin, legal[i])) return 0;
        }
        std::string best = "ACCEPT-DEFEAT";
        int best_score = -1;
        for (const auto& action : legal) {
            const int value = score_action(action, grid, mine);
            if (value > best_score) {  // GREEDY_CMP
                best_score = value;
                best = action;
            }
        }
        std::cout << best << '\n';  // ACTION_LINE
        std::cout.flush();
    }
}
