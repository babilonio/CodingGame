// Game of Drones candidate: threat-aware zone control with border staging.
// Supports P=2..4, D=3..11, Z=4..8. Legal deterministic fallback everywhere.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

namespace {

constexpr int WIDTH = 4000;
constexpr int HEIGHT = 1800;
constexpr int RADIUS = 100;
constexpr int SPEED = 100;
constexpr int TOTAL_ROUNDS = 200;
constexpr int MAX_P = 4;
constexpr int MAX_D = 11;
constexpr int MAX_Z = 8;
constexpr int DEF_HORIZON = 8;
constexpr double EPS = 1e-7;

#ifdef TRACE_INPUT
long long trace_budget = 9000;
void trace_in(const std::string& line) {
    if (trace_budget <= 0) return;
    std::string out = "GOD_IN " + line + "\n";
    if (static_cast<long long>(out.size()) > trace_budget) return;
    std::fwrite(out.data(), 1, out.size(), stderr);
    trace_budget -= static_cast<long long>(out.size());
}
#else
inline void trace_in(const std::string&) {}
#endif

struct Point {
    int x = 0;
    int y = 0;
};

bool read_line(std::string& line) {
    if (!std::getline(std::cin, line)) return false;
    if (!line.empty() && line.back() == '\r') line.pop_back();
    trace_in(line);
    return true;
}

// Returns parsed count, -1 on malformed content, or -2 on non-integer.
int parse_ints(const std::string& line, int* out, int count) {
    const char* p = line.c_str();
    int i = 0;
    while (i < count) {
        while (*p == ' ' || *p == '\t' || *p == '\r') ++p;
        if (!*p) return i;
        int sign = 1;
        if (*p == '-') {
            sign = -1;
            ++p;
        }
        if (*p < '0' || *p > '9') return -1;
        long long value = 0;
        while (*p >= '0' && *p <= '9') {
            value = value * 10 + (*p - '0');
            if (value > 2000000000LL) return -1;
            ++p;
        }
        out[i++] = static_cast<int>(sign * value);
    }
    while (*p == ' ' || *p == '\t' || *p == '\r') ++p;
    return *p ? -1 : i;
}

int clamp_int(int value, int hi) {
    if (value < 0) return 0;
    if (value > hi) return hi;
    return value;
}

double point_distance(int ax, int ay, int bx, int by) {
    const double dx = static_cast<double>(ax - bx);
    const double dy = static_cast<double>(ay - by);
    return std::sqrt(dx * dx + dy * dy);
}

int arrival_offset(double distance) {
    if (distance <= RADIUS + EPS) return 0;
    const double moves = (distance - RADIUS) / SPEED;
    int needed = static_cast<int>(std::ceil(moves - EPS));
    if (needed < 1) needed = 1;
    return std::max(0, needed - 1);
}

bool inside_zone(int x, int y, const Point& zone) {
    const double dx = static_cast<double>(x - zone.x);
    const double dy = static_cast<double>(y - zone.y);
    return dx * dx + dy * dy <= static_cast<double>(RADIUS * RADIUS) + 1e-6;
}

int count_at(const std::vector<int>& offsets, int time) {
    int count = 0;
    for (int value : offsets) {
        if (value <= time) ++count;
        else break;
    }
    return count;
}

}  // namespace

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    std::string line;
    int header[4] = {0, 0, 0, 0};
    if (!read_line(line)) return 0;
    if (parse_ints(line, header, 4) != 4) return 0;
    const int P = header[0], ID = header[1], D = header[2], Z = header[3];
    if (P < 2 || P > MAX_P || ID < 0 || ID >= P || D < 3 || D > MAX_D || Z < 4 || Z > MAX_Z) return 0;

    Point zones[MAX_Z];
    for (int z = 0; z < Z; ++z) {
        int vals[2] = {0, 0};
        if (!read_line(line)) return 0;
        if (parse_ints(line, vals, 2) != 2) return 0;
        zones[z] = Point{vals[0], vals[1]};
    }

    int owner[MAX_Z] = {};
    Point pos[MAX_P][MAX_D];
    Point prev_enemy[MAX_P][MAX_D];
    bool has_prev[MAX_P][MAX_D] = {};
    int last_zone[MAX_D];
    for (int i = 0; i < MAX_D; ++i) last_zone[i] = -1;

    int turn = 0;
    while (true) {
        for (int z = 0; z < Z; ++z) {
            int vals[1] = {0};
            if (!read_line(line)) return 0;
            if (parse_ints(line, vals, 1) != 1) return 0;
            owner[z] = vals[0];
        }
        for (int p = 0; p < P; ++p) {
            for (int d = 0; d < D; ++d) {
                int vals[2] = {0, 0};
                if (!read_line(line)) return 0;
                if (parse_ints(line, vals, 2) != 2) return 0;
                pos[p][d] = Point{vals[0], vals[1]};
            }
        }
        const auto started = std::chrono::steady_clock::now();
        auto elapsed_ms = [&]() {
            return std::chrono::duration<double, std::milli>(
                       std::chrono::steady_clock::now() - started)
                .count();
        };
        auto timed_out = [&]() { return elapsed_ms() > 40.0; };

        // Distance and arrival offset from every own drone to every zone.
        double dist[MAX_D][MAX_Z];
        int eta[MAX_D][MAX_Z];
        for (int i = 0; i < D; ++i) {
            for (int z = 0; z < Z; ++z) {
                dist[i][z] = point_distance(pos[ID][i].x, pos[ID][i].y,
                                            zones[z].x, zones[z].y);
                eta[i][z] = arrival_offset(dist[i][z]);
            }
        }

        // Infer enemy intent from last displayed displacement.
        int intent[MAX_P][MAX_D];
        for (int p = 0; p < P; ++p) {
            if (p == ID) continue;
            for (int d = 0; d < D; ++d) {
                int chosen = 0;
                if (turn > 0 && has_prev[p][d]) {
                    const int moved_x = pos[p][d].x - prev_enemy[p][d].x;
                    const int moved_y = pos[p][d].y - prev_enemy[p][d].y;
                    const bool moved = moved_x * moved_x + moved_y * moved_y >= 4;
                    double progress[MAX_Z] = {};
                    double best_progress = 0.5;
                    if (moved) {
                        const double prev_px = static_cast<double>(prev_enemy[p][d].x);
                        const double prev_py = static_cast<double>(prev_enemy[p][d].y);
                        for (int z = 0; z < Z; ++z) {
                            const double before = std::sqrt(
                                (prev_px - zones[z].x) * (prev_px - zones[z].x) +
                                (prev_py - zones[z].y) * (prev_py - zones[z].y));
                            const double after = point_distance(pos[p][d].x, pos[p][d].y,
                                                                zones[z].x, zones[z].y);
                            progress[z] = before - after;
                            if (progress[z] > best_progress) best_progress = progress[z];
                        }
                    }
                    if (moved && best_progress > 0.5) {
                        double best_remaining = std::numeric_limits<double>::max();
                        for (int z = 0; z < Z; ++z) {
                            if (progress[z] < best_progress - 3.0) continue;
                            const double remaining = point_distance(pos[p][d].x, pos[p][d].y,
                                                                    zones[z].x, zones[z].y);
                            if (remaining < best_remaining) {
                                best_remaining = remaining;
                                chosen = z;
                            }
                        }
                    } else {
                        double best_d = std::numeric_limits<double>::max();
                        for (int z = 0; z < Z; ++z) {
                            const double d2 = point_distance(pos[p][d].x, pos[p][d].y,
                                                             zones[z].x, zones[z].y);
                            if (d2 < best_d) {
                                best_d = d2;
                                chosen = z;
                            }
                        }
                    }
                } else {
                    double best_d = std::numeric_limits<double>::max();
                    for (int z = 0; z < Z; ++z) {
                        const double d2 = point_distance(pos[p][d].x, pos[p][d].y,
                                                         zones[z].x, zones[z].y);
                        if (d2 < best_d) {
                            best_d = d2;
                            chosen = z;
                        }
                    }
                }
                intent[p][d] = chosen;
            }
        }

        // Precompute per-zone arrival offsets for every player (inside = 0).
        std::vector<int> arrivals[MAX_P][MAX_Z];
        for (int p = 0; p < P; ++p) {
            for (int d = 0; d < D; ++d) {
                for (int z = 0; z < Z; ++z) {
                    if (p == ID) continue;
                    if (inside_zone(pos[p][d].x, pos[p][d].y, zones[z])) {
                        arrivals[p][z].push_back(0);
                    } else if (intent[p][d] == z) {
                        const double d2 = point_distance(pos[p][d].x, pos[p][d].y,
                                                         zones[z].x, zones[z].y);
                        const int t = arrival_offset(d2);
                        if (t <= 60) arrivals[p][z].push_back(t);
                    }
                }
            }
            for (int z = 0; z < Z; ++z) {
                std::sort(arrivals[p][z].begin(), arrivals[p][z].end());
            }
        }

        bool assigned[MAX_D] = {};
        int target_zone[MAX_D];
        for (int i = 0; i < MAX_D; ++i) target_zone[i] = -1;

        // Defensive scheduling for owned zones: minimum drones to hold,
        // matching deadlines (ties retain ownership).
        struct DefenseNeed {
            int zone;
            std::vector<int> deadlines;
        };
        std::vector<DefenseNeed> needs;
        bool abandoned[MAX_Z] = {};
        const int defense_cap = 3;
        for (int z = 0; z < Z; ++z) {
            if (owner[z] != ID) continue;
            std::vector<int> defense_offsets[MAX_P];
            for (int p = 0; p < P; ++p) {
                if (p == ID) continue;
                for (int d = 0; d < D; ++d) {
                    int offset = -1;
                    if (inside_zone(pos[p][d].x, pos[p][d].y, zones[z])) {
                        offset = 0;
                    } else {
                        const double dd = point_distance(pos[p][d].x, pos[p][d].y,
                                                         zones[z].x, zones[z].y);
                        if (intent[p][d] == z || dd <= 350.0) {
                            offset = arrival_offset(dd);
                        }
                    }
                    if (offset >= 0 && offset <= DEF_HORIZON) {
                        defense_offsets[p].push_back(offset);
                    }
                }
                std::sort(defense_offsets[p].begin(), defense_offsets[p].end());
            }
            int req[DEF_HORIZON + 1] = {};
            for (int t = 0; t <= DEF_HORIZON; ++t) {
                int worst = 0;
                for (int p = 0; p < P; ++p) {
                    if (p == ID) continue;
                    worst = std::max(worst, count_at(defense_offsets[p], t));
                }
                req[t] = worst;
            }
            std::vector<int> deadlines;
            for (int t = 0; t <= DEF_HORIZON; ++t) {
                while (static_cast<int>(deadlines.size()) < req[t]) deadlines.push_back(t);
            }
            if (static_cast<int>(deadlines.size()) > defense_cap) {
                abandoned[z] = true;
                continue;
            }
            if (!deadlines.empty()) needs.push_back(DefenseNeed{z, deadlines});
        }
        std::sort(needs.begin(), needs.end(), [](const DefenseNeed& a, const DefenseNeed& b) {
            if (a.deadlines.front() != b.deadlines.front())
                return a.deadlines.front() < b.deadlines.front();
            if (a.deadlines.size() != b.deadlines.size())
                return a.deadlines.size() > b.deadlines.size();
            return a.zone < b.zone;
        });

        for (const auto& need : needs) {
            if (timed_out()) break;
            const int z = need.zone;
            std::vector<int> chosen;
            bool ok = true;
            for (int deadline : need.deadlines) {
                int best = -1;
                int best_eta = std::numeric_limits<int>::max();
                for (int i = 0; i < D; ++i) {
                    if (assigned[i]) continue;
                    bool used = false;
                    for (int c : chosen) if (c == i) used = true;
                    if (used) continue;
                    if (eta[i][z] > deadline) continue;
                    if (best < 0 || eta[i][z] < best_eta ||
                        (eta[i][z] == best_eta && last_zone[i] == z && last_zone[best] != z)) {
                        best = i;
                        best_eta = eta[i][z];
                    }
                }
                if (best < 0) {
                    ok = false;
                    break;
                }
                chosen.push_back(best);
            }
            if (!ok) continue;
            for (int i : chosen) {
                assigned[i] = true;
                target_zone[i] = z;
            }
        }

        // Opportunistic minimum-cost capture/flip packages (one per zone).
        const int remaining_rounds = TOTAL_ROUNDS - turn;
        bool claimed[MAX_Z] = {};
        while (!timed_out()) {
            std::vector<int> remaining;
            for (int i = 0; i < D; ++i) if (!assigned[i]) remaining.push_back(i);
            if (remaining.empty()) break;
            double best_score = -1e100;
            int best_zone = -1;
            std::vector<int> best_set;
            for (int z = 0; z < Z; ++z) {
                if (owner[z] == ID || claimed[z]) continue;
                std::vector<int> ordered = remaining;
                std::sort(ordered.begin(), ordered.end(), [&](int a, int b) {
                    if (eta[a][z] != eta[b][z]) return eta[a][z] < eta[b][z];
                    const bool sa = last_zone[a] == z, sb = last_zone[b] == z;
                    if (sa != sb) return sa > sb;
                    return a < b;
                });
                for (int k = 1; k <= static_cast<int>(ordered.size()); ++k) {
                    const int arrival = eta[ordered[k - 1]][z];
                    if (arrival >= remaining_rounds) break;
                    int rival = 0;
                    for (int p = 0; p < P; ++p) {
                        if (p == ID) continue;
                        rival = std::max(rival, count_at(arrivals[p][z], arrival));
                    }
                    if (k <= rival) continue;
                    const double benefit = static_cast<double>(remaining_rounds - arrival);
                    bool sticky = false;
                    for (int j = 0; j < k; ++j) {
                        if (last_zone[ordered[j]] == z) sticky = true;
                    }
                    const double score = (benefit + (sticky ? 6.0 : 0.0)) / static_cast<double>(k);
                    if (score > best_score + 1e-9) {
                        best_score = score;
                        best_zone = z;
                        best_set.assign(ordered.begin(), ordered.begin() + k);
                    }
                    break;
                }
            }
            if (best_zone < 0) break;
            claimed[best_zone] = true;
            for (int i : best_set) {
                assigned[i] = true;
                target_zone[i] = best_zone;
            }
        }

        // Idle drones stage at a held zone (or pressure a target zone).
        for (int i = 0; i < D; ++i) {
            if (assigned[i]) continue;
            int best = -1;
            double best_score = std::numeric_limits<double>::max();
            for (int z = 0; z < Z; ++z) {
                if (owner[z] == ID && !abandoned[z]) {
                    const double score = dist[i][z] - (last_zone[i] == z ? 15.0 : 0.0);
                    if (score < best_score) {
                        best_score = score;
                        best = z;
                    }
                }
            }
            if (best < 0) {
                for (int z = 0; z < Z; ++z) {
                    if (owner[z] == ID && !abandoned[z]) continue;
                    const double score = dist[i][z] - (last_zone[i] == z ? 15.0 : 0.0);
                    if (score < best_score) {
                        best_score = score;
                        best = z;
                    }
                }
            }
            if (best < 0) best = 0;
            assigned[i] = true;
            target_zone[i] = best;
        }

        // Next strategic zone for border-edge staging inside owned zones.
        int next_zone[MAX_Z];
        for (int z = 0; z < Z; ++z) {
            int best = -1;
            double best_d = std::numeric_limits<double>::max();
            for (int pass = 0; pass < 2 && best < 0; ++pass) {
                for (int w = 0; w < Z; ++w) {
                    if (w == z) continue;
                    if (pass == 0 && owner[w] == ID) continue;
                    const double dx = static_cast<double>(zones[w].x - zones[z].x);
                    const double dy = static_cast<double>(zones[w].y - zones[z].y);
                    const double d2 = dx * dx + dy * dy;
                    if (d2 < best_d) {
                        best_d = d2;
                        best = w;
                    }
                }
            }
            next_zone[z] = best;
        }
        Point border[MAX_Z];
        for (int z = 0; z < Z; ++z) {
            if (next_zone[z] < 0) {
                border[z] = zones[z];
                continue;
            }
            const double dx = static_cast<double>(zones[next_zone[z]].x - zones[z].x);
            const double dy = static_cast<double>(zones[next_zone[z]].y - zones[z].y);
            const double length = std::sqrt(dx * dx + dy * dy);
            if (length < 1e-9) {
                border[z] = zones[z];
                continue;
            }
            const int bx = static_cast<int>(std::llround(zones[z].x + 95.0 * dx / length));
            const int by = static_cast<int>(std::llround(zones[z].y + 95.0 * dy / length));
            border[z] = Point{clamp_int(bx, WIDTH - 1), clamp_int(by, HEIGHT - 1)};
        }

        std::string output;
        output.reserve(static_cast<size_t>(D) * 12);
        const bool late = timed_out();
        for (int i = 0; i < D; ++i) {
            int tx = pos[ID][i].x;
            int ty = pos[ID][i].y;
            const int z = target_zone[i];
            if (!late && z >= 0) {
                if (inside_zone(tx, ty, zones[z])) {
                    tx = border[z].x;
                    ty = border[z].y;
                } else {
                    tx = zones[z].x;
                    ty = zones[z].y;
                }
            }
            tx = clamp_int(tx, WIDTH - 1);
            ty = clamp_int(ty, HEIGHT - 1);
            output += std::to_string(tx);
            output.push_back(' ');
            output += std::to_string(ty);
            output.push_back('\n');
            if (z >= 0) last_zone[i] = z;
        }
        std::fwrite(output.data(), 1, output.size(), stdout);
        std::fflush(stdout);

        for (int p = 0; p < P; ++p) {
            if (p == ID) continue;
            for (int d = 0; d < D; ++d) {
                prev_enemy[p][d] = pos[p][d];
                has_prev[p][d] = true;
            }
        }
        ++turn;
    }
}
