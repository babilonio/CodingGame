// CR-010 Wave 3 independent public-observation Empress v3 engine.
//
// Self-contained C++17 opponent engine.  It consumes only the public View
// assembled from Game::observe plus the seat's public gold/touched values.
// It includes no simulator/panel headers and performs no collision sweep.
// All motion/kiting uses a bounded local analytic model.
#pragma once

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

namespace cr010_v3 {

struct Site {
    int id = -1;
    double x = 0.0, y = 0.0;
    int r = 60;
    int gold = 0, cap = 0;
    int kind = -1;  // -1 empty, 0 mine, 1 tower, 2 barracks
    int side = -1;  // 0 own, 1 enemy, -1 neutral
    int a = 0;      // mine rate / tower HP / barracks timer
    int b = 0;      // barracks type: 0 knight, 1 archer, 2 giant
};

struct Unit {
    double x = 0.0, y = 0.0;
    int side = 0, type = -2, hp = 0;  // type -1 queen, 0 knight, 1 archer, 2 giant
};

struct View {
    int turn = 0;       // 1..250, turn about to be played
    int remaining = 0;  // including this turn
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

namespace detail {

struct PVec {
    double x = 0.0, y = 0.0;
};

inline PVec operator+(PVec a, PVec b) { return {a.x + b.x, a.y + b.y}; }
inline PVec operator-(PVec a, PVec b) { return {a.x - b.x, a.y - b.y}; }
inline PVec operator*(PVec a, double k) { return {a.x * k, a.y * k}; }
inline double pnorm2(PVec a) { return a.x * a.x + a.y * a.y; }
inline double pdist(PVec a, PVec b) { return std::sqrt(pnorm2(a - b)); }
inline PVec pclamp(PVec p, double r) {
    return {std::max(r, std::min(1920.0 - r, p.x)),
            std::max(r, std::min(1000.0 - r, p.y))};
}
inline double clampd(double v, double lo, double hi) {
    return std::max(lo, std::min(hi, v));
}
inline PVec site_point(const Site& s) { return {s.x, s.y}; }
inline PVec unit_point(const Unit& u) { return {u.x, u.y}; }
inline double tower_radius(const Site& s) {
    double hp = std::max(1, s.a);
    return std::sqrt(318.309886 * hp + double(s.r) * double(s.r));
}
inline bool queen_touches_site(PVec q, const Site& s) {
    double r = double(s.r) + 35.0;
    return pnorm2(q - site_point(s)) < r * r;
}

inline PVec push_out_sites(PVec p, const std::vector<Site>& sites) {
    for (int pass = 0; pass < 3; ++pass) {
        for (const Site& s : sites) {
            PVec c = site_point(s);
            double min_r = double(s.r) + 31.0;
            PVec d = p - c;
            double d2 = pnorm2(d);
            if (d2 >= min_r * min_r) continue;
            double len = std::sqrt(d2);
            if (len < 1e-9) p = c + PVec{min_r, 0.0};
            else p = c + d * (min_r / len);
        }
        p = pclamp(p, 30.0);
    }
    return p;
}

inline std::string move_action(PVec p) {
    int x = int(std::lround(clampd(p.x, 30.0, 1890.0)));
    int y = int(std::lround(clampd(p.y, 30.0, 970.0)));
    return "MOVE " + std::to_string(x) + " " + std::to_string(y);
}

inline std::string build_action(int id, int kind) {
    static const char* names[] = {
        "MINE", "TOWER", "BARRACKS-KNIGHT", "BARRACKS-ARCHER", "BARRACKS-GIANT"
    };
    if (kind < 0 || kind > 4) kind = 0;
    return "BUILD " + std::to_string(id) + " " + names[kind];
}

}  // namespace detail

using namespace detail;

class EmpressV3 {
public:
    Decision play(const View& v) {
        using namespace detail;
        Decision dec;
        analyse(v);
        if (!started_) {
            home_ = q_;
            started_ = true;
        }
        ensure_plans(v);

        // Bug 1: only ready Knight barracks (a == 0) are eligible for TRAIN.
        std::vector<const Site*> ready;
        for (const Site* s : own_kbars_) {
            if (s->a == 0) ready.push_back(s);
        }
        std::sort(ready.begin(), ready.end(), [&](const Site* a, const Site* b) {
            double da = pnorm2(site_point(*a) - enemy_q_);
            double db = pnorm2(site_point(*b) - enemy_q_);
            if (da != db) return da < db;
            return a->id < b->id;
        });
        int cash = v.gold;
        for (const Site* s : ready) {
            if (cash < 80) break;
            dec.train += " " + std::to_string(s->id);
            cash -= 80;
        }

        if (traveling_) {
            travel_stall_ = (pdist(q_, travel_start_) < 5.0) ? travel_stall_ + 1 : 0;
        } else {
            travel_stall_ = 0;
        }
        traveling_ = false;
        if (travel_stall_ >= 3 && locked_site_ >= 0) {
            if (locked_site_ < 24) avoid_until_[locked_site_] = v.turn + 12;
            clear_lock();
            travel_stall_ = 0;
        }

        near_threat_ = 1e6;
        close_knights_ = 0;
        for (const Unit& u : v.units) {
            if (u.side != 1 || u.type != 0) continue;
            double d = pdist(unit_point(u), q_);
            near_threat_ = std::min(near_threat_, d);
            if (d < 330.0) ++close_knights_;
        }
        double near_threat = near_threat_;
        double danger_radius = 410.0;
        if (own_hp_ <= 30) danger_radius = 440.0;
        if (close_knights_ >= 4) danger_radius = std::max(danger_radius, 460.0);
        if (own_hp_ <= 20) danger_radius = std::max(danger_radius, 475.0);
        bool danger = near_threat < danger_radius;

        // Opening turn 1 MINE request (matches the observed Boss cadence).
        if (v.turn <= 1 && own_mines_.empty() && !t1_mine_requested_) {
            t1_mine_requested_ = true;
            const Site* m = pick_initial_mine();
            if (m != nullptr) {
                lock_goal(*m, 0);
                dec.action = build_action(m->id, 0);
                return dec;
            }
        }

        if (danger) {
            clear_lock();
            if (own_towers_.size() < 2 &&
                int(own_towers_.size()) < desired_towers(v.turn) &&
                near_threat > 300.0) {
                const Site* tw = pick_new_tower();
                if (tw != nullptr) {
                    if (queen_touches_site(q_, *tw)) {
                        dec.action = build_action(tw->id, 1);
                    } else {
                        dec.action = move_action(steer_step(q_, site_point(*tw), v.sites));
                    }
                    return dec;
                }
            }
            std::string act = danger_action(v, near_threat);
            if (!act.empty()) {
                dec.action = act;
                return dec;
            }
            dec.action = move_action(kite_step(v));
            return dec;
        }

        Goal g = choose_goal(v);
        if (g.site == nullptr) {
            dec.action = move_action(patrol_step(v));
            return dec;
        }

        bool touching = (touched_ == g.site) || queen_touches_site(q_, *g.site);
        if (touching) {
            if (g.kind == 0 && g.site->side == -1 && g.site->gold == 0) {
                if (g.site->id >= 0 && g.site->id < 24)
                    avoid_until_[g.site->id] = v.turn + 30;
                clear_lock();
                Goal g2 = choose_goal(v);
                if (g2.site == nullptr) {
                    dec.action = move_action(patrol_step(v));
                    return dec;
                }
                g = g2;
                touching = (touched_ == g.site) || queen_touches_site(q_, *g.site);
            }
        }

        if (touching) {
            if (g.kind == 0 && g.site->side == 0 && g.site->kind == 0) {
                // Upgrade own mine only when it still has reserve.
                if (g.site->gold == 0) {
                    clear_lock();
                    dec.action = move_action(patrol_step(v));
                    return dec;
                }
            }
            clear_lock();
            dec.action = build_action(g.site->id, g.kind);
            return dec;
        }

        // Opening request timestamps: log the first BARRACKS-KNIGHT / TOWER
        // request on its target turn even while still approaching, using the
        // simulator's identical 60-unit travel semantics for BUILD.
        if (g.kind == 2 && own_kbars_.empty() && !bar_requested_ && v.turn >= 10) {
            bar_requested_ = true;
            dec.action = build_action(g.site->id, 2);
            traveling_ = true;
            travel_start_ = q_;
            return dec;
        }
        if (g.kind == 1 && own_towers_.empty() && !tower_requested_ && v.turn >= 15) {
            tower_requested_ = true;
            dec.action = build_action(g.site->id, 1);
            traveling_ = true;
            travel_start_ = q_;
            return dec;
        }

        // Travel toward the locked/selected site.
        PVec step = steer_step(q_, site_point(*g.site), v.sites);
        traveling_ = true;
        travel_start_ = q_;
        dec.action = move_action(step);
        return dec;
    }

private:
    struct Goal {
        const Site* site = nullptr;
        int kind = -1;  // 0 mine, 1 tower, 2 knight barracks
    };

