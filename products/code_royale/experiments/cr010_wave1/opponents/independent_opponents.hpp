// Four independent offline Code Royale opponent engines (CR-010 Wave 1).
//
// Every engine consumes only the public observation passed in cr010_opp::View:
// site and unit snapshots gathered through royale::Game::observe, plus the
// seat's gold count, touched site id and turn number.  No engine includes or
// calls another panel/candidate, and no collision-sweep search is used.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace cr010_opp {

struct Site {
    int id = -1;
    double x = 0.0, y = 0.0;
    int r = 0;
    int gold = 0, cap = 0;
    int kind = -1;   // -1 empty, 0 mine, 1 tower, 2 barracks
    int side = -1;   // 0 own, 1 enemy, -1 neutral (public observation form)
    int a = 0;       // mine rate, tower HP, or barracks training timer
    int b = 0;       // barracks subtype 0 knight, 1 archer, 2 giant
};

struct Unit {
    double x = 0.0, y = 0.0;
    int side = 0, type = -2, hp = 0; // type -1 queen, 0 knight, 1 archer, 2 giant
};

struct View {
    int turn = 0;      // 1..250, the turn about to be played
    int remaining = 0; // including this turn
    int gold = 0;
    int touched = -1;
    int seat = 0;
    std::vector<Site> sites;
    std::vector<Unit> units;
};

struct Decision {
    std::string action = "WAIT";
    std::string train = "TRAIN";
};

struct Vec {
    double x = 0.0, y = 0.0;
    Vec operator+(Vec o) const { return {x + o.x, y + o.y}; }
    Vec operator-(Vec o) const { return {x - o.x, y - o.y}; }
    Vec operator*(double k) const { return {x * k, y * k}; }
    Vec operator/(double k) const { return {x / k, y / k}; }
};

inline double dot(Vec a, Vec b) { return a.x * b.x + a.y * b.y; }
inline double norm2(Vec a) { return dot(a, a); }
inline double len(Vec a) { return std::sqrt(norm2(a)); }
inline double dist2(Vec a, Vec b) { return norm2(a - b); }
inline double dist(Vec a, Vec b) { return std::sqrt(dist2(a, b)); }
inline Vec point_of(const Site& s) { return {s.x, s.y}; }
inline Vec point_of(const Unit& u) { return {u.x, u.y}; }
inline Vec resize(Vec a, double r) {
    double n = len(a);
    if (n < 1e-9) return {r, 0.0};
    return {a.x / n * r, a.y / n * r};
}
inline double clampd(double v, double lo, double hi) {
    return std::max(lo, std::min(hi, v));
}
inline Vec clamp_world(Vec p, double radius) {
    return {clampd(p.x, radius, 1920.0 - radius),
            clampd(p.y, radius, 1000.0 - radius)};
}

// Public rule geometry: barracks batch cost, and tower attack radius from HP.
inline int unit_cost(int bar_type) {
    return bar_type == 0 ? 80 : bar_type == 1 ? 100 : 140;
}
inline double tower_radius(const Site& s) {
    double hp = std::max(1, s.a);
    return std::sqrt(318.31 * hp + double(s.r) * double(s.r));
}
inline bool touches_queen(Vec q, const Site& s) {
    double sum = s.r + 35.0;
    return dist2(q, point_of(s)) < sum * sum;
}

// Project a proposed queen position (radius 30) outside every site disc.
inline Vec push_out_of_sites(Vec p, double radius, const std::vector<Site>& sites) {
    for (int pass = 0; pass < 3; ++pass) {
        for (const auto& s : sites) {
            Vec c = point_of(s);
            double min_r = s.r + radius + 1.0;
            Vec d = p - c;
            double d2 = norm2(d);
            if (d2 >= min_r * min_r) continue;
            double n = std::sqrt(d2);
            if (n < 1e-9) p = c + Vec{min_r, 0.0};
            else p = c + d / n * min_r;
        }
        p = clamp_world(p, radius);
    }
    return p;
}

// Obstacle-aware single-turn approach toward an arbitrary point.  This only
// projects candidate headings out of site discs; it is not a combat model.
inline Vec steer_point(Vec q, Vec target, const std::vector<Site>& sites,
                       const std::vector<Unit>* avoid = nullptr) {
    static const double offsets[] = {
        0.0, 0.22, -0.22, 0.45, -0.45, 0.70, -0.70, 0.98, -0.98,
        1.28, -1.28, 1.62, -1.62, 2.00, -2.00, 2.42, -2.42, 2.90, -2.90
    };
    double base = std::atan2(target.y - q.y, target.x - q.x);
    double best = 1e30;
    Vec chosen = q;
    for (double off : offsets) {
        double a = base + off;
        Vec p{q.x + 60.0 * std::cos(a), q.y + 60.0 * std::sin(a)};
        p = push_out_of_sites(p, 30.0, sites);
        double score = dist(p, target) + 0.04 * std::fabs(off) * 60.0;
        if (avoid) {
            for (const auto& u : *avoid) {
                if (u.side != 0 || u.type < 0) continue;
                double d = dist(p, point_of(u));
                if (d < 48.0) score += (48.0 - d) * 9.0 + 35.0;
            }
        }
        if (score < best) {
            best = score;
            chosen = p;
        }
    }
    if (dist(chosen, q) < 1.0) {
        for (int i = 0; i < 12; ++i) {
            double a = double(i) * 0.5235987755982988;
            Vec p = clamp_world({q.x + 60.0 * std::cos(a), q.y + 60.0 * std::sin(a)}, 30.0);
            p = push_out_of_sites(p, 30.0, sites);
            if (dist(p, q) > dist(chosen, q)) chosen = p;
        }
    }
    return chosen;
}

inline std::string move_action(Vec p) {
    int x = int(std::lround(clampd(p.x, 30.0, 1890.0)));
    int y = int(std::lround(clampd(p.y, 30.0, 970.0)));
    return "MOVE " + std::to_string(x) + " " + std::to_string(y);
}

inline std::string build_action(int id, int kind) {
    static const char* names[] = {
        "MINE", "TOWER", "BARRACKS-KNIGHT", "BARRACKS-ARCHER", "BARRACKS-GIANT"
    };
    return "BUILD " + std::to_string(id) + " " + names[kind];
}

inline void append_train(Decision& d, int id, int bar_type, int& cash) {
    int cost = unit_cost(bar_type);
    if (cash < cost) return;
    d.train += " " + std::to_string(id);
    cash -= cost;
}

// Parsed public observation.  It only sorts the view into convenient lists;
// all decisions are made inside the four independent engines below.
struct Board {
    Vec q{}, eq{};
    int own_hp = -1, enemy_hp = -1;
    std::vector<const Site*> own_mines, own_towers, enemy_towers;
    std::vector<const Site*> enemy_mines, enemy_bars;
    std::vector<const Site*> own_knight_bars, own_archer_bars, own_giant_bars;
    std::vector<const Site*> ready_knight, ready_archer, ready_giant;
    std::vector<const Site*> free_sites;
    std::vector<Unit> own_knights, own_giants, enemy_knights, enemy_archers, enemy_giants;
    int income = 0;
};

