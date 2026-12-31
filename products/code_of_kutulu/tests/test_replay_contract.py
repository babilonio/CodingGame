import unittest

from factory.tests.adapter_contract import ReplayContract
from products.code_of_kutulu import adapter
from products.code_of_kutulu.tests import test_adapter


class KutuluReplay(ReplayContract, unittest.TestCase):
    adapter = adapter

    def cases(self):
        fixtures = test_adapter.SummarizeTests()
        target = fixtures._original()
        valid = dict(turns=2, result="won", scores=[1, 0, 0, 0])
        yield "complete", fixtures._log(), target, valid
        log = fixtures._log()
        log["frames"][2]["timeout"] = True
        log["frames"][3]["error"] = "opponent crash"
        yield "opponent errors", log, target, valid
        log = fixtures._log()
        log["frames"][1]["error"] = "own crash"
        yield "own error", log, target, None
        yield "scores", dict(fixtures._log(), scores=[1, 0, None, 0]), target, None
        yield "identity", fixtures._log(), dict(target, opponents=[22, 11, 33]), None
        yield "referee", dict(fixtures._log(), fail_cause="failure"), target, None
