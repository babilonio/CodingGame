#pragma once
#include "../cr011/w0/contracts/public_view.hpp"
#include <memory>

#define CR011_OFFLINE
#define CR014_TRACE
#define CR014_BUDGET_US 100000000
#ifdef CR012_REFERENCE
#include "../cr011/r11/candidate.cpp"
#else
#include "candidate.cpp"
#endif
#undef CR011_OFFLINE

// Public observations only. These diagnostics are never input to the policy.
struct Raid {
    int turn = 0, lead = 0, own = 0, enemy = 0;
    int loss = 0, income = 0, observed = 0, firstDamage = 0;
    void observe(int t, const crown::World& w) {
        if (t <= 25) return;
        crown::Unit me{}, foe{};
        for (auto& u : w.units) if (u.type == -1) (u.owner ? foe : me) = u;
        if (!turn) {
            for (auto& u : w.units) {
                if (u.owner == 1 && u.type == 0 && (u.p-me.p).sq() < 430*430) {
                    turn = t;
                    own = me.hp;
                    enemy = foe.hp;
                    lead = own - enemy;
                    break;
                }
            }
        }
        if (!turn) return;
        if (!firstDamage && foe.hp < enemy) firstDamage = t - turn;
        if (t == turn + 12) {
            observed = 1;
            loss = own - me.hp;
            for (auto& s : w.sites) if (!s.owner && !s.kind) income += s.hp;
        }
    }
};
inline Raid raid;

class PlannerAdapter final : public cr011::IPolicy {
    crown::Player player;
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        crown::World w;
        w.cash = view.gold;
        w.touch = view.touched;
        w.sites.resize(view.sites.size());
        for (auto& s : view.sites)
            w.sites.at(s.id) = {{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.value,s.sub};
        for (auto& u : view.units) w.units.push_back({{u.x,u.y},u.side,u.type,u.hp});
        raid.observe(view.turn, w);
        auto o = player.play(w);
        if(crown::completedDepth!=-1 && crown::completedDepth!=std::min(8,251-view.turn))
            throw std::runtime_error("incomplete offline raid search");
        cr011::Decision d;
        if (!cr011::parse_queen_action(o.action, d.queen) || !cr011::parse_train_action(o.train, d.train))
            throw std::runtime_error("invalid planner protocol");
        if (o.site >= 0) {
            d.queen.site = o.site;
            d.queen.building = o.job == crown::Siege ? cr011::BuildKind::BarracksGiant
                                                     : static_cast<cr011::BuildKind>(o.job);
        }
        return d;
    }
};
inline std::unique_ptr<cr011::IPolicy> cr011_make_external_candidate() {
    raid = {};
    return std::make_unique<PlannerAdapter>();
}