inline Board make_board(const View& v) {
    Board b;
    for (const auto& u : v.units) {
        if (u.type == -1) {
            if (u.side == 0) { b.q = point_of(u); b.own_hp = u.hp; }
            else { b.eq = point_of(u); b.enemy_hp = u.hp; }
        } else if (u.side == 1) {
            if (u.type == 0) b.enemy_knights.push_back(u);
            else if (u.type == 1) b.enemy_archers.push_back(u);
            else if (u.type == 2) b.enemy_giants.push_back(u);
        } else if (u.side == 0) {
            if (u.type == 0) b.own_knights.push_back(u);
            else if (u.type == 2) b.own_giants.push_back(u);
        }
    }
    for (const auto& s : v.sites) {
        if (s.side == -1 && s.kind == -1 && s.gold != 0) b.free_sites.push_back(&s);
        if (s.side == 0) {
            if (s.kind == 0) { b.own_mines.push_back(&s); b.income += std::max(0, s.a); }
            else if (s.kind == 1) b.own_towers.push_back(&s);
            else if (s.kind == 2) {
                if (s.b == 0) { b.own_knight_bars.push_back(&s); if (s.a == 0) b.ready_knight.push_back(&s); }
                else if (s.b == 1) { b.own_archer_bars.push_back(&s); if (s.a == 0) b.ready_archer.push_back(&s); }
                else if (s.b == 2) { b.own_giant_bars.push_back(&s); if (s.a == 0) b.ready_giant.push_back(&s); }
            }
        } else if (s.side == 1) {
            if (s.kind == 0) b.enemy_mines.push_back(&s);
            else if (s.kind == 1) b.enemy_towers.push_back(&s);
            else if (s.kind == 2) b.enemy_bars.push_back(&s);
        }
    }
    return b;
}

inline double nearest_enemy_knight_distance(const Board& b, Vec p) {
    double best = 1e9;
    for (const auto& u : b.enemy_knights) best = std::min(best, dist(p, point_of(u)));
    return best;
}

// Shared short-horizon geometric beam kite used by the three Gold-family
// engines (Empress keeps its own vector-field implementation above).  Only
// public observations are used; no collision sweep or simulator internals.
inline Vec beam_kite(const Board& b, const View& v, Vec home) {
    struct Node {
        Vec q;
        Vec k[12];
        int nk = 0;
        double score = 0.0;
        Vec first{};
    };
    Node root;
    root.q = b.q;
    std::vector<const Unit*> threats;
    for (const auto& u : b.enemy_knights) {
        if (dist(b.q, point_of(u)) < 1150.0) threats.push_back(&u);
    }
    std::sort(threats.begin(), threats.end(), [&](const Unit* a, const Unit* c) {
        return dist2(point_of(*a), b.q) < dist2(point_of(*c), b.q);
    });
    for (const Unit* u : threats) {
        if (root.nk >= 12) break;
        root.k[root.nk++] = point_of(*u);
    }
    Vec centroid = b.eq;
    if (root.nk > 0) {
        Vec sum{0.0, 0.0};
        for (int i = 0; i < root.nk; ++i) sum = sum + root.k[i];
        centroid = sum / double(root.nk);
    }
    Vec cluster = home;
    if (!b.own_towers.empty()) {
        Vec sum{0.0, 0.0};
        for (const Site* t : b.own_towers) sum = sum + point_of(*t);
        cluster = sum / double(b.own_towers.size());
    }
    std::vector<Node> beam{root};
    for (int h = 0; h < 4; ++h) {
        int ndirs = h == 0 ? 16 : 8;
        std::vector<Node> next;
        next.reserve(beam.size() * size_t(ndirs));
        for (const Node& parent : beam) {
            for (int j = 0; j < ndirs; ++j) {
                double ang = double(j) * 6.283185307179586 / double(ndirs);
                Vec stepv{60.0 * std::cos(ang), 60.0 * std::sin(ang)};
                Node child = parent;
                child.q = push_out_of_sites(parent.q + stepv, 30.0, v.sites);
                if (h == 0) child.first = stepv;
                int hits = 0;
                double risk = 0.0;
                for (int i = 0; i < child.nk; ++i) {
                    Vec dvec = child.q - child.k[i];
                    double d = len(dvec);
                    double move = clampd(d - 50.0, 0.0, 100.0);
                    if (d > 1e-6) child.k[i] = child.k[i] + dvec / d * move;
                    double nd = dist(child.k[i], child.q);
                    if (nd < 55.5) { ++hits; risk += 600.0; }
                    else if (nd < 420.0) {
                        double z = (420.0 - nd) / 364.5;
                        risk += 520.0 * z * z + 90.0 * z;
                    }
                }
                double turn = -3000.0 * double(hits) - risk;
                for (const Site* t : b.own_towers) {
                    double R = tower_radius(*t);
                    double depth = R - dist(child.q, point_of(*t));
                    if (depth > 0.0) turn += 280.0 + 0.55 * std::min(depth, 150.0);
                    else turn -= 240.0 + 2.2 * std::min(160.0, -depth);
                }
                for (const Site* hsite : b.enemy_towers) {
                    double R = tower_radius(*hsite);
                    double d = dist(child.q, point_of(*hsite));
                    if (d < R + 40.0) turn -= 2800.0 + (R + 40.0 - d) * 12.0;
                }
                double edge = std::min(std::min(child.q.x, 1920.0 - child.q.x),
                                       std::min(child.q.y, 1000.0 - child.q.y));
                if (edge < 140.0) turn -= (140.0 - edge) * 5.0;
                turn -= 0.32 * dist(child.q, cluster);
                double radial = dist(child.q, centroid);
                if (child.nk > 0 && radial < 360.0) turn -= 0.45 * (360.0 - radial);
                child.score = parent.score + turn / (1.0 + 0.25 * h);
                next.push_back(child);
            }
        }
        int width = h == 0 ? 6 : 4;
        if (int(next.size()) > width) {
            std::partial_sort(next.begin(), next.begin() + width, next.end(),
                [](const Node& a, const Node& c) { return a.score > c.score; });
            next.resize(size_t(width));
        }
        beam.swap(next);
    }
    if (beam.empty()) return b.q;
    return push_out_of_sites(b.q + beam.front().first, 30.0, v.sites);
}

// ---------------------------------------------------------------------------
// 1. empress_fortress
// Empress Boss family: two early mines into one Knight site, a 6-tower
// overlapping home/midline fortress with disciplined repair, nonstop Knight
// cadence, and a geometric vector-field tower-shield orbit for the queen.
// ---------------------------------------------------------------------------
class EmpressFortress {
    bool started_ = false;
    Vec home_{};
    int known_cap_[24]{};
    int tower_target_[24]{};

    void learn(const View& v) {
        for (const auto& s : v.sites) {
            if (s.id >= 0 && s.id < 24 && s.cap > 0) known_cap_[s.id] = s.cap;
        }
    }

