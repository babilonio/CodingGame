// CR-010 Wave 2 independent public-observation Empress engine (empress_v2).
//
// Self-contained C++17 opponent engine.  It consumes only the public View
// assembled from royale::Game::observe plus the seat's public gold/touched
// values.  It does not include cr008/panel.hpp, cr009/panel.hpp, sim.hpp or
// call royale::sweep; all motion/kiting logic is a local analytic prediction.
//
// Behavioural target is the observed Empress Boss family:
//   * T1 MINE -> T10 BARRACKS-KNIGHT -> T11 TRAIN -> T15 TOWER opening
//   * Knight-only production (0 Archer / 0 Giant requests)
//   * overlapping tower fortress reinforced in bursts around the home side
//   * sustained T181+ Knight cadence instead of mid/late economic collapse
#pragma once

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

namespace cr010_v2 {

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
inline PVec ptowards(PVec a, PVec b, double d) {
    PVec delta = b - a;
    double len = std::sqrt(pnorm2(delta));
    if (len < d) return b;
    if (len < 1e-9) return a;
    return a + delta * (d / len);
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

template <class SiteList>
inline PVec push_out_sites_vec(PVec p, const SiteList& sites) {
    for (int pass = 0; pass < 3; ++pass) {
        for (const Site* s : sites) {
            PVec c = site_point(*s);
            double min_r = double(s->r) + 31.0;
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
    return "BUILD " + std::to_string(id) + " " + names[kind];
}

class EmpressV2 {
public:
    Decision play(const View& v) {
        Decision dec;
        analyse(v);

        if (!started_) {
            home_ = q_;
            started_ = true;
        }
        if (traveling_) {
            travel_stall_ =
                (pdist(q_, travel_start_) < 5.0) ? travel_stall_ + 1 : 0;
        } else {
            travel_stall_ = 0;
        }
        traveling_ = false;

        // Train every ready Knight barracks whenever gold allows.
        std::vector<const Site*> ready = qbars_;
        std::sort(ready.begin(), ready.end(), [&](const Site* a, const Site* b) {
            return pnorm2(site_point(*a) - enemy_q_) <
                   pnorm2(site_point(*b) - enemy_q_);
        });
        int cash = v.gold;
        for (const Site* s : ready) {
            if (cash < 80) break;
            dec.train += " " + std::to_string(s->id);
            cash -= 80;
        }

        const Site* touched = touched_;
        double near_knight = 1e6;
        int close_knights = 0;
        for (const Unit& u : v.units) {
            if (u.side == 1 && u.type == 0) {
                double d = pdist(unit_point(u), q_);
                near_knight = std::min(near_knight, d);
                if (d < 330.0) ++close_knights;
            }
        }
        double danger_radius = own_hp_ <= 30 ? 430.0 : 405.0;
        if (close_knights >= 4) danger_radius = std::max(danger_radius, 445.0);
        bool danger = near_knight < danger_radius;

        Goal goal = choose_goal(v, touched);
        if (goal.site == nullptr) {
            PVec anchor = anchor_point();
            dec.action = move_action(steer_step(q_, anchor, v.sites));
            return dec;
        }
        bool touching_goal =
            touched == goal.site || queen_touches_site(q_, *goal.site);

        // Opening command: issue the T1 MINE request while approaching.
        if (v.turn <= 1 && mines_.empty() && goal.kind == 0 &&
            goal.site->side == -1 && goal.site->kind == -1) {
            lock_goal(goal);
            dec.action = build_action(goal.site->id, 0);
            return dec;
        }

        bool opening_goal =
            (goal.kind == 2 && qbars_.empty()) ||
            (goal.kind == 1 && towers_.empty()) ||
            (goal.kind == 0 && mines_.empty());

        if (danger) {
            double safe = 175.0;
            if (near_knight > safe) {
                if (touched && touched->side == 0 && touched->kind == 1 &&
                    (touched->a < 420 ||
                     (touched->id == burst_tower_ &&
                      touched->a < armor_target_))) {
                    if (touched->a < armor_target_) burst_tower_ = touched->id;
                    dec.action = build_action(touched->id, 1);
                    return dec;
                }
                if (touching_goal && goal.kind == 1 &&
                    ((goal.site->side == 0 && goal.site->kind == 1) ||
                     (goal.site->side == -1 && goal.site->kind == -1))) {
                    burst_tower_ = goal.site->id;
                    clear_lock();
                    dec.action = build_action(goal.site->id, 1);
                    return dec;
                }
                if (touching_goal && near_knight > 215.0 && goal.kind != 1 &&
                    (goal.site->side == -1 ||
                     (goal.site->side == 0 &&
                      goal.site->kind == goal.kind))) {
                    clear_lock();
                    dec.action = build_action(goal.site->id, goal.kind);
                    return dec;
                }
            }
            dec.action = move_action(kite_step(v, goal));
            return dec;
        }

        if (touching_goal) {
            int id = goal.site->id;
            int kind = goal.kind;
            if (kind == 1) burst_tower_ = id;
            clear_lock();
            dec.action = build_action(id, kind);
            return dec;
        }

        if (opening_goal || travel_stall_ >= 2) {
            if (travel_stall_ >= 4 && locked_site_ >= 0) {
                avoid_[locked_site_] = v.turn + 12;
                clear_lock();
                travel_stall_ = 0;
                goal = choose_goal(v, touched);
            }
            if (goal.site == nullptr) {
                dec.action = move_action(steer_step(q_, anchor_point(), v.sites));
                return dec;
            }
            PVec step = steer_step(q_, site_point(*goal.site), v.sites);
            traveling_ = true;
            travel_start_ = q_;
            dec.action = move_action(step);
            return dec;
        }

        // Non-opening macro travel issues a BUILD request toward the target,
        // matching the Boss/CR-005 requested-order stream.  A stalled path
        // falls back to explicit MOVE steering above.
        traveling_ = true;
        travel_start_ = q_;
        dec.action = build_action(goal.site->id, goal.kind);
        return dec;
    }

private:
    struct Goal {
        const Site* site = nullptr;
        int kind = -1;
    };

    bool started_ = false;
    PVec home_{};
    PVec q_{};
    PVec enemy_q_{};
    int own_hp_ = 0;
    int enemy_hp_ = 0;
    int current_turn_ = 0;
    int armor_target_ = 660;
    int avoid_[24]{};
    int known_cap_[24]{};
    int burst_tower_ = -1;
    int locked_site_ = -1;
    int locked_kind_ = -1;
    bool traveling_ = false;
    PVec travel_start_{};
    int travel_stall_ = 0;

    std::vector<const Site*> mines_;
    std::vector<const Site*> towers_;
    std::vector<const Site*> qbars_;
    std::vector<const Site*> free_;
    std::vector<const Site*> enemy_towers_;
    const Site* touched_ = nullptr;
    int income_ = 0;

    void analyse(const View& v) {
        mines_.clear();
        towers_.clear();
        qbars_.clear();
        free_.clear();
        enemy_towers_.clear();
        touched_ = nullptr;
        income_ = 0;
        current_turn_ = v.turn;
        own_hp_ = -1;
        enemy_hp_ = -1;
        q_ = home_;
        enemy_q_ = {1920.0 - home_.x, 1000.0 - home_.y};
        for (const Site& s : v.sites) {
            if (s.id == v.touched) touched_ = &s;
            if (s.id >= 0 && s.id < 24 && s.cap > 0) known_cap_[s.id] = s.cap;
            if (s.side == 0) {
                if (s.kind == 0) {
                    mines_.push_back(&s);
                    income_ += std::max(0, s.a);
                } else if (s.kind == 1) {
                    towers_.push_back(&s);
                } else if (s.kind == 2 && s.b == 0) {
                    qbars_.push_back(&s);
                }
            } else if (s.side == 1) {
                if (s.kind == 1) enemy_towers_.push_back(&s);
            } else if (s.kind == -1 && s.gold != 0) {
                free_.push_back(&s);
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
    }

    void lock_goal(const Goal& g) {
        if (!g.site) return;
        locked_site_ = g.site->id;
        locked_kind_ = g.kind;
    }
    void clear_lock() {
        locked_site_ = -1;
        locked_kind_ = -1;
    }

    int desired_towers(int turn) const {
        if (turn < 27) return 1;
        if (turn < 38) return 2;
        if (turn < 62) return 3;
        if (turn < 92) return 4;
        if (turn < 132) return 5;
        return 6;
    }

    PVec cluster_point() const {
        if (towers_.empty()) return home_;
        PVec sum{0.0, 0.0};
        for (const Site* t : towers_) sum = sum + site_point(*t);
        return sum * (1.0 / double(towers_.size()));
    }

    PVec anchor_point() const {
        if (!towers_.empty()) return cluster_point();
        return home_;
    }

    double toward_enemy(const Site& s) const {
        double ex = enemy_q_.x - home_.x, ey = enemy_q_.y - home_.y;
        double el = std::max(1.0, std::sqrt(ex * ex + ey * ey));
        PVec sp = site_point(s);
        return ((sp.x - home_.x) * ex + (sp.y - home_.y) * ey) / el;
    }

    bool enemy_covered(const Site& s, double margin) const {
        for (const Site* h : enemy_towers_) {
            if (pdist(site_point(s), site_point(*h)) <
                tower_radius(*h) + margin)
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

    const Site* find_view_site(const View& v, int id) const {
        for (const Site& s : v.sites) {
            if (s.id == id) return &s;
        }
        return nullptr;
    }

    bool locked_valid(const View& v) const {
        if (locked_site_ < 0) return false;
        if (avoid_[locked_site_] > current_turn_) return false;
        const Site* s = find_view_site(v, locked_site_);
        if (!s) return false;
        if (locked_kind_ == 0) {
            if (s->side == -1 && s->kind == -1 && s->gold != 0) return true;
            if (s->side == 0 && s->kind == 0) {
                int cap = known_cap_[s->id] > 0 ? known_cap_[s->id] : s->cap;
                return cap > 0 && s->a < cap;
            }
            return false;
        }
        return s->side == -1 && s->kind == -1 && s->gold != 0;
    }

    const Site* pick_new_mine() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : free_) {
            if (avoid_[s->id] > current_turn_) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            int cap = known_cap_[s->id] > 0 ? known_cap_[s->id] : 1;
            double score = 0.30 * dq + 0.85 * dh - 36.0 * cap + 0.20 * de;
            score += 95.0 * moves_needed(*s);
            score += 1.05 * toward_enemy(*s);
            if (dh > 540.0) score += (dh - 540.0) * 2.8;
            if (dh < 60.0) score += (60.0 - dh) * 2.0;
            if (enemy_covered(*s, 80.0)) score += 5000.0;
            for (const Site* t : towers_) {
                double R = tower_radius(*t);
                if (pdist(sp, site_point(*t)) < R - 20.0) score -= 15.0;
            }
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_mine_upgrade() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* m : mines_) {
            if (avoid_[m->id] > current_turn_) continue;
            int cap = known_cap_[m->id] > 0 ? known_cap_[m->id] : m->cap;
            if (cap <= 0) cap = std::max(1, m->a);
            if (m->a >= cap) continue;
            double d = pdist(q_, site_point(*m));
            double dh = pdist(home_, site_point(*m));
            double score = d + 70.0 * moves_needed(*m) + 0.35 * dh -
                           82.0 * (cap - m->a) - 16.0 * cap;
            if (score < best_score) { best_score = score; best = m; }
        }
        return best;
    }

    const Site* pick_new_tower() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : free_) {
            if (avoid_[s->id] > current_turn_) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            int cap = known_cap_[s->id] > 0 ? known_cap_[s->id] : 1;
            double score = 0.55 * dq + 0.55 * dh + 0.15 * de + 22.0 * cap;
            score += 100.0 * moves_needed(*s);
            score += 0.25 * toward_enemy(*s);
            if (dh < 210.0) score += (210.0 - dh) * 2.2;
            if (dh > 660.0) score += (dh - 660.0) * 2.0;
            if (enemy_covered(*s, 95.0)) score += 6000.0;
            double near_bonus = 0.0;
            for (const Site* t : towers_) {
                double d = pdist(sp, site_point(*t));
                if (d < 560.0) near_bonus += 115.0;
                if (d < 260.0) near_bonus += 40.0;
                if (d > 700.0) score += (d - 700.0) * 1.2;
            }
            score -= std::min(near_bonus, 210.0);
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    const Site* pick_new_knight_barracks() const {
        const Site* best = nullptr;
        double best_score = 1e30;
        for (const Site* s : free_) {
            if (avoid_[s->id] > current_turn_) continue;
            PVec sp = site_point(*s);
            double dq = pdist(q_, sp);
            double dh = pdist(home_, sp);
            double de = pdist(enemy_q_, sp);
            double score = 0.80 * dq + 0.50 * std::fabs(dh - 350.0) +
                           0.15 * de;
            score += 95.0 * moves_needed(*s);
            score += 0.08 * toward_enemy(*s);
            if (dh < 190.0) score += (190.0 - dh) * 2.6;
            if (dh > 680.0) score += (dh - 680.0) * 2.4;
            if (enemy_covered(*s, 120.0)) score += 6000.0;
            if (score < best_score) { best_score = score; best = s; }
        }
        return best;
    }

    int desired_live_mines(int turn) const {
        if (turn < 75) return 5;
        return 6;
    }

    Goal economy_goal(int turn) const {
        Goal g;
        const Site* up = pick_mine_upgrade();
        const Site* fresh = pick_new_mine();
        int live = int(mines_.size());
        bool need_site = live < desired_live_mines(turn);
        if (fresh && need_site) {
            g.site = fresh;
            g.kind = 0;
            return g;
        }
        if (up && (income_ < 9 || !fresh)) {
            g.site = up;
            g.kind = 0;
            return g;
        }
        if (fresh) {
            g.site = fresh;
            g.kind = 0;
        }
        return g;
    }

    Goal best_mine_action() const {
        Goal g;
        const Site* up = pick_mine_upgrade();
        const Site* fresh = pick_new_mine();
        bool want_new = mines_.size() < 4 || (mines_.size() < 6 && up == nullptr);
        if (want_new && fresh) {
            g.site = fresh;
            g.kind = 0;
            return g;
        }
        if (up) {
            g.site = up;
            g.kind = 0;
            return g;
        }
        if (fresh) {
            g.site = fresh;
            g.kind = 0;
        }
        return g;
    }

    Goal choose_goal(const View& v, const Site* touched) {
        Goal g;
        int turn = v.turn;
        int towers = int(towers_.size());
        int mines = int(mines_.size());
        int kbars = int(qbars_.size());

        // Priority 1: active reinforcement burst, or standing on a low tower.
        if (burst_tower_ >= 0) {
            const Site* bt = nullptr;
            for (const Site* t : towers_) {
                if (t->id == burst_tower_) { bt = t; break; }
            }
            if (bt && bt->a < armor_target_) {
                g.site = bt;
                g.kind = 1;
                return g;
            }
            burst_tower_ = -1;
        }
        if (touched && touched->side == 0 && touched->kind == 1 &&
            touched->a < 430) {
            burst_tower_ = touched->id;
            g.site = touched;
            g.kind = 1;
            return g;
        }

        const Site* weakest = nullptr;
        int weakest_hp = 99999;
        for (const Site* t : towers_) {
            if (t->a < weakest_hp) { weakest_hp = t->a; weakest = t; }
        }
        if (weakest && weakest_hp < 255) {
            burst_tower_ = weakest->id;
            g.site = weakest;
            g.kind = 1;
            return g;
        }

        // Resume a locked travel/build target unless opening schedule applies.
        if (locked_valid(v)) {
            const Site* s = find_view_site(v, locked_site_);
            if (s) { g.site = s; g.kind = locked_kind_; return g; }
        }
        clear_lock();

        // Opening cadence: T1 MINE -> early mines -> T10 KNIGHT BARRACKS ->
        // T15 TOWER.  First-of-kind travel uses MOVE to keep request turns.
        if (kbars == 0) {
            const Site* bar = pick_new_knight_barracks();
            if (bar) {
                int need = moves_needed(*bar);
                if (turn >= 10 || turn + need >= 10) {
                    g.site = bar;
                    g.kind = 2;
                    lock_goal(g);
                    return g;
                }
            }
            if (mines < 3) {
                Goal m = best_mine_action();
                if (m.site) { lock_goal(m); return m; }
            }
            Goal m = best_mine_action();
            if (m.site) { lock_goal(m); return m; }
            if (bar) {
                g.site = bar;
                g.kind = 2;
                lock_goal(g);
                return g;
            }
        }

        if (towers == 0) {
            const Site* tw = pick_new_tower();
            if (tw) {
                int need = moves_needed(*tw);
                if (turn >= 15 ||
                    (turn >= 14 && queen_touches_site(q_, *tw)) ||
                    turn + need >= 15) {
                    g.site = tw;
                    g.kind = 1;
                    lock_goal(g);
                    return g;
                }
            }
            Goal m = best_mine_action();
            if (m.site) { lock_goal(m); return m; }
            if (tw) {
                g.site = tw;
                g.kind = 1;
                lock_goal(g);
                return g;
            }
        }

        // Priority 3: hard defensive tower floor.
        int floor = desired_towers(turn);
        int hard_floor = std::min(floor, 4);
        if (turn >= 30) hard_floor = std::max(hard_floor, 2);
        if (turn >= 40) hard_floor = std::max(hard_floor, 3);
        if (towers < hard_floor) {
            const Site* tw = pick_new_tower();
            if (tw) { g.site = tw; g.kind = 1; lock_goal(g); return g; }
        }

        // Priority 4: raise income before stacking more towers or repairs.
        if (income_ < 6) {
            Goal m = economy_goal(turn);
            if (m.site) { lock_goal(m); return m; }
        }

        // Priority 5: scheduled new tower fortress sites.
        if (towers < floor) {
            const Site* tw = pick_new_tower();
            if (tw) { g.site = tw; g.kind = 1; lock_goal(g); return g; }
        }

        // Priority 6: second Knight barracks once the economy supports it.
        if (kbars < 2 && turn >= 68 && towers >= 4 && income_ >= 7) {
            const Site* bar = pick_new_knight_barracks();
            if (bar) { g.site = bar; g.kind = 2; lock_goal(g); return g; }
        }

        // Priority 7: sustained mine expansion / upgrades.
        if (income_ < 9) {
            Goal m = economy_goal(turn);
            if (m.site) { lock_goal(m); return m; }
        }

        // Priority 8: routine tower top-ups.
        if (weakest && weakest_hp < 440) {
            burst_tower_ = weakest->id;
            g.site = weakest;
            g.kind = 1;
            return g;
        }

        // Priority 9: spare economy growth.
        {
            Goal m = economy_goal(turn);
            if (m.site) { lock_goal(m); return m; }
        }

        // Priority 10: fallback patrol tower or extra barracks site.
        if (weakest) {
            burst_tower_ = weakest->id;
            g.site = weakest;
            g.kind = 1;
            return g;
        }
        if (kbars < 2) {
            const Site* bar = pick_new_knight_barracks();
            if (bar) { g.site = bar; g.kind = 2; lock_goal(g); return g; }
        }
        return g;
    }

    PVec steer_step(PVec q, PVec target, const std::vector<Site>& sites) const {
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

    PVec kite_step(const View& v, const Goal& goal) const {
        struct KState {
            PVec p;
            int hp;
            bool alive;
        };
        std::vector<const Unit*> near;
        for (const Unit& u : v.units) {
            if (u.side != 1 || u.type != 0) continue;
            if (pdist(unit_point(u), q_) < 700.0) near.push_back(&u);
        }
        std::sort(near.begin(), near.end(), [&](const Unit* a, const Unit* b) {
            return pnorm2(unit_point(*a) - q_) < pnorm2(unit_point(*b) - q_);
        });
        if (near.size() > 8) near.resize(8);

        std::vector<const Site*> local_sites;
        for (const Site& s : v.sites) {
            if (pdist(q_, site_point(s)) < 700.0) local_sites.push_back(&s);
        }
        PVec cluster = cluster_point();
        double hit_weight = own_hp_ <= 25 ? 1300.0 : 950.0;

        double best_score = -1e30;
        PVec best_target = q_;
        static constexpr int DIRS = 16;
        for (int dir = 0; dir < DIRS; ++dir) {
            double ang = double(dir) * 6.283185307179586 / double(DIRS);
            PVec stepv{std::round(60.0 * std::cos(ang)),
                       std::round(60.0 * std::sin(ang))};
            PVec qp = q_;
            std::vector<KState> kn;
            kn.reserve(near.size());
            for (const Unit* u : near)
                kn.push_back({unit_point(*u), u->hp, true});

            double score = 0.0;
            for (int t = 0; t < 3; ++t) {
                qp = push_out_sites_vec(qp + stepv, local_sites);
                // Knight movement: five local pursuit substeps.
                for (int sub = 0; sub < 5; ++sub) {
                    for (KState& k : kn) {
                        if (!k.alive) continue;
                        if (pnorm2(k.p - qp) > 2500.0)
                            k.p = ptowards(k.p, qp, 20.0);
                        for (const Site* s : local_sites) {
                            PVec c = site_point(*s);
                            double min_r = double(s->r) + 20.0 + 1.0;
                            PVec d = k.p - c;
                            double d2 = pnorm2(d);
                            if (d2 >= min_r * min_r) continue;
                            double len = std::sqrt(d2);
                            if (len < 1e-9) k.p = c + PVec{min_r, 0.0};
                            else k.p = c + d * (min_r / len);
                        }
                        k.p = pclamp(k.p, 20.0);
                    }
                }
                int hits = 0;
                for (KState& k : kn) {
                    if (!k.alive) continue;
                    double d = pdist(k.p, qp);
                    if (d < 55.5) ++hits;
                    if (d < 175.0) score -= 0.50 * (175.0 - d);
                }
                if (hits > 0) score -= hit_weight / double(t + 1) * double(hits);

                // Friendly towers fire after Knight contact, as in the game.
                for (const Site* tw : towers_) {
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
                        if (kn[victim].hp <= 0) kn[victim].alive = false;
                        score += 30.0;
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
                        score -= 2400.0 + (R + 35.0 - d) * 6.0;
                    else if (d < R + 140.0)
                        score -= (R + 140.0 - d) * 1.0;
                }
                for (const Site* tw : towers_) {
                    double R = tower_radius(*tw);
                    double delta = R - pdist(qp, site_point(*tw));
                    score += 0.35 * clampd(delta, -180.0, 140.0);
                }
                double edge = std::min(
                    std::min(qp.x, 1920.0 - qp.x),
                    std::min(qp.y, 1000.0 - qp.y));
                if (edge < 80.0) score -= (80.0 - edge) * 2.0;
                if (!towers_.empty())
                    score -= 0.05 * pdist(qp, cluster);
                else
                    score -= 0.05 * pdist(qp, home_);
            }
            if (goal.site != nullptr) {
                score -= 0.02 * pdist(qp, site_point(*goal.site));
            }
            if (score > best_score) {
                best_score = score;
                best_target = q_ + stepv;
            }
        }
        return {clampd(best_target.x, 30.0, 1890.0),
                clampd(best_target.y, 30.0, 970.0)};
    }
};

}  // namespace cr010_v2
