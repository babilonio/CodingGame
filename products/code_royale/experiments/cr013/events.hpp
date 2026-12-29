#pragma once
#include <set>

// Only the offline harness can see these referee events.
struct Events013 {
    int towers=0, other=0, demolitions=0, delay=0;
    std::set<int> fresh;

    template<class Mines, class Telemetry>
    void after(int t, int entry, int seat, const Mines& mines, const Telemetry& tel,
               int enemyDemolitions) {
        demolitions+=enemyDemolitions;
        for(const auto& b:tel.completed_builds) {
            if(b.side!=seat || b.kind==0 || !mines.count(b.site_id)) continue;
            if(b.kind==1) ++towers;
            else ++other;
        }
        if(!entry || delay) return;
        for(const auto& p:tel.accepted_purchases)
            if(p.side==seat && p.unit_type==0) fresh.insert(p.batch_id);
        for(const auto& hit:tel.batch_engagements)
            if(hit.side==seat && hit.unit_type==0 && hit.target_is_queen &&
               hit.actual_damage>0 && fresh.count(hit.batch_id)) delay=t-entry+1;
    }
};
inline Events013 events013;
