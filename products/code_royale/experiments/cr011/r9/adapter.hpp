#pragma once
#include "../w0/contracts/public_view.hpp"
#include <memory>
#define CR011_OFFLINE
#include "candidate.cpp"
#undef CR011_OFFLINE

class CrownAdapter final : public cr011::IPolicy {
    crown::Player bot;
public:
    cr011::Decision play(const cr011::PublicView& view) override {
        crown::World w;
        w.cash=view.gold;
        w.touch=view.touched;
        w.sites.resize(view.sites.size());
        for(auto& s:view.sites)
            w.sites.at(s.id)={{s.x,s.y},s.id,s.r,s.gold,s.cap,s.kind,s.side,s.value,s.sub};
        for(auto& u:view.units) w.units.push_back({{u.x,u.y},u.side,u.type,u.hp});
        auto o=bot.play(w);
        cr011::Decision d;
        if(!cr011::parse_queen_action(o.action,d.queen) || !cr011::parse_train_action(o.train,d.train))
            throw std::runtime_error("invalid candidate protocol");
        if(o.site>=0) {
            d.queen.site=o.site;
            d.queen.building=o.job==crown::Siege ? cr011::BuildKind::BarracksGiant : static_cast<cr011::BuildKind>(o.job);
        }
        return d;
    }
};
inline std::unique_ptr<cr011::IPolicy> cr011_make_external_candidate() {
    return std::make_unique<CrownAdapter>();
}