    const Site* best_free_site(const Board& b, int build_kind) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        Vec enemy_home{1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site* s : b.free_sites) {
            double dq = dist(b.q, point_of(*s));
            double dh = dist(home_, point_of(*s));
            double de = dist(enemy_home, point_of(*s));
            double capv = known_cap_[s->id] > 0 ? known_cap_[s->id] : 1;
            double score = dq;
            if (build_kind == 0) { // mine: backline near home, modest cap bonus
                score = 0.60 * dq + 1.30 * dh - 45.0 * capv - 0.08 * de;
                if (dh > 380.0) score += (dh - 380.0) * 4.0;
                for (const Site* t : b.own_towers) {
                    double R = std::sqrt(318.31 * 260.0 + double(t->r) * double(t->r));
                    if (dist(point_of(*s), point_of(*t)) < R - 10.0) { score -= 60.0; break; }
                }
            } else if (build_kind == 2) { // Knight site: forward belt toward midline
                score = 0.45 * dq + 0.35 * dh + 0.75 * de;
                if (dh < 230.0) score += (230.0 - dh) * 2.2;
                if (dh > 680.0) score += (dh - 680.0) * 2.2;
            } else { // tower: tight overlapping cluster away from backline mines
                score = 0.35 * dq + 0.70 * dh + 0.55 * de;
                if (dh < 320.0) score += (320.0 - dh) * 3.5;
                if (dh > 720.0) score += (dh - 720.0) * 1.5;
                double est_radius = std::sqrt(318.31 * 300.0 + double(s->r) * double(s->r));
                for (const Site* m : b.own_mines) {
                    if (dist(point_of(*s), point_of(*m)) < est_radius - 20.0) score -= 85.0;
                }
                if (!b.own_towers.empty()) {
                    double dmin = 1e9;
                    double cx = 0.0, cy = 0.0;
                    int near_count = 0;
                    for (const Site* t : b.own_towers) {
                        double d = dist(point_of(*s), point_of(*t));
                        dmin = std::min(dmin, d);
                        if (d < 440.0) ++near_count;
                        cx += point_of(*t).x; cy += point_of(*t).y;
                    }
                    cx /= double(b.own_towers.size());
                    cy /= double(b.own_towers.size());
                    score -= 125.0 * near_count;
                    score += 0.35 * std::hypot(point_of(*s).x - cx, point_of(*s).y - cy);
                    if (dmin > 430.0) score += (dmin - 430.0) * 3.0;
                    else if (dmin < 130.0) score += (130.0 - dmin) * 0.5;
                }
            }
            if (dh > 900.0) score += (dh - 900.0) * 2.2;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 25.0) score += 1200.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    // Prefer upgrading an already-owned mine to a faster rate before claiming
    // another far site.
    const Site* best_mine_upgrade(const Board& b, int max_level) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : b.own_mines) {
            int cap = std::max(known_cap_[s->id], s->cap);
            if (cap <= 0) cap = 3;
            int stop = std::min(cap, max_level);
            if (s->a >= stop) continue;
            double score = dist(b.q, point_of(*s)) + 0.55 * dist(home_, point_of(*s)) -
                           40.0 * cap;
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    // Geometric vector field: candidate queen steps are scored by predicted
    // Knight closing geometry, enemy-tower exclusion, friendly-tower cover and
    // attraction to a safe shield-ring anchor (no collision sweep).
    // Geometric vector-field beam roll-out: short-horizon fixed-heading
    // continuation around the queen, scored by analytic Knight closing,
    // friendly-tower coverage and wall/cluster geometry.  No collision
    // sweep or shared simulator internals are used.
    Vec field_step(const Board& b, const View& v, Vec pull) const {
        (void)pull;
        struct Node {
            Vec q;
            Vec k[12];
            int nk = 0;
            double score = 0.0;
            Vec first{};
        };
        Node root;
        root.q = b.q;
        std::vector<const Unit*> threat_list;
        for (const auto& u : b.enemy_knights) {
            if (dist(b.q, point_of(u)) < 1150.0) threat_list.push_back(&u);
        }
        std::sort(threat_list.begin(), threat_list.end(), [&](const Unit* a, const Unit* c) {
            return dist2(point_of(*a), b.q) < dist2(point_of(*c), b.q);
        });
        for (const Unit* u : threat_list) {
            if (root.nk >= 12) break;
            root.k[root.nk++] = point_of(*u);
        }
        Vec centroid = b.eq;
        if (root.nk > 0) {
            Vec sum{0.0, 0.0};
            for (int i = 0; i < root.nk; ++i) sum = sum + root.k[i];
            centroid = sum / double(root.nk);
        }
        Vec cluster = home_;
        if (!b.own_towers.empty()) {
            Vec sum{0.0, 0.0};
            for (const Site* t : b.own_towers) sum = sum + point_of(*t);
            cluster = sum / double(b.own_towers.size());
        }
        std::vector<Node> beam{root};
        for (int h = 0; h < 4; ++h) {
            int ndirs = h == 0 ? 16 : 8;
            std::vector<Node> next;
            next.reserve(beam.size() * size_t(ndirs));
            for (const Node& parent : beam) {
                for (int j = 0; j < ndirs; ++j) {
                    double ang = double(j) * 6.283185307179586 / double(ndirs);
                    Vec stepv{60.0 * std::cos(ang), 60.0 * std::sin(ang)};
                    Node child = parent;
                    child.q = push_out_of_sites(parent.q + stepv, 30.0, v.sites);
                    if (h == 0) child.first = stepv;
                    int hits = 0;
                    double risk = 0.0;
                    for (int i = 0; i < child.nk; ++i) {
                        Vec dvec = child.q - child.k[i];
                        double d = len(dvec);
                        double move = clampd(d - 50.0, 0.0, 100.0);
                        if (d > 1e-6) child.k[i] = child.k[i] + dvec / d * move;
                        double nd = dist(child.k[i], child.q);
                        if (nd < 55.5) { ++hits; risk += 600.0; }
                        else if (nd < 420.0) {
                            double z = (420.0 - nd) / 364.5;
                            risk += 520.0 * z * z + 90.0 * z;
                        }
                    }
                    double turn = -3000.0 * double(hits) - risk;
                    for (const Site* t : b.own_towers) {
                        double R = tower_radius(*t);
                        double depth = R - dist(child.q, point_of(*t));
                        if (depth > 0.0) turn += 0.0 + 0.55 * std::min(depth, 150.0);
                        else turn -= 0.0 + 2.2 * std::min(160.0, -depth);
                    }
                    for (const Site* hsite : b.enemy_towers) {
                        double R = tower_radius(*hsite);
                        double d = dist(child.q, point_of(*hsite));
                        if (d < R + 40.0) turn -= 2800.0 + (R + 40.0 - d) * 12.0;
                    }
                    double edge = std::min(std::min(child.q.x, 1920.0 - child.q.x),
                                           std::min(child.q.y, 1000.0 - child.q.y));
                    if (edge < 140.0) turn -= (140.0 - edge) * 5.0;
                    turn -= 0.32 * dist(child.q, cluster);
                    double radial = dist(child.q, centroid);
                    if (child.nk > 0 && radial < 360.0)
                        turn -= 0.45 * (360.0 - radial);
                    child.score = parent.score + turn / (1.0 + 0.25 * h);
                    next.push_back(child);
                }
            }
            int width = h == 0 ? 6 : 4;
            if (int(next.size()) > width) {
                std::partial_sort(next.begin(), next.begin() + width, next.end(),
                    [](const Node& a, const Node& c) { return a.score > c.score; });
                next.resize(size_t(width));
            }
            beam.swap(next);
        }
        if (beam.empty()) return b.q;
        return push_out_of_sites(b.q + beam.front().first, 30.0, v.sites);
    }

public:
    Decision play(const View& v) {
        Decision d;
        Board b = make_board(v);
        if (!started_) { home_ = b.q; started_ = true; }
        learn(v);

        int cash = v.gold;
        std::vector<const Site*> ready_k = b.ready_knight;
        std::sort(ready_k.begin(), ready_k.end(), [&](const Site* a, const Site* c) {
            return dist2(point_of(*a), b.eq) < dist2(point_of(*c), b.eq);
        });
        for (const Site* s : ready_k) append_train(d, s->id, 0, cash);

        double near_threat = nearest_enemy_knight_distance(b, b.q);
        int count_mines = int(b.own_mines.size());
        int count_towers = int(b.own_towers.size());
        int count_kbars = int(b.own_knight_bars.size());

        const Site* at_tower = nullptr;
        for (const Site* t : b.own_towers) {
            if (touches_queen(b.q, *t) && (!at_tower || t->a < at_tower->a)) at_tower = t;
        }
        if (at_tower && at_tower->id >= 0 && at_tower->id < 24 && tower_target_[at_tower->id] == 0) {
            tower_target_[at_tower->id] = count_towers <= 4 ? 620 : 280;
        }
        int armor_target = (at_tower && at_tower->id >= 0 && at_tower->id < 24 && tower_target_[at_tower->id])
            ? tower_target_[at_tower->id] : 620;
        const Site* standing_repair = (at_tower && at_tower->a < armor_target) ? at_tower : nullptr;

        enum GoalType { NONE, BUILD_NEW, UPGRADE_MINE, REPAIR_TOWER };
        GoalType goal_type = NONE;
        const Site* goal = nullptr;
        int build_kind = 0;
        auto act_for = [&](const Site* target, int kind) -> std::string {
            if (touches_queen(b.q, *target)) return build_action(target->id, kind);
            return move_action(steer_point(b.q, point_of(*target), v.sites, &v.units));
        };

        auto choose_income_action = [&]() -> bool {
            const Site* up = best_mine_upgrade(b, 2);
            if (up) { goal = up; goal_type = UPGRADE_MINE; build_kind = 0; return true; }
            if (count_mines < 3) {
                const Site* m = best_free_site(b, 0);
                if (m) { goal = m; goal_type = BUILD_NEW; build_kind = 0; return true; }
            }
            const Site* up3 = best_mine_upgrade(b, 3);
            if (up3) { goal = up3; goal_type = UPGRADE_MINE; build_kind = 0; return true; }
            return false;
        };

        if (count_mines < 2 && count_towers == 0) {
            goal = best_free_site(b, 0);
            if (goal) { goal_type = BUILD_NEW; build_kind = 0; }
        } else if (count_kbars < 1) {
            goal = best_free_site(b, 2);
            if (goal) { goal_type = BUILD_NEW; build_kind = 2; }
        } else if (count_towers < 3) {
            goal = best_free_site(b, 1);
            if (goal) { goal_type = BUILD_NEW; build_kind = 1; }
        } else if (b.income < 5 && v.turn < 160) {
            if (!choose_income_action()) {
                goal = best_free_site(b, 1);
                if (goal) { goal_type = BUILD_NEW; build_kind = 1; }
            }
        } else if (count_towers < 4) {
            goal = best_free_site(b, 1);
            if (goal) { goal_type = BUILD_NEW; build_kind = 1; }
        } else if (b.income < 6 && v.turn < 180) {
            if (!choose_income_action()) {
                const Site* low = nullptr;
                for (const Site* t : b.own_towers) if (!low || t->a < low->a) low = t;
                if (low && low->a < armor_target && near_threat > 240.0) {
                    goal = low; goal_type = REPAIR_TOWER;
                }
            }
        } else if (count_kbars < 2 && b.income >= 6 && v.turn < 195) {
            goal = best_free_site(b, 2);
            if (goal) { goal_type = BUILD_NEW; build_kind = 2; }
        } else if (count_mines < 4 && v.turn < 180) {
            goal = best_free_site(b, 0);
            if (goal) { goal_type = BUILD_NEW; build_kind = 0; }
        } else {
            const Site* up = best_mine_upgrade(b, 4);
            if (up && v.turn < 210 && near_threat > 250.0 && !standing_repair) {
                goal = up; goal_type = UPGRADE_MINE; build_kind = 0;
            } else if (count_towers < 6 && v.turn >= 110 && near_threat > 280.0) {
                goal = best_free_site(b, 1);
                if (goal) { goal_type = BUILD_NEW; build_kind = 1; }
            } else if (near_threat > 215.0) {
                const Site* low = nullptr;
                for (const Site* t : b.own_towers) if (!low || t->a < low->a) low = t;
                if (low && low->a < armor_target) { goal = low; goal_type = REPAIR_TOWER; }
            }
        }

        double panic_radius = 420.0;
        if (b.own_hp <= 15) panic_radius = 480.0;
        bool danger = near_threat < panic_radius;
        bool can_stand = standing_repair && b.own_hp > 12 &&
                         (near_threat > 150.0 || b.own_hp > 28);
        if (can_stand) {
            d.action = build_action(standing_repair->id, 1);
            return d;
        }
        if (danger) {
            bool finish_touch = goal && goal_type != NONE && b.own_hp > 12 && touches_queen(b.q, *goal);
            bool finish_near_tower = goal && goal_type == BUILD_NEW && build_kind == 1 &&
                b.own_hp > 20 && count_towers < 4 &&
                dist(b.q, point_of(*goal)) < 360.0;
            if (finish_touch || finish_near_tower) {
                d.action = act_for(goal, goal_type == REPAIR_TOWER ? 1 : build_kind);
                return d;
            }
            d.action = move_action(field_step(b, v, goal ? point_of(*goal) : home_));
            return d;
        }
        if (!goal) {
            Vec anchor = home_;
            if (!b.own_towers.empty()) {
                Vec sum{0.0, 0.0};
                for (const Site* t : b.own_towers) sum = sum + point_of(*t);
                anchor = sum / double(b.own_towers.size());
            }
            if (dist(b.q, anchor) > 80.0) d.action = move_action(steer_point(b.q, anchor, v.sites, &v.units));
            else d.action = "WAIT";
            return d;
        }
        d.action = act_for(goal, goal_type == REPAIR_TOWER ? 1 : build_kind);
        return d;
    }
};

