// MPR-001: feedback-guided joint rolling horizon search, standalone C++17.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iostream>
using namespace std;
using Clock = chrono::steady_clock;
constexpr double PI = 3.14159265358979323846, DEG = PI / 180, LIMIT = 18 * DEG;
constexpr int BOOST = -1, SHIELD = -2, H = 8;
struct V {
  double x = 0, y = 0;
  V operator+(V b) const { return {x + b.x, y + b.y}; }
  V operator-(V b) const { return {x - b.x, y - b.y}; }
  V operator*(double k) const { return {x * k, y * k}; }
  double dot(V b) const { return x * b.x + y * b.y; }
  double sq() const { return dot(*this); }
  double len() const { return sqrt(sq()); }
  V rounded() const { return {floor(x + .5), floor(y + .5)}; }
  double angle() const { return atan2(y, x); }
};
double wrap(double a) { return a - 2 * PI * floor((a + PI) / (2 * PI)); }
V unit(double a) { return {cos(a), sin(a)}; }
int n, laps;
V cp[8];
double leg[8], circuit;
struct Pod {
  V p, v;
  double a = 0;
  int next = 1, passed = 0, shield = 0;
  V delta() const { return cp[next] - p; }
};
struct Action {
  V target;
  int power = 100;
};
using Moves = array<Action, 4>;
struct World {
  Pod pods[4];
  int wait[2] = {100, 100};
  bool boost[2] = {true, true}, first = true;
  int result = 0;
  void accelerate(int i, Action m) {
    Pod &p = pods[i];
    if (m.power == SHIELD)
      p.shield = 4;
    if (m.power == BOOST) {
      m.power = boost[i / 2] ? 650 : 100;
      boost[i / 2] = false;
    }
    V d = m.target - p.p;
    if (!d.sq())
      return;
    double a = d.angle(), diff = wrap(a - p.a);
    p.a = first || abs(diff) <= LIMIT ? a : p.a + copysign(LIMIT, diff);
    if (!p.shield)
      p.v = p.v + unit(p.a) * m.power;
  }
  static double contact(const Pod &a, const Pod &b) {
    V r = b.p - a.p, v = a.v - b.v;
    double c = r.sq() - 640000;
    if (c <= 0)
      return 0;
    double k = r.dot(v);
    if (k <= 0 || k * 2 < c)
      return 2;
    double disc = k * k - c * v.sq();
    return disc < 0 ? 2 : (k - sqrt(disc)) / v.sq();
  }
  static void bounce(Pod &a, Pod &b) {
    V d = b.p - a.p;
    double l = d.len();
    V normal = l ? d * (1 / l) : V{1, 0};
    double ia = a.shield == 4 ? .1 : 1, ib = b.shield == 4 ? .1 : 1;
    double f = (a.v - b.v).dot(normal) / (ia + ib);
    V impulse = normal * (f + max(f, 120.));
    a.v = a.v - impulse * ia;
    b.v = b.v + impulse * ib;
    if (l <= 800.000001) {
      V shift = normal * ((800 - l) * .5 + 1e-5);
      a.p = a.p - shift;
      b.p = b.p + shift;
    }
  }
  // Return a terminal outcome, with earlier crossing winning a photo finish.
  void step(const Moves &moves) {
    for (int i = 0; i < 4; i++)
      accelerate(i, moves[i]);
    first = false;
    --wait[0];
    --wait[1];
    double left = 1, finish[2] = {2, 2};
    for (int event = 0; left > 0 && event < 128; event++) {
      double dt = left;
      int a = -1, b = -1;
      for (int i = 0; i < 4; i++)
        for (int j = i + 1; j < 4; j++) {
          double t = contact(pods[i], pods[j]);
          if (t < dt || (t == dt && a < 0)) {
            dt = t;
            a = i;
            b = j;
          }
        }
      V start[4];
      for (int i = 0; i < 4; i++) {
        Pod &p = pods[i];
        start[i] = p.p;
        p.p = p.p + p.v * dt;
      }
      if (a >= 0)
        bounce(pods[a], pods[b]);
      for (int i = 0; i < 4; i++) {
        Pod &p = pods[i];
        if (dt == left) {
          p.p = p.p.rounded();
          p.v = {trunc(.85 * p.v.x), trunc(.85 * p.v.y)};
          p.shield = max(0, p.shield - 1);
        }
        V d = p.p - start[i], q = cp[p.next] - start[i];
        double c = q.sq() - 360000, f = q.dot(d), disc = f * f - c * d.sq();
        double t =
            c < 0 ? 0 : (f > 0 && disc > 0 ? (f - sqrt(disc)) / d.sq() : 2);
        if (t < 1) {
          wait[i / 2] = 100;
          p.next = (p.next + 1) % n;
          if (++p.passed == n * laps)
            finish[i / 2] = min(finish[i / 2], 1 - left + t * dt);
        }
      }
      left -= dt;
    }
    if (left > 0)
      result = -1; // discard a degenerate rollout
    else if (min(finish[0], finish[1]) <= 1)
      result = finish[0] == finish[1] ? 2 : finish[0] < finish[1] ? 1 : -1;
    else if (min(wait[0], wait[1]) <= 0)
      result = wait[0] == wait[1] ? 2 : wait[0] > wait[1] ? 1 : -1;
  }
};
#ifndef PHYSICS_TEST
// Continuous along-track distance plus a reward for securing each gate.
double progress(const Pod &p) {
  double distance = circuit * (p.passed / n);
  for (int i = 0; i < p.passed % n; i++)
    distance += leg[(i + 1) % n];
  return distance + leg[p.next] - p.delta().len() + 1100 * p.passed;
}
int leader(const World &w, int i) {
  auto merit = [](const Pod &p) {
    return progress(p) + p.delta().len() - (p.delta() - p.v * 2).len();
  };
  return i + (merit(w.pods[i + 1]) > merit(w.pods[i]));
}
V pursuit(const Pod &p, double drift = 3.6) {
  V goal = cp[p.next];
  double t = clamp(p.delta().dot(p.v) / max(1., p.v.sq()), 0., 3.1);
  if ((p.delta() - p.v * t).sq() < 510 * 510 && p.passed + 1 < n * laps)
    goal = cp[(p.next + 1) % n];
  return goal - p.v * drift;
}
V intercept(const Pod &p, const Pod &rival) {
  double t = clamp((rival.p - p.p).len() / 630., 1., 7.);
  V pos = rival.p + rival.v * t;
  if ((pos - p.p).sq() > 4700. * 4700) {
    pos = cp[rival.next];
    if (rival.delta().len() < (pos - p.p).len() * .78)
      pos = cp[(rival.next + 1) % n];
  }
  return pos - p.v * 2.7;
}
bool impact(const World &w, int i) {
  const Pod &p = w.pods[i];
  for (int j = 2; j < 4; j++) {
    V r = w.pods[j].p - p.p, v = p.v - w.pods[j].v;
    if (v.sq() > 330 * 330 && r.dot(v) > 0 &&
        (r - v * min(1., r.dot(v) / v.sq())).sq() < 860 * 860)
      return true;
  }
  return false;
}
struct Gene {
  int bias = 0, power = -3;
};
struct Plan {
  Gene g[H][2]{};
  bool dual = false;
  double drift = 3.7;
  double value = -1e30;
  Moves opening{};
};
uint32_t rng = 0x9e3779b9;
int pick(int count) {
  rng ^= rng << 13;
  rng ^= rng >> 17;
  rng ^= rng << 5;
  return int(rng % count);
}
Action guide(const World &w, int i, V target, Gene gene, bool runner) {
  const Pod &p = w.pods[i];
  V d = target - p.p;
  double angle = d.angle();
  if (gene.bias) {
    angle = (w.first ? angle : p.a + clamp(wrap(angle - p.a), -LIMIT, LIMIT)) +
            gene.bias * DEG;
    target = p.p + unit(angle) * 10000;
  }
  double error = w.first ? 0 : abs(wrap(angle - p.a));
  int power = error < 1.53 ? 100 : 0;
  if (i < 2 && impact(w, i))
    power = SHIELD;
  else if (runner && w.boost[i / 2] && !p.shield && error < .12 &&
           p.delta().len() > max(4800., *max_element(leg, leg + n) * .85) &&
           abs(wrap(angle - p.delta().angle())) < .2)
    power = BOOST;
  if (gene.power != -3)
    power = gene.power;
  if (power == BOOST && (!w.boost[i / 2] || p.shield))
    power = 100;
  return {target.rounded(), power};
}
double pace(const Pod &p) {
  V d = p.delta();
  double error = abs(wrap((d - p.v * 3).angle() - p.a));
  return progress(p) + d.len() - (d - p.v * 3.1).len() - error * 360 -
         95 * p.shield;
}
void evaluate(Plan &plan, World w, int ours, int theirs, int model) {
  double score = 0;
  for (int t = 0; t < H; t++) {
    Moves moves;
    for (int i = 0; i < 4; i++) {
      int runner = i < 2 ? ours : theirs;
      bool block = i < 2 ? (!plan.dual && i != runner && w.wait[0] > 20)
                         : (model && i != runner);
      V q = block ? intercept(w.pods[i], w.pods[i < 2 ? theirs : ours])
                  : pursuit(w.pods[i], i < 2 ? plan.drift : (model ? 3.9 : 3.));
      moves[i] = guide(w, i, q, i < 2 ? plan.g[t][i] : Gene{}, i == runner);
    }
    if (moves[0].power == BOOST && moves[1].power == BOOST)
      moves[1 - ours].power = 100;
    if (!t)
      plan.opening = moves;
    w.step(moves);
    if (w.result) {
      plan.value = w.result == 2 ? 0 : w.result * (1e7 - t * 1e5);
      return;
    }
    score += .065 * (progress(w.pods[ours]) - progress(w.pods[theirs]));
  }
  Pod &guard = w.pods[1 - ours], &enemy = w.pods[theirs];
  double us = pace(w.pods[ours]), them = pace(enemy);
  double backup = pace(guard);
  V offset = enemy.p + enemy.v * 3 - guard.p - guard.v * 2;
  double control =
      min(offset.len(), (cp[enemy.next] - guard.p - guard.v * 2).len() + 650);
  plan.value =
      score + max(us, backup) + .04 * min(us, backup) -
      max(them, pace(w.pods[5 - theirs])) - .22 * control + 330 * w.boost[0] +
      (w.wait[0] < 20 ? 900 * max(w.pods[0].passed, w.pods[1].passed) : 0);
}
Moves search(const World &w, Clock::time_point deadline) {
  static Plan warm;
  int ours = leader(w, 0), theirs = leader(w, 2);
  Plan seed;
  evaluate(seed, w, ours, theirs, 0);
  Moves fallback = seed.opening;
  // Uncontested long straights require no steering search.
  bool clear = true;
  for (int i = 0; i < 2; i++) {
    const Pod &p = w.pods[i];
    clear &=
        p.delta().len() >= 6000 && abs(wrap(p.a - p.delta().angle())) < .01 &&
        abs(p.v.x * p.delta().y - p.v.y * p.delta().x) < 1 && !impact(w, i);
    fallback[i] = {(cp[p.next] - p.v * 3).rounded(), 100};
  }
  if (clear) {
    if (w.boost[0])
      for (int i = 0; i < 2; i++)
        if (w.pods[i].delta().len() >= 8000 && !w.pods[i].shield) {
          fallback[i].power = BOOST;
          break;
        }
    return fallback;
  }
  array<Plan, 6> elite{};
  for (int iter = 0; iter < 240; iter++) {
    if (iter % 4 == 0 && Clock::now() >= deadline)
      break;
    Plan s;
    if (!iter)
      s = seed;
    else if (iter == 1)
      s = warm;
    else if (iter < 12) {
      s.dual = iter % 2;
      s.drift = 2.7 + .6 * (iter / 2);
      if (iter >= 8)
        s.g[0][iter % 2].power = SHIELD;
    } else {
      s = elite[pick(6)];
      if (pick(6) == 0)
        s.dual = !s.dual;
      if (pick(5) == 0)
        s.drift = 2.4 + .2 * pick(18);
      int edits = 1 + pick(3);
      while (edits--) {
        int t = pick(3) ? pick(H) : 0;
        Gene &g = s.g[t][pick(2)];
        if (pick(2))
          g.bias = pick(3) ? pick(73) - 36 : 0;
        else {
          constexpr int powers[] = {-3, -3, 100, 100, 0, 50, SHIELD, BOOST};
          g.power = powers[pick(8)];
        }
      }
    }
    evaluate(s, w, ours, theirs, 0);
    double value = s.value;
    evaluate(s, w, ours, theirs, 1);
    s.value = .55 * min(value, s.value) + .45 * max(value, s.value);
    for (auto &slot : elite)
      if (s.value > slot.value)
        swap(s, slot);
  }
  if (elite[0].value <= -1e29)
    return seed.opening;
  warm = elite[0];
  for (int t = 0; t < H; t++)
    for (int i = 0; i < 2; i++)
      warm.g[t][i] = t + 1 < H ? warm.g[t + 1][i] : Gene{};
  return elite[0].opening;
}
int main() {
  ios::sync_with_stdio(false);
  cin.tie(nullptr);
  if (!(cin >> laps >> n))
    return 0;
  for (int i = 0; i < n; i++)
    cin >> cp[i].x >> cp[i].y;
  for (int i = 0; i < n; i++) {
    leg[i] = (cp[i] - cp[(i + n - 1) % n]).len();
    circuit += leg[i];
  }
  World w;
  while (true) {
    for (int i = 0; i < 4; i++) {
      Pod &p = w.pods[i];
      int a, next;
      if (!(cin >> p.p.x >> p.p.y >> p.v.x >> p.v.y >> a >> next))
        return 0;
#ifdef TRACE_INPUT
      cerr << "POD " << p.p.x << ' ' << p.p.y << ' ' << p.v.x << ' ' << p.v.y
           << ' ' << a << ' ' << next << '\n';
#endif
      if (!w.first && p.next != next) {
        p.passed++;
        w.wait[i / 2] = 100;
      }
      p.next = next;
      if (w.first || i >= 2 || abs(wrap(p.a - a * DEG)) > .51 * DEG)
        p.a = a * DEG;
      if (i >= 2 && p.v.sq() > 500 * 500)
        w.boost[1] = false;
    }
    auto moves = search(w, Clock::now() + chrono::milliseconds(42));
    for (int i = 0; i < 2; i++) {
      Action m = moves[i];
      cout << int(m.target.x) << ' ' << int(m.target.y) << ' ';
      if (m.power == BOOST)
        cout << "BOOST";
      else if (m.power == SHIELD)
        cout << "SHIELD";
      else
        cout << m.power;
      cout << '\n';
      w.accelerate(i, m);
      if (w.pods[i].shield)
        --w.pods[i].shield;
    }
    cout.flush();
    w.first = false;
    for (int &t : w.wait)
      --t;
  }
}
#endif
