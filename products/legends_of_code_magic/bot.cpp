#include <algorithm>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

struct Card {
    int id, loc, cost, attack, defense, type;
    std::string keys;
    int score() const { return 3 * attack + 2 * defense - 4 * cost; }
};

std::string decide(int mana, std::vector<Card> cards) {
    if (!mana) {
        int best = 0;
        for (int i = 1; i < 3; ++i)
            if (cards[i].score() > cards[best].score()) best = i;
        return "PICK " + std::to_string(best);
    }
    std::string out;
    int space = 6;
    for (const Card& c : cards) {
        if (c.loc != 1) continue;
        --space;
        int target = -1;
        bool guarded = std::any_of(cards.begin(), cards.end(), [](const Card& e) {
            return e.loc == -1 && e.keys[3] == 'G';
        });
        if (guarded) continue;
        for (Card& e : cards) {
            if (e.loc == -1 && e.keys[5] != 'W' && e.defense <= c.attack && e.attack < c.defense) {
                target = e.id;
                e.loc = -2;
                break;
            }
        }
        out += "ATTACK " + std::to_string(c.id) + " " + std::to_string(target) + ";";
    }
    std::stable_sort(cards.begin(), cards.end(), [](Card a, Card b) { return a.cost > b.cost; });
    for (const Card& c : cards) {
        if (c.loc == 0 && !c.type && c.cost <= mana && space) {
            out += "SUMMON " + std::to_string(c.id) + ";";
            mana -= c.cost;
            --space;
        }
    }
    if (out.empty()) return "PASS";
    out.pop_back();
    return out;
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::string line;
    while (std::getline(std::cin, line)) {
        int hp, mana, hand, n;
        std::istringstream(line) >> hp >> mana;
        std::getline(std::cin, line);
        std::getline(std::cin, line);
        std::istringstream(line) >> hand >> n;
        while (n-- > 0) std::getline(std::cin, line);
        std::getline(std::cin, line);
        std::istringstream(line) >> n;
        std::vector<Card> cards(n);
        for (Card& c : cards) {
            int number;
            std::getline(std::cin, line);
            std::istringstream(line) >> number >> c.id >> c.loc >> c.type >> c.cost >> c.attack >> c.defense >> c.keys;
        }
        std::cout << decide(mana, cards) << '\n';
        std::cout.flush();
    }
}