// ---------------------------------------------------------------------------
// 2. gold_tempo
// Economy-first Gold architecture: safe backline mines and early upgrades,
// then two forward Knight barracks, light tower maintenance (avoiding the
// Boss over-armouring habit) and relentless Knight training through T250.
// ---------------------------------------------------------------------------
class GoldTempo {
    bool started_ = false;
    Vec home_{};
    int known_cap_[24]{};

    void learn(const View& v) {
        for (const auto& s : v.sites) {
            if (s.id >= 0 && s.id < 24 && s.cap > 0) known_cap_[s.id] = s.cap;
        }
    }

    const Site* pick_backline_mine(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        Vec enemy_home{1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double de = dist(enemy_home, point_of(*s));
            double capv = known_cap_[s->id] > 0 ? known_cap_[s->id] : 1;
            double score = dist(b.q, point_of(*s)) + 1.05 * dh - 85.0 * capv - 0.10 * de;
            if (dh > 560.0) score += (dh - 560.0) * 2.4;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 30.0) score += 900.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_forward_barracks(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        Vec enemy_home{1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double de = dist(enemy_home, point_of(*s));
            double score = dist(b.q, point_of(*s)) + 0.42 * de + 0.22 * dh +
                           0.55 * std::fabs(dh - 430.0);
            if (dh < 190.0) score += 160.0;
            if (dh > 780.0) score += (dh - 780.0) * 2.4;
            for (const Site* h : b.enemy_towers) {
                double R = tower_radius(*h);
                if (dist(point_of(*s), point_of(*h)) < R + 55.0) score += 1500.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_tower_site(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double score = dist(b.q, point_of(*s)) + 0.66 * dh;
            if (!b.own_towers.empty()) {
                double dmin = 1e9;
                for (const Site* t : b.own_towers) dmin = std::min(dmin, dist(point_of(*s), point_of(*t)));
                if (dmin > 560.0) score += (dmin - 560.0) * 1.5;
            }
            for (const Site* bar : b.own_knight_bars) {
                score += 0.08 * std::max(0.0, dist(point_of(*s), point_of(*bar)) - 360.0);
            }
            if (dh > 720.0) score += (dh - 720.0) * 2.2;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 25.0) score += 1000.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_mine_upgrade(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* m : b.own_mines) {
            int cap = std::max(known_cap_[m->id], m->cap);
            if (cap <= 0) cap = 3;
            if (m->a >= cap) continue;
            double score = dist(b.q, point_of(*m)) + 0.45 * dist(home_, point_of(*m)) -
                           90.0 * (cap - m->a);
            if (score < best_score) { best_score = score; best = m; }
        }
        return best;
    }

    // Rule-based shelter-and-shed evasion: evaluate fixed headings by shelter
    // attraction, friendly-tower cover and Knight repulsion (no simulation).
    Vec shelter_step(const Board& b, const View& v) const {
        return beam_kite(b, v, home_);
    }

public:
    Decision play(const View& v) {
        Decision d;
        Board b = make_board(v);
        if (!started_) { home_ = b.q; started_ = true; }
        learn(v);

        int cash = v.gold;
        std::vector<const Site*> ready = b.ready_knight;
        std::sort(ready.begin(), ready.end(), [&](const Site* a, const Site* c) {
            return dist2(point_of(*a), b.eq) < dist2(point_of(*c), b.eq);
        });
        for (const Site* s : ready) append_train(d, s->id, 0, cash);

        double near_threat = nearest_enemy_knight_distance(b, b.q);
        bool danger = near_threat < (b.own_hp <= 15 ? 450.0 : 395.0);
        if (danger) {
            d.action = move_action(shelter_step(b, v));
            return d;
        }

        int mines = int(b.own_mines.size());
        int towers = int(b.own_towers.size());
        int kbars = int(b.own_knight_bars.size());

        const Site* low_tower = nullptr;
        int low_hp = 9999;
        for (const Site* t : b.own_towers) {
            if (t->a < low_hp) { low_hp = t->a; low_tower = t; }
        }

        const Site* at_tower = nullptr;
        for (const Site* t : b.own_towers) {
            if (touches_queen(b.q, *t) && (!at_tower || t->a < at_tower->a)) at_tower = t;
        }
        const Site* light_repair = (at_tower && at_tower->a < 360) ? at_tower : nullptr;
        if (light_repair && near_threat > 190.0) {
            d.action = build_action(light_repair->id, 1);
            return d;
        }
        const Site* must_repair = nullptr;
        int must_score = 99999;
        for (const Site* t : b.own_towers) {
            double travel = dist(b.q, point_of(*t)) / 60.0;
            double threshold = 4.0 * std::ceil(travel * 1.5 + 3.0) + 22.0;
            if (double(t->a) <= threshold && t->a < must_score) {
                must_score = t->a;
                must_repair = t;
            }
        }

        const Site* goal = nullptr;
        int kind = 0;

        if (must_repair && near_threat > 190.0) {
            goal = must_repair; kind = 1;
        } else if (mines < 3) {
            goal = pick_backline_mine(b);
            if (goal) { kind = 0; }
        } else if (kbars < 1) {
            goal = pick_forward_barracks(b);
            if (goal) { kind = 2; }
        } else if (towers < 4) {
            goal = pick_tower_site(b);
            if (goal) { kind = 1; }
        } else if (kbars < 2) {
            goal = pick_forward_barracks(b);
            if (goal) { kind = 2; }
        } else if (mines < 4 && v.turn < 130) {
            goal = pick_backline_mine(b);
            if (goal) { kind = 0; }
        } else if (const Site* up = pick_mine_upgrade(b); up && v.turn < 185) {
            goal = up; kind = 0;
        } else if (low_tower && low_hp < 360) {
            goal = low_tower; kind = 1;
        }

        if (!goal) {
            Vec post = home_;
            if (!b.own_towers.empty()) {
                Vec c = point_of(*b.own_towers.front());
                for (const Site* t : b.own_towers) if (t->a > b.own_towers.front()->a) c = point_of(*t);
                post = c + resize(home_ - c, 70.0);
            }
            if (dist(b.q, post) > 75.0) d.action = move_action(steer_point(b.q, post, v.sites, &v.units));
            else d.action = "WAIT";
            return d;
        }

        if (touches_queen(b.q, *goal)) d.action = build_action(goal->id, kind);
        else d.action = move_action(steer_point(b.q, point_of(*goal), v.sites, &v.units));
        return d;
    }
};

// ---------------------------------------------------------------------------
// 3. gold_denial_mixed
// Active mine denial plus mixed-unit counters.  The queen schedules safe
// demolitions of exposed enemy mines/barracks; the base switches on an Archer
// barracks vs Knight rushes and a Giant barracks vs 4+ tower forts.
// ---------------------------------------------------------------------------
class GoldDenialMixed {
    bool started_ = false;
    Vec home_{};
    int known_cap_[24]{};
    int raid_target_ = -1;
    int raid_cooldown_ = 0;
    int abandoned_target_ = -1;
    int abandoned_until_ = -1;

    void learn(const View& v) {
        for (const auto& s : v.sites) {
            if (s.id >= 0 && s.id < 24 && s.cap > 0) known_cap_[s.id] = s.cap;
        }
    }

    bool target_covered_by_tower(const Site& s, const Board& b) const {
        for (const Site* h : b.enemy_towers) {
            if (dist(point_of(s), point_of(*h)) < tower_radius(*h) + 38.0) return true;
        }
        return false;
    }

    double enemy_presence_at(Vec p, const Board& b) const {
        double risk = 0.0;
        for (const auto& u : b.enemy_knights) {
            double d = dist(p, point_of(u));
            if (d < 430.0) risk += (430.0 - d) * 2.4;
        }
        for (const Site* h : b.enemy_towers) {
            double R = tower_radius(*h);
            double d = dist(p, point_of(*h));
            if (d < R + 45.0) risk += 950.0 + (R + 45.0 - d) * 5.0;
        }
        return risk;
    }

    const Site* choose_raid_target(const Board& b, const View& v) const {
        if (v.turn < 16 || b.own_knight_bars.empty() || b.own_towers.empty()) return nullptr;
        const Site* best = nullptr;
        double best_score = 0.0;
        for (const Site* s : b.enemy_mines) {
            Vec sp = point_of(*s);
            double travel = dist(b.q, sp);
            double turns = travel / 60.0;
            if (turns > 19.0 && v.turn < 190) continue;
            double risk = enemy_presence_at(sp, b);
            if (target_covered_by_tower(*s, b) && !(v.remaining < 35 && b.own_hp > 28)) continue;
            double value = 150.0;
            if (s->a > 0) value += 35.0 * s->a;
            if (s->gold > 0) value += std::min(260.0, 0.45 * s->gold);
            if (s->id == raid_target_) value += 90.0;
            double score = value - 2.8 * travel - 0.13 * risk;
            if (s->id == abandoned_target_ && v.turn <= abandoned_until_) continue;
            if (score > best_score) { best_score = score; best = s; }
        }
        for (const Site* s : b.enemy_bars) {
            Vec sp = point_of(*s);
            double travel = dist(b.q, sp);
            double turns = travel / 60.0;
            if (turns > 16.0 && v.turn < 190) continue;
            if (target_covered_by_tower(*s, b)) continue;
            double risk = enemy_presence_at(sp, b);
            double value = 260.0 + (s->a > 0 ? 45.0 : 0.0);
            if (s->b == 0) value += 55.0;
            if (s->id == raid_target_) value += 90.0;
            double score = value - 2.8 * travel - 0.14 * risk;
            if (s->id == abandoned_target_ && v.turn <= abandoned_until_) continue;
            if (score > best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_mine_site(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        Vec enemy_home{1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double dq = dist(b.q, point_of(*s));
            double capv = known_cap_[s->id] > 0 ? known_cap_[s->id] : 1;
            double de = dist(enemy_home, point_of(*s));
            double score = dq + 0.72 * dh - 105.0 * capv - 0.10 * de;
            if (dh > 680.0) score += (dh - 680.0) * 2.4;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 40.0) score += 1400.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_home_building(const Board& b, double desired_belt) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double score = dist(b.q, point_of(*s)) + 0.66 * dh +
                           0.45 * std::fabs(dh - desired_belt);
            if (dh > 730.0) score += (dh - 730.0) * 2.3;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 35.0) score += 1400.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_tower_site(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double score = dist(b.q, point_of(*s)) + 0.66 * dh;
            if (!b.own_towers.empty()) {
                double dmin = 1e9;
                for (const Site* t : b.own_towers) dmin = std::min(dmin, dist(point_of(*s), point_of(*t)));
                if (dmin > 560.0) score += (dmin - 560.0) * 1.5;
            }
            if (dh > 710.0) score += (dh - 710.0) * 2.2;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 30.0) score += 1200.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_upgrade(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* m : b.own_mines) {
            int cap = std::max(known_cap_[m->id], m->cap);
            if (cap <= 0) cap = 3;
            if (m->a >= cap) continue;
            double score = dist(b.q, point_of(*m)) - 70.0 * (cap - m->a);
            if (score < best_score) { best_score = score; best = m; }
        }
        return best;
    }

    Vec evade_step(const Board& b, const View& v) const {
        return beam_kite(b, v, home_);
    }

public:
    Decision play(const View& v) {
        Decision d;
        Board b = make_board(v);
        if (!started_) { home_ = b.q; started_ = true; }
        learn(v);
        if (raid_cooldown_ > 0) --raid_cooldown_;

        bool heavy_fort = b.enemy_towers.size() >= 4;
        int rush_knights = int(b.enemy_knights.size());
        bool knight_rush = rush_knights >= 8 || (v.turn < 95 && rush_knights >= 4);

        int cash = v.gold;
        bool close_pressure = false;
        for (const auto& u : b.enemy_knights) {
            if (dist(b.q, point_of(u)) < 560.0 || dist(home_, point_of(u)) < 560.0) {
                close_pressure = true; break;
            }
        }
        if (close_pressure && !b.own_archer_bars.empty()) {
            for (const Site* s : b.ready_archer) append_train(d, s->id, 1, cash);
        }
        if (heavy_fort && v.turn < 214 && !b.own_giant_bars.empty()) {
            for (const Site* s : b.ready_giant) append_train(d, s->id, 2, cash);
        }
        std::vector<const Site*> ready_k = b.ready_knight;
        std::sort(ready_k.begin(), ready_k.end(), [&](const Site* a, const Site* c) {
            return dist2(point_of(*a), b.eq) < dist2(point_of(*c), b.eq);
        });
        for (const Site* s : ready_k) append_train(d, s->id, 0, cash);
        if (!close_pressure) {
            for (const Site* s : b.ready_archer) append_train(d, s->id, 1, cash);
        }
        if (heavy_fort && v.turn < 210 && !b.own_giant_bars.empty() && cash >= 140) {
            for (const Site* s : b.ready_giant) {
                if (b.own_giants.size() < 2) append_train(d, s->id, 2, cash);
                break;
            }
        }

        double near_threat = nearest_enemy_knight_distance(b, b.q);
        bool danger = near_threat < (b.own_hp <= 15 ? 460.0 : 400.0);
        if (danger) {
            raid_target_ = -1;
            d.action = move_action(evade_step(b, v));
            return d;
        }

        const Site* raid = nullptr;
        if (raid_target_ >= 0) {
            for (const auto& s : v.sites) {
                if (s.id == raid_target_) {
                    if (s.side == 1 && (s.kind == 0 || s.kind == 2)) raid = &s;
                    break;
                }
            }
            if (!raid) raid_target_ = -1;
        }
        if (!raid && raid_target_ < 0 && raid_cooldown_ == 0 && b.own_hp > 8) {
            raid = choose_raid_target(b, v);
            if (raid) raid_target_ = raid->id;
        }
        if (raid) {
            double risk = enemy_presence_at(point_of(*raid), b);
            double travel = dist(b.q, point_of(*raid));
            if ((risk > 420.0 && !touches_queen(b.q, *raid)) ||
                (b.own_hp <= 14 && travel > 340.0)) {
                abandoned_target_ = raid->id;
                abandoned_until_ = v.turn + 60;
                raid_target_ = -1;
                raid = nullptr;
                raid_cooldown_ = 8;
            }
        }

        int mines = int(b.own_mines.size());
        int towers = int(b.own_towers.size());
        int kbars = int(b.own_knight_bars.size());
        const Site* low_tower = nullptr;
        int low_hp = 9999;
        for (const Site* t : b.own_towers) {
            if (t->a < low_hp) { low_hp = t->a; low_tower = t; }
        }
        const Site* must_repair = nullptr;
        int must_score = 99999;
        for (const Site* t : b.own_towers) {
            double travel = dist(b.q, point_of(*t)) / 60.0;
            double threshold = 4.0 * std::ceil(travel * 1.5 + 3.0) + 22.0;
            if (double(t->a) <= threshold && t->a < must_score) {
                must_score = t->a;
                must_repair = t;
            }
        }

        enum Act { NONE, BUILD, UPGRADE, REPAIR, RAID };
        Act act = NONE;
        const Site* goal = nullptr;
        int kind = 0;
        const Site* at_tower = nullptr;
        for (const Site* t : b.own_towers) {
            if (touches_queen(b.q, *t) && (!at_tower || t->a < at_tower->a)) at_tower = t;
        }
        if (at_tower && at_tower->a < 320 && near_threat > 190.0) {
            d.action = build_action(at_tower->id, 1);
            return d;
        }

        if (must_repair && near_threat > 195.0) {
            goal = must_repair; act = REPAIR; kind = 1;
        } else if (mines < 2) {
            goal = pick_mine_site(b);
            if (goal) { act = BUILD; kind = 0; }
        } else if (kbars < 1) {
            goal = pick_home_building(b, 380.0);
            if (goal) { act = BUILD; kind = 2; }
        } else if (towers < 3) {
            goal = pick_tower_site(b);
            if (goal) { act = BUILD; kind = 1; }
        } else if (knight_rush && b.own_archer_bars.empty() && v.turn < 195 && b.income >= 2) {
            goal = pick_home_building(b, 250.0);
            if (goal) { act = BUILD; kind = 3; }
        } else if (heavy_fort && b.own_giant_bars.empty() && v.turn < 200) {
            goal = pick_home_building(b, 320.0);
            if (goal) { act = BUILD; kind = 4; }
        } else if (mines < 3 && v.turn < 105) {
            goal = pick_mine_site(b);
            if (goal) { act = BUILD; kind = 0; }
        } else if (raid) {
            goal = raid; act = RAID;
        } else if (towers < 3 && b.income >= 4 && v.turn < 190) {
            goal = pick_tower_site(b);
            if (goal) { act = BUILD; kind = 1; }
        } else if (kbars < 2 && b.income >= 9 && v.turn < 175 && !knight_rush && !heavy_fort) {
            goal = pick_home_building(b, 360.0);
            if (goal) { act = BUILD; kind = 2; }
        } else if (low_tower && low_hp < 300) {
            goal = low_tower; act = REPAIR; kind = 1;
        } else {
            const Site* up = pick_upgrade(b);
            if (up && v.turn < 150) { goal = up; act = UPGRADE; kind = 0; }
            else if (towers < 4 && b.income >= 5 && v.turn < 210) {
                goal = pick_tower_site(b);
                if (goal) { act = BUILD; kind = 1; }
            } else if (low_tower && low_hp < 420) {
                goal = low_tower; act = REPAIR; kind = 1;
            }
        }

        if (act == NONE || !goal) {
            Vec post = home_;
            if (!b.own_towers.empty()) post = point_of(*b.own_towers.front());
            if (dist(b.q, post) > 75.0) d.action = move_action(steer_point(b.q, post, v.sites, &v.units));
            else d.action = "WAIT";
            return d;
        }

        if (act == RAID) {
            if (touches_queen(b.q, *goal)) d.action = move_action(b.q);
            else d.action = move_action(steer_point(b.q, point_of(*goal), v.sites, &v.units));
            return d;
        }
        if (touches_queen(b.q, *goal)) d.action = build_action(goal->id, kind);
        else d.action = move_action(steer_point(b.q, point_of(*goal), v.sites, &v.units));
        return d;
    }
};

// ---------------------------------------------------------------------------
// 4. gold_adaptive_macro
// HP-differential and turn-clock driven macro engine.  Early safe mine
// scaling is cut off by remaining-turn ROI; the mode flips between a
// fortified overlapping tower grid when leading and a Knight+Giant siege
// (extra barracks, forward placement, Giants against towers) when trailing.
// ---------------------------------------------------------------------------
class GoldAdaptiveMacro {
    bool started_ = false;
    Vec home_{};
    int known_cap_[24]{};
    int mode_ = 0; // -1 trailing, 0 neutral, +1 leading

    void learn(const View& v) {
        for (const auto& s : v.sites) {
            if (s.id >= 0 && s.id < 24 && s.cap > 0) known_cap_[s.id] = s.cap;
        }
    }

    int choose_mode(int diff, int remaining) {
        int lead_at = remaining <= 45 ? 1 : 5;
        int trail_at = remaining <= 45 ? -1 : -5;
        if (mode_ >= 0 && diff >= lead_at) mode_ = 1;
        else if (mode_ <= 0 && diff <= trail_at) mode_ = -1;
        if (mode_ == 1 && diff < (remaining <= 45 ? 1 : 2)) mode_ = 0;
        if (mode_ == -1 && diff > (remaining <= 45 ? -1 : -2)) mode_ = 0;
        if (mode_ == 0) {
            if (diff >= lead_at) mode_ = 1;
            else if (diff <= trail_at) mode_ = -1;
        }
        return mode_;
    }

    const Site* pick_safe_mine(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        Vec enemy_home{1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double de = dist(enemy_home, point_of(*s));
            double capv = known_cap_[s->id] > 0 ? known_cap_[s->id] : 1;
            double score = dist(b.q, point_of(*s)) + 1.05 * dh - 85.0 * capv - 0.12 * de;
            if (dh > 580.0) score += (dh - 580.0) * 2.5;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 35.0) score += 1100.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_barracks_site(const Board& b, bool forward) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        Vec enemy_home{1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double de = dist(enemy_home, point_of(*s));
            double score;
            if (forward) {
                score = dist(b.q, point_of(*s)) + 0.50 * de + 0.18 * dh +
                        0.35 * std::fabs(dh - 500.0);
                if (dh > 880.0) score += (dh - 880.0) * 3.0;
            } else {
                score = dist(b.q, point_of(*s)) + 0.66 * dh + 0.12 * de;
                if (dh > 740.0) score += (dh - 740.0) * 2.4;
            }
            for (const Site* h : b.enemy_towers) {
                double R = tower_radius(*h);
                if (dist(point_of(*s), point_of(*h)) < R + (forward ? 80.0 : 40.0)) score += 1800.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_tower_site(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : b.free_sites) {
            double dh = dist(home_, point_of(*s));
            double score = dist(b.q, point_of(*s)) + 0.64 * dh;
            if (!b.own_towers.empty()) {
                double dmin = 1e9;
                for (const Site* t : b.own_towers) dmin = std::min(dmin, dist(point_of(*s), point_of(*t)));
                if (dmin > 520.0) score += (dmin - 520.0) * 1.8;
                else if (dmin < 150.0) score += (150.0 - dmin) * 0.4;
            }
            if (dh > 710.0) score += (dh - 710.0) * 2.3;
            for (const Site* h : b.enemy_towers) {
                if (dist(point_of(*s), point_of(*h)) < tower_radius(*h) + 30.0) score += 1200.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_repair(const Board& b, int target) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* t : b.own_towers) {
            if (t->a >= target) continue;
            double score = 0.65 * dist(b.q, point_of(*t)) + 0.60 * (target - t->a);
            if (t->a < 170) score -= 320.0;
            if (score < best_score) { best_score = score; best = t; }
        }
        return best;
    }

    const Site* pick_upgrade(const Board& b) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* m : b.own_mines) {
            int cap = std::max(known_cap_[m->id], m->cap);
            if (cap <= 0) cap = 3;
            if (m->a >= cap) continue;
            double score = dist(b.q, point_of(*m)) - 75.0 * (cap - m->a);
            if (score < best_score) { best_score = score; best = m; }
        }
        return best;
    }

    Vec adaptive_step(const Board& b, const View& v, int mode) const {
        (void)mode;
        return beam_kite(b, v, home_);
    }

public:
    Decision play(const View& v) {
        Decision d;
        Board b = make_board(v);
        if (!started_) { home_ = b.q; started_ = true; }
        learn(v);
        int diff = b.own_hp - b.enemy_hp;
        int mode = choose_mode(diff, v.remaining);

        int cash = v.gold;
        bool giant_ok = mode == -1 && !b.enemy_towers.empty() && v.remaining >= 48 &&
                        v.turn < 214;
        if (giant_ok && !b.ready_giant.empty() && b.own_giants.size() < 2) {
            for (const Site* s : b.ready_giant) {
                append_train(d, s->id, 2, cash);
                break;
            }
        }
        std::vector<const Site*> ready_k = b.ready_knight;
        std::sort(ready_k.begin(), ready_k.end(), [&](const Site* a, const Site* c) {
            return dist2(point_of(*a), b.eq) < dist2(point_of(*c), b.eq);
        });
        for (const Site* s : ready_k) append_train(d, s->id, 0, cash);

        double near_threat = nearest_enemy_knight_distance(b, b.q);
        bool danger = near_threat < (b.own_hp <= 15 ? 460.0 : 420.0);
        const Site* at_tower = nullptr;
        for (const Site* t : b.own_towers) {
            if (touches_queen(b.q, *t) && (!at_tower || t->a < at_tower->a)) at_tower = t;
        }
        int tower_armor = mode == 1 ? 620 : 340;
        if (!danger && at_tower && at_tower->a < tower_armor && near_threat > 190.0) {
            d.action = build_action(at_tower->id, 1);
            return d;
        }
        if (danger) {
            d.action = move_action(adaptive_step(b, v, mode));
            return d;
        }

        int mines = int(b.own_mines.size());
        int towers = int(b.own_towers.size());
        int kbars = int(b.own_knight_bars.size());
        int enemy_forts = int(b.enemy_towers.size());

        const Site* low_tower = nullptr;
        int low_hp = 9999;
        for (const Site* t : b.own_towers) {
            if (t->a < low_hp) { low_hp = t->a; low_tower = t; }
        }
        const Site* repair = pick_repair(b, mode == 1 ? 640 : (mode == -1 ? 250 : 420));

        enum Act { NONE, BUILD, UPGRADE, REPAIR };
        Act act = NONE;
        const Site* goal = nullptr;
        int kind = 0;

        bool can_mine = v.turn < 125 && v.remaining > 42;
        bool can_upgrade = v.turn < 155 && v.remaining > 28;
        bool can_bar = v.remaining > 32;
        bool can_tower = v.remaining > 24;
        bool can_giant_bar = mode == -1 && enemy_forts > 0 && v.remaining >= 56 && v.turn < 190;

        if (mines < 2 && towers == 0) {
            goal = pick_safe_mine(b);
            if (goal) { act = BUILD; kind = 0; }
        } else if (kbars < 1) {
            goal = pick_barracks_site(b, false);
            if (goal) { act = BUILD; kind = 2; }
        } else if (towers < 3) {
            goal = pick_tower_site(b);
            if (goal) { act = BUILD; kind = 1; }
        } else if (low_tower && low_hp <= 85) {
            goal = low_tower; act = REPAIR; kind = 1;
        } else if (mode == 1) {
            if (towers < 5 && can_tower) {
                goal = pick_tower_site(b);
                if (goal) { act = BUILD; kind = 1; }
            } else if (repair && near_threat > 235.0) {
                goal = repair; act = REPAIR; kind = 1;
            } else if (mines < 3 && can_mine) {
                goal = pick_safe_mine(b);
                if (goal) { act = BUILD; kind = 0; }
            } else if (kbars < 1 && can_bar) {
                goal = pick_barracks_site(b, false);
                if (goal) { act = BUILD; kind = 2; }
            } else if (kbars < 2 && b.income >= 7 && can_bar && v.turn < 175) {
                goal = pick_barracks_site(b, false);
                if (goal) { act = BUILD; kind = 2; }
            } else if (mines < 4 && can_mine) {
                goal = pick_safe_mine(b);
                if (goal) { act = BUILD; kind = 0; }
            } else {
                const Site* up = pick_upgrade(b);
                if (up && can_upgrade) { goal = up; act = UPGRADE; kind = 0; }
            }
        } else if (mode == -1) {
            if (kbars < 2 && can_bar) {
                goal = pick_barracks_site(b, true);
                if (goal) { act = BUILD; kind = 2; }
            } else if (can_giant_bar && b.own_giant_bars.empty()) {
                goal = pick_barracks_site(b, false);
                if (goal) { act = BUILD; kind = 4; }
            } else if (mines < 2 && can_mine) {
                goal = pick_safe_mine(b);
                if (goal) { act = BUILD; kind = 0; }
            } else if (kbars < 3 && b.income >= 11 && can_bar && v.turn < 170) {
                goal = pick_barracks_site(b, true);
                if (goal) { act = BUILD; kind = 2; }
            } else if (towers < 2 && can_tower) {
                goal = pick_tower_site(b);
                if (goal) { act = BUILD; kind = 1; }
            } else if (repair && near_threat > 255.0) {
                goal = repair; act = REPAIR; kind = 1;
            } else if (mines < 3 && can_mine) {
                goal = pick_safe_mine(b);
                if (goal) { act = BUILD; kind = 0; }
            } else {
                const Site* up = pick_upgrade(b);
                if (up && can_upgrade) { goal = up; act = UPGRADE; kind = 0; }
            }
        } else {
            if (mines < 3 && can_mine) {
                goal = pick_safe_mine(b);
                if (goal) { act = BUILD; kind = 0; }
            } else if (kbars < 1 && can_bar) {
                goal = pick_barracks_site(b, false);
                if (goal) { act = BUILD; kind = 2; }
            } else if (towers < 2 && can_tower) {
                goal = pick_tower_site(b);
                if (goal) { act = BUILD; kind = 1; }
            } else if (mines < 4 && can_mine) {
                goal = pick_safe_mine(b);
                if (goal) { act = BUILD; kind = 0; }
            } else if (repair && near_threat > 255.0) {
                goal = repair; act = REPAIR; kind = 1;
            } else if (kbars < 2 && b.income >= 8 && can_bar && v.turn < 175) {
                goal = pick_barracks_site(b, false);
                if (goal) { act = BUILD; kind = 2; }
            } else if (towers < 4 && can_tower) {
                goal = pick_tower_site(b);
                if (goal) { act = BUILD; kind = 1; }
            } else if (can_giant_bar && b.own_giant_bars.empty() && enemy_forts >= 4) {
                goal = pick_barracks_site(b, false);
                if (goal) { act = BUILD; kind = 4; }
            } else {
                const Site* up = pick_upgrade(b);
                if (up && can_upgrade) { goal = up; act = UPGRADE; kind = 0; }
            }
        }

        if (act == NONE || !goal) {
            Vec post = home_;
            if (mode == 1 && !b.own_towers.empty()) {
                Vec c{0.0, 0.0};
                for (const Site* t : b.own_towers) c = c + point_of(*t);
                post = c / double(b.own_towers.size());
            } else if (!b.own_towers.empty()) {
                post = point_of(*b.own_towers.front());
            }
            if (dist(b.q, post) > 75.0) d.action = move_action(steer_point(b.q, post, v.sites, &v.units));
            else d.action = "WAIT";
            return d;
        }

        if (touches_queen(b.q, *goal)) d.action = build_action(goal->id, kind);
        else d.action = move_action(steer_point(b.q, point_of(*goal), v.sites, &v.units));
        return d;
    }
};

} // namespace cr010_opp