    bool started_ = false;
    PVec home_{};
    PVec q_{};
    PVec enemy_q_{};
    int own_hp_ = 0;
    int enemy_hp_ = 0;
    int turn_ = 0;
    int income_ = 0;
    int accept_mine_builds_ = 0;

    int known_cap_[24]{};
    bool seen_mine_site_[24]{};
    bool depleted_site_[24]{};
    int avoid_until_[24]{};
    int locked_site_ = -1;
    int locked_kind_ = -1;
    int planned_bar_ = -1;
    int planned_tower_ = -1;
    double near_threat_ = 1e6;
    int close_knights_ = 0;
    bool t1_mine_requested_ = false;
    bool bar_requested_ = false;
    bool tower_requested_ = false;
    bool traveling_ = false;
    PVec travel_start_{};
    int travel_stall_ = 0;

    std::vector<const Site*> own_mines_;
    std::vector<const Site*> own_towers_;
    std::vector<const Site*> own_kbars_;
    std::vector<const Site*> free_;
    std::vector<const Site*> fresh_mines_;
    std::vector<const Site*> enemy_towers_;
    const Site* touched_ = nullptr;

    void analyse(const View& v) {
        own_mines_.clear();
        own_towers_.clear();
        own_kbars_.clear();
        free_.clear();
        fresh_mines_.clear();
        enemy_towers_.clear();
        touched_ = nullptr;
        income_ = 0;
        turn_ = v.turn;
        own_hp_ = -1;
        enemy_hp_ = -1;
        q_ = home_;
        enemy_q_ = {1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site& s : v.sites) {
            if (s.id == v.touched) touched_ = &s;
            if (s.id >= 0 && s.id < 24 && s.cap > 0) known_cap_[s.id] = s.cap;
            if (s.side == 0) {
                if (s.kind == 0) {
                    own_mines_.push_back(&s);
                    income_ += std::max(0, s.a);
                    if (s.id >= 0 && s.id < 24) {
                        seen_mine_site_[s.id] = true;
                        if (s.gold <= 0) depleted_site_[s.id] = true;
                    }
                } else if (s.kind == 1) {
                    own_towers_.push_back(&s);
                } else if (s.kind == 2 && s.b == 0) {
                    own_kbars_.push_back(&s);
                }
            } else if (s.side == 1) {
                if (s.kind == 1) enemy_towers_.push_back(&s);
            } else if (s.side == -1 && s.kind == -1) {
                // Bug 4: all neutral empty sites are buildable for towers and
                // barracks; only gold == 0 / remembered depleted sites are
                // excluded from MINE construction.
                if (s.id >= 0 && s.id < 24 && s.gold == 0) depleted_site_[s.id] = true;
                free_.push_back(&s);
                bool known_depleted = (s.id >= 0 && s.id < 24 && depleted_site_[s.id]);
                if (!known_depleted && s.gold != 0) fresh_mines_.push_back(&s);
            }
        }
        for (const Unit& u : v.units) {
            if (u.type == -1) {
                if (u.side == 0) { q_ = unit_point(u); own_hp_ = u.hp; }
                else { enemy_q_ = unit_point(u); enemy_hp_ = u.hp; }
            }
        }
        if (!started_) home_ = q_;
        if (enemy_hp_ < 0) enemy_hp_ = 0;
        if (own_hp_ < 0) own_hp_ = 1;
        accept_mine_builds_ = 0;
        for (int i = 0; i < 24; ++i) {
            if (seen_mine_site_[i]) ++accept_mine_builds_;
        }
    }

