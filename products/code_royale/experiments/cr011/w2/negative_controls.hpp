// CR-011 Wave 2 synthetic negative controls (PLAN.md §3.4 Test B).
//
// Header-only, multi-TU-safe wrappers around frozen CR-005 receiving only
// cr011::PublicView. Zero frozen files are modified. Each wrapper injects one
// specific failure mode so the Wave 2 arena can verify that its corresponding
// structural gate fails closed.
#pragma once

#include "../w0/contracts/controls.hpp"
#include "../w0/contracts/public_view.hpp"

#include <cmath>
#include <limits>
#include <memory>

namespace cr011::w2 {

inline const PublicUnit* find_queen(const PublicView& view, int side) {
    for (const auto& u : view.units) {
        if (u.side == side && u.type == -1) return &u;
    }
    return nullptr;
}

inline const PublicSite* find_site(const PublicView& view, int id) {
    if (id < 0) return nullptr;
    for (const auto& s : view.sites) {
        if (s.id == id) return &s;
    }
    return nullptr;
}

inline double dist_sq(double ax, double ay, double bx, double by) {
    const double dx = ax - bx;
    const double dy = ay - by;
    return dx * dx + dy * dy;
}

inline int round_coord(double v, int lo, int hi) {
    const int r = static_cast<int>(std::llround(v));
    if (r < lo) return lo;
    if (r > hi) return hi;
    return r;
}

// Fault 1: disable useful late training (T181+).
class NegNoLateTrain final : public IPolicy {
public:
    NegNoLateTrain() : base_(make_control(ControlId::CR005)) {}

    Decision play(const PublicView& view) override {
        Decision d = base_->play(view);
        if (view.turn >= 181) {
            d.train.sites.clear();
        }
        return d;
    }

private:
    std::unique_ptr<IPolicy> base_;
};

// Fault 2: remove enemy-tower route avoidance (walk straight toward nearest
// enemy tower center whenever not issuing a BUILD).
class NegNoRouteAvoid final : public IPolicy {
public:
    NegNoRouteAvoid() : base_(make_control(ControlId::CR005)) {}

    Decision play(const PublicView& view) override {
        Decision d = base_->play(view);
        if (d.queen.kind == QueenAction::Kind::Build) return d;
        const PublicUnit* own = find_queen(view, 0);
        if (!own) return d;
        const PublicSite* nearest_enemy_tower = nullptr;
        double best_d2 = std::numeric_limits<double>::max();
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1 && s.value > 0) {
                const double c = dist_sq(own->x, own->y, s.x, s.y);
                if (c < best_d2) {
                    best_d2 = c;
                    nearest_enemy_tower = &s;
                }
            }
        }
        if (nearest_enemy_tower) {
            d.queen = QueenAction::move(
                round_coord(nearest_enemy_tower->x, 30, 1890),
                round_coord(nearest_enemy_tower->y, 30, 970));
        }
        return d;
    }

private:
    std::unique_ptr<IPolicy> base_;
};

// Fault 3: reintroduce unlimited interrupted discretionary Giant-barracks
// pursuit without cooldown (reproducing CR-010 Pair 0 thrash signature).
class NegSiegeLoop final : public IPolicy {
public:
    explicit NegSiegeLoop(bool move = false) : move_(move), base_(make_control(ControlId::CR005)) {}

