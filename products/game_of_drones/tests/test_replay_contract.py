import unittest

from factory.tests.adapter_contract import ReplayContract
from products.game_of_drones import adapter


class DronesReplay(ReplayContract, unittest.TestCase):
    adapter = adapter

    def cases(self):
        target = dict(seat=0, opponent=9, options="seed=5")
        frames = [dict(frame=i, agent=i % 2, stdout="500 500\n" * 3) for i in range(400)]
        log = dict(game_id=11, agents=[dict(index=0, me=True), dict(index=1, agent_id=9)],
                   game_options="seed=5", scores=[3, 1], frames=frames)
        valid = dict(result="won", scores=[3, 1], turns=200)
        yield "complete", log, target, valid
        frames[-1]["error"] = "opponent timeout"
        yield "opponent eliminated", log, target, valid
        frames[-1].pop("error")
        yield "scores", dict(log, scores=[3, None]), target, None
        yield "identity", log, dict(target, opponent=10), None
        yield "referee", dict(log, fail_cause="failure"), target, None
        frames[0]["error"] = "own timeout"
        yield "own error", log, target, None