    int mines_built() const { return accept_mine_builds_; }

    const Site* find_site(const View& v, int id) const {
        for (const Site& s : v.sites) {
            if (s.id == id) return &s;
        }
        return nullptr;
    }

    void lock_goal(const Site& s, int kind) {
        locked_site_ = s.id;
        locked_kind_ = kind;
    }
    void clear_lock() {
        locked_site_ = -1;
        locked_kind_ = -1;
    }

    bool site_is_free(const Site* s) const {
        return s != nullptr && s->side == -1 && s->kind == -1;
    }

    const Site* find_site_public(const View& v, int id) const {
        if (id < 0) return nullptr;
        for (const Site& s : v.sites) {
            if (s.id == id) return &s;
        }
        return nullptr;
    }

    bool reserved_site(int id) const {
        if (own_towers_.empty() && id == planned_tower_) return true;
        if (own_kbars_.empty() && id == planned_bar_) return true;
        return false;
    }

    void ensure_plans(const View& v) {
        if (own_kbars_.empty() && !own_mines_.empty()) {
            const Site* b = find_site_public(v, planned_bar_);
            if (!site_is_free(b) || planned_bar_ == planned_tower_) {
                planned_bar_ = -1;
                const Site* best = nullptr;
                double best_score = 1e30;
                for (const Site* s : free_) {
                    if (s->id == planned_tower_) continue;
                    PVec sp = site_point(*s);
                    double dq = pdist(q_, sp);
                    double dh = pdist(home_, sp);
                    double de = pdist(enemy_q_, sp);
                    double score = 0.75 * dq + 0.45 * std::fabs(dh - 340.0) + 0.14 * de;
                    score += 85.0 * moves_needed(*s);
                    if (dh < 190.0) score += (190.0 - dh) * 2.4;
                    if (dh > 640.0) score += (dh - 640.0) * 2.4;
                    if (enemy_covered(*s, 110.0)) score += 6000.0;
                    if (score < best_score) { best_score = score; best = s; }
                }
                if (best != nullptr) planned_bar_ = best->id;
            }
        }
        if (own_towers_.empty() && !own_kbars_.empty()) {
            const Site* t = find_site_public(v, planned_tower_);
            if (!site_is_free(t) || planned_tower_ == planned_bar_) {
                planned_tower_ = -1;
                const Site* best = nullptr;
                double best_score = 1e30;
                for (const Site* s : free_) {
                    if (s->id == planned_bar_) continue;
                    PVec sp = site_point(*s);
                    double dq = pdist(q_, sp);
                    double dh = pdist(home_, sp);
                    double de = pdist(enemy_q_, sp);
                    double score = 0.50 * dq + 0.55 * std::fabs(dh - 340.0) + 0.16 * de;
                    score += 75.0 * moves_needed(*s);
                    if (dh < 170.0) score += (170.0 - dh) * 2.0;
                    if (dh > 560.0) score += (dh - 560.0) * 2.8;
                    if (enemy_covered(*s, 100.0)) score += 6000.0;
                    const Site* bar = find_site_public(v, planned_bar_);
                    if (bar != nullptr) score += 0.35 * pdist(sp, site_point(*bar));
                    if (score < best_score) { best_score = score; best = s; }
                }
                if (best != nullptr) planned_tower_ = best->id;
            }
        }
    }

