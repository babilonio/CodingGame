#include "events.hpp"
#define CR011_CANDIDATE_HEADER "adapter013.hpp"
#define main cr011_arena_entry
#include "runner013.hpp"
#undef main

int main(int argc, char** argv) {
    if (argc != 5) return 2;
    const auto seeds = read_seeds("../cr011/w0/contracts/dev.seeds");
    const auto profiles = parse_profiles(argv[1]);
    const int shard = std::stoi(argv[2]), count = std::stoi(argv[3]);
    if (count < 1 || shard < 0 || shard >= count) return 2;
    const bool focus = std::string(argv[4]) == "focus";
    std::cout << "mine_tower,mine_other,demolitions,fresh_delay,raid_turn,raid_lead,observed12,loss12,income12,damage_delay," << kCsvHeader;
    for (size_t i = shard; i < seeds.size(); i += count) {
        for (int seat : {0, 1}) {
            auto play = [&](const OpponentSpec& sp, bool direct) {
                const std::string id = sp.id;
                const bool primary = id == "economic_double_punch" || id == "compact_fortress_boss"
                                    || id == "ctrl_cr008" || id == "ctrl_cr010";
                if (primary != focus) return;
                for (auto profile : profiles) {
                    events013 = {};
                    auto row = run_game(layout_id_for(i, seeds.size()), seeds[i], seat,
                                        "external", sp, direct, profile);
                    if (raid.turn) {
                        if (!raid.firstDamage && row.opp_score < raid.enemy)
                            raid.firstDamage = row.turns + 1 - raid.turn;
                        // If play stops early, there is no further income.
                        if (!raid.observed) raid.loss = raid.own - row.own_score;
                    }
                    std::cout << events013.towers << ',' << events013.other << ','
                              << events013.demolitions << ',' << events013.delay << ','
                              << raid.turn << ',' << raid.lead << ',' << raid.observed << ','
                              << raid.loss << ',' << raid.income << ',' << raid.firstDamage << ',';
                    write_row(std::cout, row);
                }
            };
            for (const auto& sp : kPanelSpecs) play(sp, false);
            for (const auto& sp : kH2HSpecs) play(sp, true);
        }
    }
}
