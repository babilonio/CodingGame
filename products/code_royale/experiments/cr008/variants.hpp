// Development ablations on dev.seeds only, excluded from standalone candidate.cpp.
inline strategy::Plan planVariant(const std::string& name){
    strategy::Plan c;
    if(name=="candidate") return c;
    if(name=="giant4") {c.giant=4; c.siegeHP=0;}
    else if(name=="noGiants") {c.giant=99; c.siegeHP=0;}
    else if(name=="noSiegeHP") c.siegeHP=0;
    else if(name=="noHeavyFort") c.heavyFortHP=0;
    else if(name=="hijack650") c.hijackCap=650;
    else if(name=="noSync") c.sync=0;
    else if(name=="oldSync") c.sync=2;
    else if(name=="second9") c.second=9;
    else if(name=="blindFinale") c.hpFinale=0;
    else if(name=="noFinale") c.late=0;
    else if(name=="noSimPull") c.simPull=0;
    else if(name=="noDemolish") c.demolish=0;
    else if(name=="shortMicro") c.micro=2;
    else if(name=="noRecovery") c.harvest=c.reclaim=c.reserve=0;
    else throw std::invalid_argument(name);
    return c;
}