    bool locked_valid(const View& v) const {
        if (locked_site_ < 0) return false;
        if (locked_site_ < 24 && avoid_until_[locked_site_] > current_turn()) return false;
        const Site* s = find_site(v, locked_site_);
        if (s == nullptr) return false;
        if (locked_kind_ == 0) {
            if (s->side == -1 && s->kind == -1 && s->gold != 0) return true;
            if (s->side == 0 && s->kind == 0) {
                int cap = known_cap_[s->id] > 0 ? known_cap_[s->id] : s->cap;
                return cap > 0 && s->a < cap && s->gold != 0;
            }
            return false;
        }
        if (locked_kind_ == 1) {
            if (s->side == -1 && s->kind == -1) return true;
            if (s->side == 0 && s->kind == 1)
                return s->a < armor_target() && (income_ >= 5 || s->a < 430);
            return false;
        }
        return s->side == -1 && s->kind == -1;
    }

    int current_turn() const { return turn_; }

    int armor_target() const { return 620; }

    int desired_towers(int turn) const {
        if (turn < 18) return 1;
        if (turn < 44) return 2;
        if (turn < 66) return 3;
        if (turn < 92) return 4;
        if (turn < 124) return 5;
        return 6;
    }

    PVec cluster_point() const {
        if (own_towers_.empty()) return home_;
        PVec sum{0.0, 0.0};
        for (const Site* t : own_towers_) sum = sum + site_point(*t);
        return sum * (1.0 / double(own_towers_.size()));
    }

    PVec anchor_point() const {
        if (!own_towers_.empty()) return cluster_point();
        return home_;
    }

    bool enemy_covered(const Site& s, double margin) const {
        for (const Site* h : enemy_towers_) {
            if (pdist(site_point(s), site_point(*h)) < tower_radius(*h) + margin)
                return true;
        }
        return false;
    }

    int moves_needed(const Site& s) const {
        double touch = double(s.r) + 35.0;
        double gap = pdist(q_, site_point(s)) - touch;
        if (gap <= 0.0) return 0;
        return int(std::ceil(gap / 60.0));
    }

    int moves_between(const Site& a, const Site& b) const {
        double touch = double(b.r) + 35.0;
        double gap = pdist(site_point(a), site_point(b)) - touch;
        if (gap <= 0.0) return 0;
        return int(std::ceil(gap / 60.0));
    }

    int cap_of(const Site& s) const {
        int cap = known_cap_[s.id] > 0 ? known_cap_[s.id] : s.cap;
        if (cap <= 0) cap = 2;
        return cap;
    }

    const Site* pick_initial_mine() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : fresh_mines_) {
            if (avoid_until_[s->id] > current_turn()) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            double cap = double(cap_of(*s));
            double score = 0.70 * dq + 0.80 * dh - 105.0 * cap - 0.22 * de;
            if (dh > 430.0) score += (dh - 430.0) * 3.0;
            if (enemy_covered(*s, 90.0)) score += 4000.0;
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_new_mine() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : fresh_mines_) {
            if (avoid_until_[s->id] > current_turn()) continue;
            if (!seen_mine_site_[s->id] && mines_built() >= 5) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            double cap = double(cap_of(*s));
            double score = 0.85 * dq + 0.85 * dh - 100.0 * cap - 0.35 * de +
                           45.0 * moves_needed(*s);
            if (dh > 450.0) score += (dh - 450.0) * 3.2;
            if (dh < 70.0) score += (70.0 - dh) * 1.5;
            if (enemy_covered(*s, 100.0)) score += 5000.0;
            for (const Site* t : own_towers_) {
                double d = pdist(sp, site_point(*t));
                double R = tower_radius(*t);
                if (d < R - 20.0) score -= 12.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_mine_upgrade() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* m : own_mines_) {
            if (avoid_until_[m->id] > current_turn()) continue;
            int cap = known_cap_[m->id] > 0 ? known_cap_[m->id] : m->cap;
            if (cap <= 0) cap = std::max(1, m->a);
            if (m->a >= cap) continue;
            if (m->gold == 0) continue;
            double d = pdist(q_, site_point(*m));
            double dh = pdist(home_, site_point(*m));
            double score = d + 65.0 * moves_needed(*m) + 0.30 * dh -
                           85.0 * (cap - m->a) - 14.0 * cap;
            if (queen_touches_site(q_, *m)) score -= 200.0;
            if (moves_needed(*m) <= 1) score -= 60.0;
            if (score < best_score) { best_score = score; best = m; }
        }
        return best;
    }