    Decision play(const PublicView& view) override {
        const PublicUnit* own = find_queen(view, 0);
        if (!home_set_ && own) {
            home_x_ = round_coord(own->x, 30, 1890);
            home_y_ = round_coord(own->y, 30, 970);
            home_set_ = true;
        }
        Decision d = base_->play(view);
        int enemy_towers = 0;
        for (const auto& s : view.sites) {
            if (s.side == 1 && s.kind == 1 && s.value > 0) ++enemy_towers;
        }
        if (view.turn >= 60 && enemy_towers >= 2 && own) {
            const PublicSite* touched = find_site(view, view.touched);
            const bool touching_giant =
                touched && touched->side == 0 && touched->kind == 2 &&
                touched->sub == 2;
            if (!touching_giant) {
                int target_id = -1;
                double best_d2 = -1.0;
                for (const auto& s : view.sites) {
                    if (s.side == -1 && s.kind == -1) {
                        const double c = dist_sq(own->x, own->y, s.x, s.y);
                        if (c > best_d2 ||
                            (c == best_d2 && (target_id < 0 || s.id < target_id))) {
                            best_d2 = c;
                            target_id = s.id;
                        }
                    }
                }
                if (target_id >= 0 && target_id != view.touched) {
                    // Alternate 3-turn BUILD travel trips toward the distant
                    // neutral site with 2-turn retreats to abandon without
                    // cooldown or completion.
                    if ((view.turn - 60) % 5 < 3) {
                        const auto* target = find_site(view, target_id);
                        d.queen = move_ ? QueenAction::move(target->x, target->y)
                                        : QueenAction::build_at(target_id,
                                                        BuildKind::BarracksGiant);
                    } else {
                        d.queen = QueenAction::move(home_x_, home_y_);
                    }
                }
            }
        }
        return d;
    }

private:
    bool move_;
    std::unique_ptr<IPolicy> base_;
    bool home_set_ = false;
    int home_x_ = 200;
    int home_y_ = 200;
};

// Fault 4: disable second-wave reservation / 5-turn double-punch stacking
// (suppress affordable Knight TRAIN for 9 turns after the previous Knight buy).
class NegNoDoublePunch final : public IPolicy {
public:
    NegNoDoublePunch() : base_(make_control(ControlId::CR005)) {}

    Decision play(const PublicView& view) override {
        Decision d = base_->play(view);
        int cash = view.gold;
        bool bought_knight = false;
        std::vector<int> filtered;
        filtered.reserve(d.train.sites.size());
        for (int id : d.train.sites) {
            const PublicSite* s = find_site(view, id);
            const bool is_ready_knight =
                s && s->side == 0 && s->kind == 2 && s->sub == 0 && s->value == 0;
            if (is_ready_knight) {
                if (view.turn - last_knight_turn_ < 10) {
                    continue;
                }
                if (cash >= 80 && !bought_knight) {
                    cash -= 80;
                    bought_knight = true;
                }
                filtered.push_back(id);
            } else {
                filtered.push_back(id);
            }
        }
        if (bought_knight) {
            last_knight_turn_ = view.turn;
        }
        d.train.sites = std::move(filtered);
        return d;
    }

private:
    std::unique_ptr<IPolicy> base_;
    int last_knight_turn_ = -100;
};

// Fault 5: replace tactical evasion with a fixed straight-line heading toward
// own starting corner whenever an enemy Knight is within 350 px.
class NegFixedHeadingDodge final : public IPolicy {
public:
    NegFixedHeadingDodge() : base_(make_control(ControlId::CR005)) {}

    Decision play(const PublicView& view) override {
        const PublicUnit* own = find_queen(view, 0);
        if (!home_set_ && own) {
            home_x_ = round_coord(own->x, 30, 1890);
            home_y_ = round_coord(own->y, 30, 970);
            home_set_ = true;
        }
        Decision d = base_->play(view);
        if (!own) return d;
        const PublicSite* touched = find_site(view, view.touched);
        const bool touching_own_tower =
            touched && touched->side == 0 && touched->kind == 1;
        if (touching_own_tower) return d;
        for (const auto& u : view.units) {
            if (u.side == 1 && u.type == 0 &&
                dist_sq(own->x, own->y, u.x, u.y) < 350.0 * 350.0) {
                d.queen = QueenAction::move(home_x_, home_y_);
                break;
            }
        }
        return d;
    }

private:
    std::unique_ptr<IPolicy> base_;
    bool home_set_ = false;
    int home_x_ = 200;
    int home_y_ = 200;
};

inline std::unique_ptr<IPolicy> make_negative_control(const std::string& name) {
    if (name == "neg_no_late_train") return std::make_unique<NegNoLateTrain>();
    if (name == "neg_no_route_avoid") return std::make_unique<NegNoRouteAvoid>();
    if (name == "neg_move_loop") return std::make_unique<NegSiegeLoop>(true);
    if (name == "neg_siege_loop") return std::make_unique<NegSiegeLoop>();
    if (name == "neg_no_double_punch") return std::make_unique<NegNoDoublePunch>();
    if (name == "neg_fixed_heading_dodge")
        return std::make_unique<NegFixedHeadingDodge>();
    return nullptr;
}

}  // namespace cr011::w2
