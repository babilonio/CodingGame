// Development ablations, excluded from the standalone bot.
strategy::Plan variant(const std::string& name){
    strategy::Plan c;
    if(name=="candidate")return c;
    if(name=="short")c.micro=2;
    else if(name=="noRecovery")c.harvest=c.reclaim=c.reserve=0;
    else if(name=="noCoverBonus")c.safe=0;
    else if(name=="earlyAlways")c.first=3;
    else if(name=="lateAlways")c.low=c.urgent=0;
    else if(name=="noFinale")c.late=0;
    else if(name=="moreGiants")c.giant=3;
    else if(name=="noGiants")c.giant=99;
    else if(name=="noRush")c.urgent=0;
    else throw std::invalid_argument(name);
    return c;
}
