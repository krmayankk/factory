import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import toolkit as tk  # noqa: E402

HOUR = 3600


class Config(unittest.TestCase):
    def load(self, text=None):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            if text is not None:
                (root / tk.CONFIG).write_text(text)
            return tk.load_config(root)

    def test_missing_file_or_key_means_never_scheduled(self):
        self.assertEqual(self.load(), {"refresh_hours": 0, "pipeline_hours": 0})
        self.assertEqual(self.load('{"pipeline_hours": 6}'),
                         {"refresh_hours": 0, "pipeline_hours": 6})

    def test_bad_values_are_refused(self):
        for bad in ('{"pipeline_hours": -1}', '{"pipeline_hours": 0.5}',
                    '{"pipeline_hours": "6"}', '{"pipeline_hours": true}',
                    '{"pipeline_hours": 169}', '{"every": 1}', '[1]', 'not json'):
            with self.subTest(bad):
                with self.assertRaises(tk.ToolkitError):
                    self.load(bad)

    def test_the_shipped_template_config_is_valid_and_off(self):
        root = pathlib.Path(__file__).resolve().parent.parent / "template"
        self.assertEqual(tk.load_config(root), {"refresh_hours": 0, "pipeline_hours": 0})


class Due(unittest.TestCase):
    def test_manual_runs_and_pushes_are_always_due(self):
        for event in ("workflow_dispatch", "push"):
            self.assertTrue(tk.is_due(0, event, 5 * HOUR))

    def test_zero_hours_never_runs_on_a_schedule(self):
        self.assertFalse(tk.is_due(0, "schedule", 0))

    def test_one_scheduled_run_in_every_n_hours(self):
        due = [h for h in range(48) if tk.is_due(6, "schedule", h * HOUR + 420)]
        self.assertEqual(due, [0, 6, 12, 18, 24, 30, 36, 42])
        self.assertTrue(all(tk.is_due(1, "schedule", h * HOUR) for h in range(5)))


class Targets(unittest.TestCase):
    MK = "SHELL := bash\n.PHONY: test collect\ntest: lint ## checks\n\t@true\ncollect:\n\t@true\nVAR := x\n"

    def test_finds_defined_targets_only(self):
        self.assertTrue(tk.has_target(self.MK, "collect"))
        self.assertTrue(tk.has_target(self.MK, "test"))
        for absent in ("publish", "data", "VAR", "SHELL", "coll"):
            with self.subTest(absent):
                self.assertFalse(tk.has_target(self.MK, absent))

    def test_the_template_makefile_leaves_the_toolkit_targets_to_the_project(self):
        mk = (pathlib.Path(__file__).resolve().parent.parent / "template" / "Makefile").read_text()
        for t in ("collect", "publish", "data"):
            self.assertFalse(tk.has_target(mk, t), t)


class Preflight(unittest.TestCase):
    def test_names_every_missing_secret(self):
        self.assertEqual(tk.missing_secrets(["A", "B", "C"], {"A": "x", "B": ""}), ["B", "C"])
        self.assertEqual(tk.missing_secrets(["A"], {"A": "x"}), [])


class LlmReport(unittest.TestCase):
    def test_summarises_and_survives_garbage(self):
        s = tk.llm_summary(json.dumps({"subtype": "success", "is_error": False, "num_turns": 4,
                                       "permission_denials": [{"tool_name": "Bash"}],
                                       "result": "done\nok"}))
        self.assertIn("denied tools: Bash", s)
        self.assertIn("done ok", s)
        for junk in ("", "not json", "[1, 2]"):
            self.assertIn("unreadable", tk.llm_summary(junk))


class Notify(unittest.TestCase):
    def test_title_comes_from_the_heading(self):
        self.assertEqual(tk.split_notice("# This week\n\nThree things.\n", "2026-01-01"),
                         ("This week", "Three things."))
        self.assertEqual(tk.split_notice("Just text", "2026-01-01"),
                         ("Update 2026-01-01", "Just text"))
        title, body = tk.split_notice("# " + "x" * 300, "2026-01-01")
        self.assertEqual((len(title), body), (tk.TITLE_MAX, "(no details)"))

    def run_notify(self, fail_assign=False, label_exists=False):
        calls = []

        def api(method, path, body=None):
            calls.append((method, path, body))
            if path.endswith("/labels") and label_exists:
                raise tk.ToolkitError("already_exists")
            if method == "GET":
                return [{"number": 3}, {"number": 5}]
            if method == "POST" and path.endswith("/issues"):
                if fail_assign and body.get("assignees"):
                    raise tk.ToolkitError("cannot assign")
                return {"html_url": "https://example.test/9"}
            return {}
        url = tk.notify(api, "labs/spot", "# Hello\n\nBody", "owner", "2026-01-01")
        return url, calls

    def test_closes_earlier_notices_then_opens_one_assigned_to_the_owner(self):
        url, calls = self.run_notify(label_exists=True)
        self.assertEqual(url, "https://example.test/9")
        closed = [p for m, p, _ in calls if m == "PATCH"]
        self.assertEqual(closed, ["repos/labs/spot/issues/3", "repos/labs/spot/issues/5"])
        self.assertEqual(calls[-1][2], {"title": "Hello", "body": "Body",
                                        "labels": ["notify"], "assignees": ["owner"]})

    def test_posts_without_an_assignee_when_assigning_fails(self):
        url, calls = self.run_notify(fail_assign=True)
        self.assertEqual(url, "https://example.test/9")
        self.assertNotIn("assignees", calls[-1][2])


if __name__ == "__main__":
    unittest.main()
