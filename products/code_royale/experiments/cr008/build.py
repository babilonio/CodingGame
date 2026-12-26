"""Compile the offline benchmark without altering control sources."""
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = HERE / ".work"
CXX = ["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wpedantic"]


def wrapper(name):
    source = (HERE.parents[1] / "releases" / f"{name}.cpp").read_text()
    head, main = source.split("int main() {")
    logic = main[main.index("        if (mem.turn == 0) {"):main.rindex("    }")]
    logic = logic.replace("cout << queenAction", "out << queenAction")
    return f"""
namespace control{name} {{
{head}
struct Player {{
    Memory mem;
    royale::Order play(const royale::Game& g,int p){{
        vector<Site> sites;
        vector<Unit> units;
        int touched=g.touched(p), gold=g.gold[p], queenHP=g.q[p].hp;
        Point queen{{}},enemy{{}};
        g.observe(p,[&](auto s){{
            sites.push_back({{{{int(s.x),int(s.y)}},s.r,s.id,s.gold,s.cap,s.kind,s.side,s.a,s.b}});
        }},[&](auto u){{
            units.push_back({{{{int(u.x),int(u.y)}},u.side,u.type,u.hp}});
            if(u.type==-1) (u.side?enemy:queen)=units.back();
        }});
        stringstream out;
{logic}
        royale::Order order;
        getline(out,order.action);getline(out,order.train);
        return order;
    }}
}};
}}
"""


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(["sha256sum", "-c", HERE / "controls.sha256"], cwd=ROOT, check=True)
    (OUT / "controls.hpp").write_text(wrapper("42051591") + wrapper("42109100"))
    has_cand = (HERE / "candidate.cpp").exists()
    for name in ("mechanics", "replay", "arena", "candidate"):
        if name == "candidate" and not has_cand:
            continue
        flags = [] if has_cand else ["-DQUALIFY"]
        subprocess.run([*CXX, *flags, "-I", OUT, HERE / f"{name}.cpp", "-o", OUT / name], check=True)
    subprocess.run([OUT / "mechanics"], check=True)
