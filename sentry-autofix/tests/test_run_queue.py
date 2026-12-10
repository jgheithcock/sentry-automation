"""Tests for how the runner treats each agent result (no network, no agent)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autofix import config, run_queue
from autofix import github_client as ghc

LABELS = dict(config.LABELS)


def make_cfg(workdir: Path) -> config.Config:
    return config.Config(
        sentry_token="t", sentry_org="acme", sentry_api_base="https://sentry.io/api/0",
        projects=[config.Project("billing", "me/app")],
        sentry_query="is:unresolved", last_seen_within="7d", source_label="sentry",
        auto_queue=True, labels=dict(LABELS), max_issues_per_run=2,
        timeout_minutes=1, allowed_tools="Read", workdir=workdir,
    )


class IsCoveredTests(unittest.TestCase):
    def test_covered_results(self):
        for result in ("pr-open", "updated-pr", "duplicate"):
            self.assertTrue(run_queue.is_covered({"result": result}), result)

    def test_not_covered(self):
        for outcome in (None, {}, {"result": "needs-human"}, {"result": "weird"}):
            self.assertFalse(run_queue.is_covered(outcome), outcome)

    def test_parses_duplicate_final_line(self):
        text = ('done\n{"issue": 7, "result": "duplicate", '
                '"pr": "https://github.com/me/app/pull/3", "summary": "same bug"}')
        self.assertTrue(run_queue.is_covered(run_queue.parse_final_line(text)))


class ProcessIssueTests(unittest.TestCase):
    """process_issue: covered results leave labels to the agent; others go to a human."""

    def run_with(self, outcome):
        calls = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ghc, "set_labels",
                                  lambda repo, n, add=(), remove=():
                                  calls.append(("set_labels", n, list(add), list(remove)))), \
                mock.patch.object(ghc, "comment",
                                  lambda repo, n, body: calls.append(("comment", n))), \
                mock.patch.object(ghc, "clone", lambda repo, dest: Path(dest).mkdir()), \
                mock.patch.object(run_queue, "run_agent", lambda *a: outcome):
            result = run_queue.process_issue(make_cfg(Path(tmp)), "me/app", 7)
        return result, calls

    def test_duplicate_is_not_sent_to_a_human(self):
        result, calls = self.run_with({"result": "duplicate", "pr": "https://x/pull/3"})
        self.assertEqual(result, "duplicate")
        # Only the initial claim; no needs-human label, no "ended without a result" comment.
        self.assertEqual(calls, [("set_labels", 7, [LABELS["in_progress"]], [LABELS["queued"]])])

    def test_updated_pr_is_not_sent_to_a_human(self):
        result, calls = self.run_with({"result": "updated-pr", "pr": "https://x/pull/3"})
        self.assertEqual(result, "updated-pr")
        self.assertEqual(len(calls), 1)

    def test_unknown_result_goes_to_a_human(self):
        result, calls = self.run_with({"result": "something-else"})
        self.assertEqual(result, "needs-human")
        self.assertIn(("comment", 7), calls)
        self.assertEqual(calls[-1][2], [LABELS["needs_human"]])

    def test_needs_human_gets_label_without_crash_comment(self):
        result, calls = self.run_with({"result": "needs-human"})
        self.assertEqual(result, "needs-human")
        self.assertNotIn(("comment", 7), calls)


if __name__ == "__main__":
    unittest.main()
