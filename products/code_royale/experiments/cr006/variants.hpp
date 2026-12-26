strategy::Plan variant(const std::string& name){
    strategy::Plan c;
    if(name=="candidate") return c;
    c.first=4; c.cover=23; c.raid=c.finale=c.replace=c.stalls=0;
    size_t i=0;
    while(i<name.size()){
        char key=name[i++];
        size_t used;
        int n=std::stoi(name.substr(i),&used);
        i+=used;
        switch(key){
        case 'j': c.siegeRate=n; break;
        case 'y': c.priority=n; break;
        case 'k': c.save=n; break;
        case 'n': c.micro=n; break;
        case 'P': c.pressure=n; break;
        case 'S': c.shots=n; break;
        case 't': c.search=n; break;
        case 'r': c.risk=n; break;
        case 'd': c.route=n; break;
        case 'q': c.raid=n; break;
        case 'e': c.finale=n; break;
        case 'b': c.replace=n; break;
        case 'w': c.stalls=n; break;
        case 'a': c.armor=n; break;
        case 'c': c.cover=n; break;
        case 'g': c.giant=n; break;
        case 'z': c.archer=n; break;
        case 'f': c.first=n; break;
        case 's': c.sync=n; break;
        case 'o': c.opening=n; break;
        case 'p': c.push=n; break;
        case 'l': c.flee=n; break;
        case 'h': c.reinforce=n; break;
        case 'm': c.emergency=n; break;
        case 'x': c.expand=n; break;
        case 'v': c.towers=n; break;
        case 'u': c.wall=n; break;
        case 'i': c.economy=n; break;
        default: throw std::invalid_argument(name);
        }
    }
    return c;
}
