import math
import random
import unittest

from products.mad_pod_racing.arena.referee import (
    Pod, Race, contact, crossing, nearest, rebound, track,
)

IDLE = ["20000 0 0"]*4


class Physics(unittest.TestCase):
    def setUp(self):
        self.r = Race([0j, 10000+0j, 8000j])

    def test_map_spawn_and_seats(self):
        for seed in range(40):
            points = track(seed)
            self.assertEqual(len(points), 3+seed%4)
            self.assertEqual(points, track(seed))
            self.assertTrue(all(0 <= z.real < 16000 and 0 <= z.imag < 9000 for z in points))
        self.assertEqual([p.pos for p in self.r.pods], [-500j,500j,-1500j,1500j])
        self.assertEqual(self.r.request(1).splitlines()[-4], "0 -1500 0 0 -1 1")

    def test_rotation_and_wrap(self):
        p = Pod(0j)
        p.accelerate(1j, 100, True)
        self.assertAlmostEqual(p.v, 100j)
        p.accelerate(-1, 0, False)
        self.assertAlmostEqual(math.degrees(p.angle), 108)
        p.accelerate(1, 0, False)
        self.assertAlmostEqual(math.degrees(p.angle), 90)
        p.angle = math.radians(359)
        p.accelerate(1, 0, False)
        self.assertAlmostEqual(p.angle, 0)

    def test_negative_rounding_and_drag(self):
        self.assertEqual(nearest(complex(-2.5, 2.5)), -2+3j)
        p = self.r.pods[0]
        p.v = -13+13j
        self.r.step(IDLE)
        self.assertEqual(p.v, -11+11j)
        self.assertEqual(p.pos, -13-487j)

    def test_boost_shared_once(self):
        moves = [f"9000 {int(p.pos.imag)} BOOST" for p in self.r.pods]
        self.r.step(moves)
        self.assertEqual([p.v for p in self.r.pods], [552,85,552,85])
        self.r.step(moves)
        self.assertEqual(self.r.pods[0].v, 554)

    def test_thrust_limits(self):
        for bad in (-1, 101, 200):
            with self.assertRaises(ValueError):
                Race(self.r.points).step([f"1 0 {bad}"]*4)
        legacy = Race(self.r.points, max_thrust=200)
        legacy.step(["12000 -500 200"]+IDLE[1:])
        self.assertEqual(legacy.pods[0].v, 170)

    def test_shield_lockout(self):
        self.r.step(["9000 -500 SHIELD"]+IDLE[1:])
        p = self.r.pods[0]
        self.assertEqual(p.shield, 3)
        for expected in [0,0,0,85]:
            self.r.step(["9000 -500 100"]+IDLE[1:])
            self.assertEqual(p.v, expected)

    def test_impulse_mass_and_momentum(self):
        for shield in (0, 3, 4):
            a,b = Pod(0j, 550+17j, shield=shield), Pod(800+0j)
            rebound(a,b)
            mass = 10 if shield == 4 else 1
            self.assertAlmostEqual(mass*a.v+b.v, mass*(550+17j))
            self.assertAlmostEqual(b.v, 1000 if shield==4 else 550)
            self.assertEqual(a.v.imag,17)
        a,b = Pod(0j, 10), Pod(800)
        rebound(a,b)
        self.assertEqual((a.v,b.v), (-115,125))

    def test_contact_and_separation(self):
        self.assertEqual(contact(Pod(0j, 1000),Pod(1200)), .4)
        self.assertGreater(contact(Pod(0j),Pod(1200)), 1)
        self.assertGreater(contact(Pod(0j,-20),Pod(1200)), 1)
        for z in [0j,799+0j,480+640j]:
            a,b = Pod(0j),Pod(z)
            self.assertEqual(contact(a,b),0)
            rebound(a,b)
            self.assertGreater(contact(a,b),1)

    def test_chain(self):
        for p,x in zip(self.r.pods,[0,1000,2000,6000]):
            p.pos=x+0j
        self.r.pods[0].v=1000
        self.r.step(IDLE)
        self.assertEqual(self.r.collisions,2)
        self.assertEqual(self.r.pods[2].v,850)

    def test_sweep_not_tangent(self):
        self.assertAlmostEqual(crossing(-1000,1000,0), .2)
        self.assertIsNone(crossing(-1000,1000,600j))
        self.assertIsNone(crossing(-1000,-600,0))
        self.assertEqual(crossing(0,0,0),0)
        self.r.pods[0] = Pod(9000+0j, 2000)
        self.r.step(IDLE)
        self.assertEqual(self.r.pods[0].passed,1)

    def test_laps_and_finish(self):
        for i in range(9):
            self.r.pods[0].pos=self.r.points[(i+1)%3]
            self.r.step(IDLE)
            self.assertEqual(self.r.pods[0].passed,i+1)
            self.assertEqual(self.r.scores,[1,0] if i==8 else None)

    def test_photo_finish(self):
        self.r.pods[1].pos=9000j
        self.r.pods[3].pos=-9000j
        self.r.pods[0]=Pod(-1500+0j,1000,passed=8)
        self.r.pods[2]=Pod(1200j,-1000j,passed=8)
        self.assertEqual(self.r.step(IDLE),[0,1])

    def test_timeout_and_partner_reset(self):
        for _ in range(99):
            self.assertIsNone(self.r.step(IDLE))
        self.r.pods[1].pos=10000+0j
        self.assertEqual(self.r.step(IDLE),[1,0])
        self.assertEqual(self.r.timeout,[100,0])

    def test_random_oblique_collisions(self):
        rng=random.Random(301)
        for _ in range(500):
            normal=complex(1,rng.uniform(-2,2))
            normal/=abs(normal)
            a,b=Pod(0j,normal*rng.uniform(300,900)+normal*50j),Pod(800*normal)
            energy=abs(a.v)**2
            rebound(a,b)
            self.assertAlmostEqual(abs(a.v)**2+abs(b.v)**2,energy)
