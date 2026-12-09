import copy
import unittest

from eidetic import evaluate
from eidetic.generate import build_rows


class Scoring(unittest.TestCase):
    def setUp(self):
        self.data = build_rows()
        self.cases = {c["case"]: c for c in evaluate.cases()}

    def key(self, case):
        return evaluate.answer_key(self.data, self.cases[case])

    def test_key_agrees_with_the_hand_written_answers(self):
        for name, case in self.cases.items():
            with self.subTest(name):
                self.assertEqual({r: len(v["routes"]) for r, v in self.key(name).items()}, case["expected_risks"])

    def test_eidetic_gets_every_case_right(self):
        for name, record in evaluate.graph_answers().items():
            with self.subTest(name):
                marks = evaluate.score(record["answer"], self.key(name), self.data)
                self.assertEqual((marks["risks"], marks["routes"], marks["past_decisions"], marks["false_alarm"]),
                                 (True, True, True, False))

    def test_broken_answers_lose_marks(self):
        key = self.key("E15")  # two routes
        good = {"risks": [{"risk": r, "routes": [list(x) for x in v["routes"]],
                           "past_decisions": sorted(v["past_decisions"])} for r, v in key.items()]}
        self.assertTrue(evaluate.score(good, key, self.data)["routes"])

        one_route = copy.deepcopy(good)
        one_route["risks"][0]["routes"].pop()
        skipped_team = copy.deepcopy(good)
        max(skipped_team["risks"][0]["routes"], key=len).pop(1)
        missing_decision = copy.deepcopy(good)
        missing_decision["risks"][0]["past_decisions"].pop()
        self.assertFalse(evaluate.score(one_route, key, self.data)["routes"])
        self.assertFalse(evaluate.score(skipped_team, key, self.data)["routes"])
        self.assertFalse(evaluate.score(missing_decision, key, self.data)["past_decisions"])
        self.assertFalse(evaluate.score({"risks": []}, key, self.data)["risks"])
        self.assertFalse(evaluate.score(None, {}, self.data)["risks"])
        self.assertTrue(evaluate.score(good, self.key("E12"), self.data)["false_alarm"])

    def test_reply_parsing(self):
        self.assertEqual(evaluate.read_reply('text\n```json\n{"risks": []}\n```'), {"risks": []})
        self.assertIsNone(evaluate.read_reply("no block"))
        self.assertIsNone(evaluate.read_reply("```json\nnot json\n```"))


if __name__ == "__main__":
    unittest.main()
