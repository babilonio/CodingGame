// Use the exact candidate transition, without any policy code.
#define PHYSICS_TEST
#include "candidate.cpp"
#include <iomanip>
int main() {
  cout << setprecision(17);
  int turns;
  while (cin >> n >> laps >> turns) {
    for (int i = 0; i < n; i++)
      cin >> cp[i].x >> cp[i].y;
    World w;
    for (Pod &p : w.pods)
      cin >> p.p.x >> p.p.y >> p.v.x >> p.v.y;
    while (turns--) {
      Moves m;
      for (auto &a : m)
        cin >> a.target.x >> a.target.y >> a.power;
      w.step(m);
      cout << w.result << " " << w.wait[0] << " " << w.wait[1] << " "
           << w.boost[0] << " " << w.boost[1];
      for (const Pod &p : w.pods)
        cout << " " << p.p.x << " " << p.p.y << " " << p.v.x << " " << p.v.y
             << " " << p.a << " " << p.next << " " << p.passed << " "
             << p.shield;
      cout << "\n";
    }
  }
}
