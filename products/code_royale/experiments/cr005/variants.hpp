#pragma once
namespace strategy {
// Development alternatives. A compact sequence of parameter overrides
// after @ is evaluated relative to the selected standalone policy.
Plan variant(const string &name) {
    Plan c;
    if (name=="candidate") return c;
    if (name[0]=='@') {
        size_t pos=1;
        while (pos<name.size()) {
            char code=name[pos++];
            size_t len;
            int value=stoi(name.substr(pos),&len);
            pos+=len;
            switch(code) {
            case 'd': c.depth=value; break;
            case 'o': c.opening=value; break;
            case 'f': c.first=value; break;
            case 'e': c.economy=value; break;
            case 'a': c.armor=value; break;
            case 't': c.towers=value; break;
            case 'g': c.giant=value; break;
            case 's': c.sync=value; break;
            case 'b': c.forward=value; break;
            case 'p': c.protect=value; break;
            case 'z': c.archer=value; break;
            case 'l': c.flee=value; break;
            case 'm': c.emergency=value; break;
            case 'x': c.expand=value; break;
            case 'c': c.cover=value; break;
            case 'u': c.rush=value; break;
            case 'r': c.recover=value; break;
            case 'w': c.wall=value; break;
            case 'i': c.start=value; break;
            case 'j': c.safe=value; break;
            case 'v': c.push=value; break;
            case 'y': c.save=value; break;
            case 'n': c.fallback=value; break;
            case 'h': c.reinforce=value; break;
            default: throw invalid_argument(name);
            }
        }
    }
    else throw invalid_argument(name);
    return c;
}
}
