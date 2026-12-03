"""Offline experiment checks. Responses here are fixtures, not model predictions."""
import unittest
from dev_data import DEV_IDS, RAW
from run_agent import inputs, run_question
from sqlite_tool import preview


class ExperimentTests(unittest.TestCase):
    def test_development_batch(self):
        for q in inputs(DEV_IDS):
            with self.subTest(qid=q["question_id"]):
                prompts = []
                replies = iter(["SELECT missing_fixture_column FROM schools",
                                "SELECT County FROM schools", "SELECT School FROM schools"])

                def fixture(messages):
                    prompts.append(messages[-1]["content"])
                    return {"sql": next(replies)}

                self.assertEqual(set(q), {"question_id", "db_id", "question", "evidence"})
                result = run_question(q, fixture)["strategies"]
                self.assertEqual(len(prompts), 3)
                self.assertTrue(prompts[2].startswith(prompts[1] + "\nExecution feedback:"))
                self.assertNotIn("no such column", prompts[1])
                self.assertIn("no such column", prompts[2])
                self.assertIn(result["direct"]["sql"], prompts[1])
                self.assertEqual(result["direct"]["result"]["status"], "error")
                for name in ("self_review", "feedback_review"):
                    self.assertEqual(len(result[name]["result"]["rows"]), 3)
                    self.assertTrue(result[name]["result"]["truncated"])

    def test_shared_failure_skips_reviews(self):
        trace = run_question(inputs([4])[0], lambda _: {"error": "HTTP 401"})
        self.assertEqual(list(trace["calls"]), ["draft"])
        self.assertTrue(all(b["status"] == "draft_failed" for b in trace["strategies"].values()))

    def test_query_boundaries(self):
        path = RAW / "california_schools.sqlite"
        for sql in ["CREATE TEMP TABLE demo(x)", "DELETE FROM schools", "ATTACH ':memory:' AS extra"]:
            self.assertEqual(preview(path, sql)["status"], "error")
        result = preview(path, "SELECT count(*) FROM schools a, schools b, schools c", timeout=0.01)
        self.assertEqual(result["status"], "timeout")


if __name__ == "__main__":
    unittest.main()