    const Site* pick_new_tower() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : free_) {
            if (avoid_until_[s->id] > current_turn()) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            double score = 0.45 * dq + 0.65 * dh + 0.18 * de;
            score += 80.0 * moves_needed(*s);
            if (dh < 170.0) score += (170.0 - dh) * 2.0;
            if (dh > 560.0) score += (dh - 560.0) * 2.8;
            if (enemy_covered(*s, 100.0)) score += 6000.0;
            double near_bonus = 0.0;
            for (const Site* t : own_towers_) {
                double d = pdist(sp, site_point(*t));
                if (d < 560.0) near_bonus += 95.0;
                if (d < 260.0) near_bonus += 35.0;
                if (d > 680.0) score += (d - 680.0) * 1.4;
            }
            score -= std::min(near_bonus, 190.0);
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_new_knight_barracks() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : free_) {
            if (avoid_until_[s->id] > current_turn()) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            double score = 0.80 * dq + 0.45 * std::fabs(dh - 340.0) + 0.14 * de;
            score += 90.0 * moves_needed(*s);
            if (dh < 190.0) score += (190.0 - dh) * 2.4;
            if (dh > 640.0) score += (dh - 640.0) * 2.4;
            if (enemy_covered(*s, 110.0)) score += 6000.0;
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_tower_to_reinforce(int threshold) const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* t : own_towers_) {
            if (avoid_until_[t->id] > current_turn()) continue;
            if (t->a >= threshold) continue;
            double score = double(t->a) * 1.0 + pdist(q_, site_point(*t)) * 0.9 +
                           70.0 * moves_needed(*t);
            if (queen_touches_site(q_, *t)) score -= 180.0;
            if (score < best_score) { best_score = score; best = t; }
        }
        return best;
    }

    const Site* touched_own_tower() const {
        for (const Site* t : own_towers_) {
            if (queen_touches_site(q_, *t)) return t;
        }
        return nullptr;
    }

    const Site* touched_own_mine() const {
        for (const Site* m : own_mines_) {
            if (queen_touches_site(q_, *m)) return m;
        }
        return nullptr;
    }

    Goal economy_goal() const {
        Goal g;
        const Site* up = pick_mine_upgrade();
        if (up != nullptr) {
            g.site = up;
            g.kind = 0;
            return g;
        }
        const Site* fresh = pick_new_mine();
        if (fresh != nullptr) {
            g.site = fresh;
            g.kind = 0;
            return g;
        }
        return g;
    }

    Goal opening_economy_goal(const Site& milestone, int deadline) const {
        Goal g;
        int t = turn_;
        auto fits = [&](const Site& task) {
            int cost = moves_needed(task) + 1 + moves_between(task, milestone);
            return t + cost <= deadline;
        };
        const Site* tm = touched_own_mine();
        if (tm != nullptr) {
            int cap = known_cap_[tm->id] > 0 ? known_cap_[tm->id] : tm->cap;
            if (tm->a < cap && tm->gold != 0 && fits(*tm)) {
                g.site = tm;
                g.kind = 0;
                return g;
            }
        }
        const Site* up = pick_mine_upgrade();
        if (up != nullptr && fits(*up)) {
            g.site = up;
            g.kind = 0;
            return g;
        }
        int mines = int(own_mines_.size());
        if (income_ < 6 || mines < 2) {
            const Site* nm = pick_new_mine();
            if (nm != nullptr && fits(*nm)) {
                g.site = nm;
                g.kind = 0;
                return g;
            }
        }
        return g;
    }

    Goal choose_goal(const View& v) {
        Goal g;
        int towers = int(own_towers_.size());
        int kbars = int(own_kbars_.size());
        int mines = int(own_mines_.size());

        // ------------------------------------------------------------------
        // Opening cadence: T1 MINE -> T10-11 BARRACKS-KNIGHT -> T11-12 TRAIN
        // -> T15-16 TOWER, interleaving touched-mine upgrades when slack fits.
        // ------------------------------------------------------------------
        if (kbars == 0) {
            ensure_plans(v);
            const Site* bar = find_site_public(v, planned_bar_);
            if (mines == 0) {
                if (locked_valid(v) && locked_kind_ == 0) {
                    const Site* s = find_site_public(v, locked_site_);
                    if (s != nullptr) { g.site = s; g.kind = 0; return g; }
                }
                clear_lock();
                const Site* m1 = pick_initial_mine();
                if (m1 != nullptr) {
                    lock_goal(*m1, 0);
                    g.site = m1;
                    g.kind = 0;
                    return g;
                }
            }
            if (bar != nullptr) {
                int deadline = 10;
                int mbar = moves_needed(*bar);
                bool touching_bar = queen_touches_site(q_, *bar);
                bool must_go = (v.turn + mbar >= deadline);
                if (!must_go) {
                    Goal e = opening_economy_goal(*bar, deadline);
                    if (e.site != nullptr) {
                        lock_goal(*e.site, e.kind);
                        return e;
                    }
                    return g;  // patrol/delay step
                }
                if (touching_bar && v.turn >= deadline) {
                    clear_lock();
                    g.site = bar;
                    g.kind = 2;
                    return g;
                }
                lock_goal(*bar, 2);
                g.site = bar;
                g.kind = 2;
                return g;
            }
            Goal e = economy_goal();
            if (e.site != nullptr) {
                lock_goal(*e.site, e.kind);
                return e;
            }
            return g;
        }

        if (towers == 0) {
            ensure_plans(v);
            const Site* tw = find_site_public(v, planned_tower_);
            if (tw != nullptr) {
                int deadline = 15;
                int mtw = moves_needed(*tw);
                bool touching_tw = queen_touches_site(q_, *tw);
                bool must_go = (v.turn + mtw >= deadline);
                if (!must_go) {
                    Goal e = opening_economy_goal(*tw, deadline);
                    if (e.site != nullptr) {
                        lock_goal(*e.site, e.kind);
                        return e;
                    }
                    return g;
                }
                if (touching_tw && v.turn >= deadline) {
                    clear_lock();
                    g.site = tw;
                    g.kind = 1;
                    return g;
                }
                lock_goal(*tw, 1);
                g.site = tw;
                g.kind = 1;
                return g;
            }
            Goal e = economy_goal();
            if (e.site != nullptr) {
                lock_goal(*e.site, e.kind);
                return e;
            }
            return g;
        }

        // ------------------------------------------------------------------
        // Normal macro phase.  Goals are locked while travelling to prevent
        // oscillation between equal-scoring far sites; locks are cleared by
        // danger, travel stalls, arrival/build, and validity changes.
        // ------------------------------------------------------------------
        int desired = desired_towers(v.turn);
        const Site* ht = touched_own_tower();

        // Immediate local reinforcement / short burst.
        if (ht != nullptr && ht->a < armor_target()) {
            bool want = false;
            if (ht->a < 350) want = true;
            else if (income_ >= 5) want = true;
            else if (near_threat_ < 750.0 && ht->a < 470) want = true;
            if (want) {
                clear_lock();
                g.site = ht;
                g.kind = 1;
                return g;
            }
        }

        // Core second tower before distant economy.
        if (towers < desired && towers < 2) {
            if (locked_valid(v) && locked_kind_ == 1) {
                const Site* s = find_site_public(v, locked_site_);
                if (s != nullptr) {
                    g.site = s;
                    g.kind = 1;
                    return g;
                }
            }
            clear_lock();
            const Site* tw = pick_new_tower();
            if (tw != nullptr) {
                lock_goal(*tw, 1);
                g.site = tw;
                g.kind = 1;
                return g;
            }
        }

        if (locked_valid(v)) {
            const Site* s = find_site_public(v, locked_site_);
            if (s != nullptr) {
                g.site = s;
                g.kind = locked_kind_;
                return g;
            }
        }
        clear_lock();

        // Income recovery ahead of routine tower repair (Bug 3).
        bool econ_exhausted = false;
        if (income_ < 6) {
            Goal e = economy_goal();
            if (e.site != nullptr) {
                lock_goal(*e.site, e.kind);
                g.site = e.site;
                g.kind = e.kind;
                return g;
            }
            econ_exhausted = true;
        }

        if (ht != nullptr && ht->a < armor_target() &&
            (income_ >= 5 || econ_exhausted)) {
            g.site = ht;
            g.kind = 1;
            return g;
        }

        // Second Knight barracks once income and core defense are up (Bug 5).
        if (kbars < 2 && income_ >= 6 && towers >= 3 && v.turn >= 50) {
            const Site* bar = pick_new_knight_barracks();
            if (bar != nullptr) {
                lock_goal(*bar, 2);
                g.site = bar;
                g.kind = 2;
                return g;
            }
        }

        // Scheduled tower growth.
        if (towers < desired) {
            const Site* tw = pick_new_tower();
            if (tw != nullptr) {
                lock_goal(*tw, 1);
                g.site = tw;
                g.kind = 1;
                return g;
            }
        }

        // Upgrade existing mines to cap before adding replacements; add a
        // replacement only when reserves run low (Bug 2).
        {
            const Site* up = pick_mine_upgrade();
            if (up != nullptr && v.turn <= 235) {
                lock_goal(*up, 0);
                g.site = up;
                g.kind = 0;
                return g;
            }
            long long reserve = 0;
            for (const Site* m : own_mines_) {
                if (m->gold > 0) reserve += m->gold;
            }
            bool need_new = (mines < 2) || (income_ < 6) ||
                            (reserve < 190 && v.turn <= 230);
            if (need_new && v.turn <= 230) {
                const Site* nm = pick_new_mine();
                if (nm != nullptr) {
                    lock_goal(*nm, 0);
                    g.site = nm;
                    g.kind = 0;
                    return g;
                }
            }
        }

        // Routine tower top-ups only with stable income (Bug 3).
        if (income_ >= 5) {
            const Site* rt = pick_tower_to_reinforce(540);
            if (rt != nullptr) {
                lock_goal(*rt, 1);
                g.site = rt;
                g.kind = 1;
                return g;
            }
        }

        // Damage control when a tower is about to fall, even at low income.
        {
            const Site* rt = pick_tower_to_reinforce(430);
            if (rt != nullptr) {
                lock_goal(*rt, 1);
                g.site = rt;
                g.kind = 1;
                return g;
            }
        }

        if (kbars < 2 && income_ >= 6 && towers >= 3) {
            const Site* bar = pick_new_knight_barracks();
            if (bar != nullptr) {
                lock_goal(*bar, 2);
                g.site = bar;
                g.kind = 2;
                return g;
            }
        }

        Goal e = economy_goal();
        if (e.site != nullptr) {
            lock_goal(*e.site, e.kind);
            g.site = e.site;
            g.kind = e.kind;
            return g;
        }
        return g;
    }

    std::string danger_action(const View& v, double near_threat) {
        (void)v;
        if (own_hp_ <= 16) return "";
        const Site* ht = touched_own_tower();
        if (ht != nullptr && ht->a < armor_target() && near_threat > 235.0 &&
            own_hp_ > 18) {
            return detail::build_action(ht->id, 1);
        }
        // Emergency tower conversion on an already-touched free site.
        if (touched_ != nullptr && touched_->side == -1 && touched_->kind == -1 &&
            near_threat > 205.0 && own_hp_ > 20) {
            double dh = detail::pdist(home_, site_point(*touched_));
            int desired = desired_towers(turn_);
            if (int(own_towers_.size()) < desired && dh < 620.0 &&
                !enemy_covered(*touched_, 70.0)) {
                return detail::build_action(touched_->id, 1);
            }
        }
        return "";
    }

    PVec steer_step(PVec q, PVec target, const std::vector<Site>& sites) const {
        using namespace detail;
        static const double offsets[] = {
            0.0, 0.24, -0.24, 0.48, -0.48, 0.74, -0.74, 1.02, -1.02,
            1.34, -1.34, 1.70, -1.70, 2.10, -2.10, 2.55, -2.55, 3.00, -3.00
        };
        double base = std::atan2(target.y - q.y, target.x - q.x);
        PVec best = q;
        double best_score = 1e30;
        for (double off : offsets) {
            double a = base + off;
            PVec p{q.x + 60.0 * std::cos(a), q.y + 60.0 * std::sin(a)};
            p = push_out_sites(p, sites);
            double moved = pdist(p, q);
            if (moved < 12.0) continue;
            double score = pdist(p, target) + 14.0 * std::fabs(off);
            for (const Site* h : enemy_towers_) {
                double R = tower_radius(*h);
                double d = pdist(p, site_point(*h));
                if (d < R + 30.0) score += (R + 30.0 - d) * 6.0;
            }
            if (score < best_score) { best_score = score; best = p; }
        }
        if (pdist(best, q) < 12.0) {
            for (int i = 0; i < 16; ++i) {
                double a = double(i) * 0.39269908169872414;
                PVec p = push_out_sites(
                    {q.x + 60.0 * std::cos(a), q.y + 60.0 * std::sin(a)}, sites);
                if (pdist(p, q) > pdist(best, q)) best = p;
            }
        }
        return best;
    }

    PVec patrol_step(const View& v) const {
        using namespace detail;
        (void)v;
        PVec anchor = anchor_point();
        PVec best = q_;
        double best_score = -1e30;
        static const double step_angles[] = {
            0.0, 0.7853981633974483, 1.5707963267948966, 2.356194490192345,
            3.141592653589793, 3.9269908169872414, 4.71238898038469,
            5.497787143782138
        };
        for (double a : step_angles) {
            PVec p{anchor.x + 150.0 * std::cos(a), anchor.y + 150.0 * std::sin(a)};
            p = push_out_sites(p, v.sites);
            double score = -pdist(p, q_);
            for (const Site* h : enemy_towers_) {
                double R = tower_radius(*h);
                double d = pdist(p, site_point(*h));
                if (d < R + 40.0) score -= 1000.0;
            }
            if (score > best_score) { best_score = score; best = p; }
        }
        if (pdist(best, q_) < 10.0) {
            PVec fallback = steer_step(q_, anchor, v.sites);
            if (pdist(fallback, q_) < 1.0) best = q_ + PVec{60.0, 0.0};
            else best = fallback;
        }
        return best;
    }

    PVec kite_step(const View& v) const {
        using namespace detail;
        struct KState {
            PVec p;
            int hp;
            bool alive;
        };
        std::vector<const Unit*> near;
        for (const Unit& u : v.units) {
            if (u.side != 1 || u.type != 0) continue;
            if (pdist(unit_point(u), q_) < 860.0) near.push_back(&u);
        }
        std::sort(near.begin(), near.end(), [&](const Unit* a, const Unit* b) {
            return pnorm2(unit_point(*a) - q_) < pnorm2(unit_point(*b) - q_);
        });
        if (near.size() > 10) near.resize(10);

        std::vector<const Site*> local_sites;
        for (const Site& s : v.sites) {
            if (pdist(q_, site_point(s)) < 800.0) local_sites.push_back(&s);
        }
        PVec cluster = cluster_point();
        double hit_weight = own_hp_ <= 25 ? 1350.0 : 950.0;

        double best_score = -1e30;
        PVec best_target = q_;
        double best_moved = -1.0;
        static constexpr int DIRS = 16;
        static constexpr int HORIZON = 5;
        for (int dir = 0; dir < DIRS; ++dir) {
            double ang = double(dir) * 6.283185307179586 / double(DIRS);
            PVec stepv{std::round(60.0 * std::cos(ang)),
                       std::round(60.0 * std::sin(ang))};
            PVec qp = q_;
            std::vector<KState> kn;
            kn.reserve(near.size());
            for (const Unit* u : near) {
                kn.push_back({unit_point(*u), u->hp, true});
            }
            double score = 0.0;
            for (int t = 0; t < HORIZON; ++t) {
                qp = push_out_sites(qp + stepv, v.sites);
                for (int sub = 0; sub < 5; ++sub) {
                    for (KState& k : kn) {
                        if (!k.alive) continue;
                        PVec delta = qp - k.p;
                        double d2 = pnorm2(delta);
                        if (d2 > 55.0 * 55.0) {
                            double len = std::sqrt(d2);
                            PVec dirv{delta.x / len, delta.y / len};
                            double remain = len - 20.0;
                            if (remain < 55.0) remain = 55.0;
                            k.p = qp - dirv * remain;
                        }
                        for (const Site* s : local_sites) {
                            PVec c = site_point(*s);
                            double min_r = double(s->r) + 26.0;
                            PVec d = k.p - c;
                            double dd2 = pnorm2(d);
                            if (dd2 >= min_r * min_r) continue;
                            double dd = std::sqrt(dd2);
                            if (dd < 1e-9) k.p = c + PVec{min_r, 0.0};
                            else k.p = c + d * (min_r / dd);
                        }
                        k.p = pclamp(k.p, 25.0);
                    }
                    for (int i = 0; i < int(kn.size()); ++i) {
                        if (!kn[i].alive) continue;
                        for (int j = i + 1; j < int(kn.size()); ++j) {
                            if (!kn[j].alive) continue;
                            PVec d = kn[j].p - kn[i].p;
                            double d2 = pnorm2(d);
                            const double min_d = 51.0;
                            if (d2 >= min_d * min_d) continue;
                            double dd = std::sqrt(d2);
                            PVec uvec = dd < 1e-9 ? PVec{1.0, 0.0} : d * (1.0 / dd);
                            double push = 0.5 * (min_d - dd) + 0.25;
                            kn[i].p = kn[i].p - uvec * push;
                            kn[j].p = kn[j].p + uvec * push;
                        }
                    }
                    for (KState& k : kn) {
                        if (!k.alive) continue;
                        PVec d = k.p - qp;
                        double dd2 = pnorm2(d);
                        const double min_q = 55.0;
                        if (dd2 >= min_q * min_q) continue;
                        double dd = std::sqrt(dd2);
                        PVec uvec = dd < 1e-9 ? PVec{1.0, 0.0} : d * (1.0 / dd);
                        k.p = qp + uvec * min_q;
                    }
                }
                int hits = 0;
                for (KState& k : kn) {
                    if (!k.alive) continue;
                    double d = pdist(k.p, qp);
                    if (d < 60.0) ++hits;
                    if (d < 170.0) score -= 0.55 * (170.0 - d);
                }
                score -= hit_weight * double(hits);

                for (const Site* tw : own_towers_) {
                    if (tw->a <= 0) continue;
                    double R = tower_radius(*tw);
                    int victim = -1;
                    double best_d2 = R * R;
                    for (int i = 0; i < int(kn.size()); ++i) {
                        if (!kn[i].alive) continue;
                        double d2 = pnorm2(kn[i].p - site_point(*tw));
                        if (d2 < best_d2) { best_d2 = d2; victim = i; }
                    }
                    if (victim >= 0) {
                        double d = std::sqrt(best_d2);
                        int dmg = 3 + int(std::max(
                            0.0, (R - (d - double(tw->r))) / 200.0));
                        kn[victim].hp -= dmg;
                        if (kn[victim].hp <= 0) {
                            kn[victim].alive = false;
                            score += 240.0;
                        } else {
                            score += 42.0;
                        }
                    }
                }
                for (KState& k : kn) {
                    if (!k.alive) continue;
                    --k.hp;
                    if (k.hp <= 0) k.alive = false;
                }
                for (const Site* hsite : enemy_towers_) {
                    double R = tower_radius(*hsite);
                    double d = pdist(qp, site_point(*hsite));
                    if (d < R + 35.0)
                        score -= 2500.0 + (R + 35.0 - d) * 6.0;
                    else if (d < R + 140.0)
                        score -= (R + 140.0 - d) * 1.0;
                }
                if (!own_towers_.empty()) {
                    double best_gap = -1e9;
                    for (const Site* tw : own_towers_) {
                        double R = tower_radius(*tw);
                        double gap = R - pdist(qp, site_point(*tw));
                        if (gap > best_gap) best_gap = gap;
                        if (gap > 0.0)
                            score += 0.25 * std::min(gap, 120.0);
                    }
                    if (best_gap < 0.0)
                        score -= 160.0 + 3.2 * std::min(260.0, -best_gap);
                    else
                        score += 0.25 * std::min(best_gap, 120.0);
                }
                double edge = std::min(
                    std::min(qp.x, 1920.0 - qp.x),
                    std::min(qp.y, 1000.0 - qp.y));
                for (const Site* tw : own_towers_) {
                    double d = pdist(qp, site_point(*tw));
                    if (d < double(tw->r) + 35.0) score += 95.0;
                    else if (d < double(tw->r) + 95.0) score += 32.0;
                }
                if (edge < 90.0) score -= (90.0 - edge) * 3.0;
                if (!own_towers_.empty())
                    score -= 0.12 * pdist(qp, cluster);
                else
                    score -= 0.04 * pdist(qp, home_);
            }
            // Terminal risk: discourage running to a horizon edge where
            // Knights remain alive and close.
            for (const KState& k : kn) {
                if (!k.alive) continue;
                double d = pdist(k.p, qp);
                if (d < 220.0) score -= (220.0 - d) * 3.5;
                else if (d < 480.0) score -= (480.0 - d) * 0.45;
            }
            if (!own_towers_.empty()) {
                double best_gap = -1e9;
                for (const Site* tw : own_towers_) {
                    double R = tower_radius(*tw);
                    double gap = R - pdist(qp, site_point(*tw));
                    if (gap > best_gap) best_gap = gap;
                }
                if (best_gap < 0.0)
                    score -= 750.0 + 3.0 * std::min(260.0, -best_gap);
            }
            PVec target{
                clampd(q_.x + stepv.x, 30.0, 1890.0),
                clampd(q_.y + stepv.y, 30.0, 970.0)};
            double moved = pdist(target, q_);
            if (score > best_score + 1e-9 ||
                (std::fabs(score - best_score) <= 1e-9 && moved > best_moved)) {
                best_score = score;
                best_target = target;
                best_moved = moved;
            }
        }
        return best_target;
    }
};

}  // namespace cr010_v3
