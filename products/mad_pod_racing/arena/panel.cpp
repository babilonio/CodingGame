// Three challengers sharing only race input, geometry and output.
#include <algorithm>
#include <cmath>
#include <complex>
#include <iostream>
using namespace std;
using V = complex<double>;
struct Pod {
  V p, v;
  int a, cp = 1, passed = 0;
};
struct Aim {
  V point;
  int thrust;
};
Pod pod[4];
V cp[8];
int n;

double error(V v, int a) {
  return a < 0 ? 0 : abs(remainder(arg(v) * 180 / M_PI - a, 360));
}
double progress(Pod p) { return 20000 * p.passed - abs(cp[p.cp] - p.p); }
Aim drift(Pod p, Pod rival, bool guard) {
  V q = cp[p.cp];
  if (abs(q - p.p - 2.0 * p.v) < 530)
    q = cp[(p.cp + 1) % n];
  if (guard && abs(rival.p - p.p) < 4000)
    q = rival.p + 3.0 * rival.v;
  V aim = q - 3.6 * p.v;
  return {aim, error(aim - p.p, p.a) < 75 ? 100 : 0};
}
Aim intercept(Pod p, Pod rival, bool guard) {
  V goal = cp[p.cp];
  if (guard) {
    double lead = clamp(abs(rival.p - p.p) / 650., 1., 7.);
    goal = rival.p + rival.v * lead;
    if (abs(goal - p.p) > 4500)
      goal = cp[rival.cp];
    if (abs(p.p + p.v - rival.p - rival.v) < 810 && abs(p.v - rival.v) > 300)
      return {goal, -2};
  } else if (abs(goal - p.p - 2.5 * p.v) < 480)
    goal = cp[(p.cp + 1) % n];
  V aim = goal - p.v * (guard ? 2.0 : 3.3);
  return {aim, error(aim - p.p, p.a) < 85 ? 100 : 0};
}
// Receding horizon: choose first acceleration by rolling out fixed steering
// biases with a closed-loop pursuit policy on a collision-free track.
Aim rollout(Pod p) {
  double best = -1e30;
  Aim selected{};
  for (double k : {2., 4., 6.})
    for (int bias : {-18, 0, 18})
      for (int power : {0, 100}) {
        V x = p.p, v = p.v;
        double a = p.a * M_PI / 180, score = 0;
        int next = p.cp;
        Aim first{};
        for (int t = 0; t < 5; t++) {
          V d = cp[next] - x - k * v;
          double target = arg(d) + (t ? 0 : bias * M_PI / 180);
          double diff = remainder(target - a, 2 * M_PI);
          a = (p.a < 0 && !t) ? target : a + clamp(diff, -M_PI / 10, M_PI / 10);
          if (!t)
            first = {x + polar(10000., target), power};
          v += polar(double(t ? (abs(diff) < 1.5 ? 100 : 0) : power), a);
          x += v;
          v *= .85;
          if (abs(cp[next] - x) < 590) {
            next = (next + 1) % n;
            score += abs(cp[next] - x) + 1200 - 150 * t;
          }
        }
        score -= abs(cp[next] - x - 1.6 * v);
        if (score > best) {
          best = score;
          selected = first;
        }
      }
  return selected;
}
int main(int argc, char **argv) {
  int laps;
  if (argc != 2 || !(cin >> laps >> n))
    return 1;
  string family = argv[1];
  for (int i = 0, x, y; i < n; i++) {
    cin >> x >> y;
    cp[i] = V(x, y);
  }
  bool boost = true;
  while (true) {
    for (auto &p : pod) {
      int x, y, vx, vy, last = p.cp;
      if (!(cin >> x >> y >> vx >> vy >> p.a >> p.cp))
        return 0;
      p.p = V(x, y);
      p.v = V(vx, vy);
      p.passed += p.cp != last;
    }
    int runner = progress(pod[1]) > progress(pod[0]);
    Pod rival = pod[2 + (progress(pod[3]) > progress(pod[2]))];
    for (int i = 0; i < 2; i++) {
      Pod p = pod[i];
      Aim a = family == "rollout" ? rollout(p)
              : family == "ram"   ? intercept(p, rival, i != runner)
                                  : drift(p, rival, i != runner);
      cout << lround(a.point.real()) << " " << lround(a.point.imag()) << " ";
      if (a.thrust == -2)
        cout << "SHIELD";
      else if (boost && i == runner && abs(cp[p.cp] - p.p) > 6200 &&
               error(a.point - p.p, p.a) < 5) {
        cout << "BOOST";
        boost = false;
      } else
        cout << a.thrust;
      cout << "\n";
    }
    cout.flush();
  }
}
