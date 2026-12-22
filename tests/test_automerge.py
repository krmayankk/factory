import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import automerge as am  # noqa: E402

REPO = "labs/spot"
OWNER_LOGIN = "owner"
AUTHORS = {am.AGENT, OWNER_LOGIN}
SHA = "a" * 40


def pr(**over):
    base = {"number": 7, "draft": False, "user": {"login": am.AGENT}, "labels": [],
            "base": {"ref": "main"},
            "head": {"sha": SHA, "repo": {"full_name": REPO}}}
    base.update(over)
    return base


GREEN = [{"name": "checks", "status": "completed", "conclusion": "success"}]
NO_STATUS = {"state": "pending", "total_count": 0}


class FakeApi:
    """Answers GETs from a table keyed by path prefix; records every write."""

    def __init__(self, files=None, checks=None, status=None, reviews=None, envs=None,
                 pulls=None, rulesets=None, ruleset=None, missing=False):
        self.files = [{"filename": "site/index.html"}] if files is None else files
        self.checks = GREEN if checks is None else checks
        self.status = status or NO_STATUS
        self.reviews = reviews or []
        self.envs = envs or []
        self.pulls = [pr()] if pulls is None else pulls
        self.rulesets = rulesets if rulesets is not None else [{"id": 1, "name": am.RULESET}]
        self.ruleset = ruleset or {"id": 1, "name": am.RULESET, "bypass_actors": [
            {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}]}
        self.missing = missing
        self.writes = []

    def __call__(self, method, path, body=None):
        if method != "GET":
            self.writes.append((method, path, body))
            return {}
        page2 = "page=2" in path
        if "/environments" in path:
            if self.missing:
                raise am.ApiError("GET x: Not Found (HTTP 404)")
            return {"environments": [] if page2 else [
                n if isinstance(n, dict) else {"name": n} for n in self.envs]}
        if "/files" in path:
            return [] if page2 else self.files
        if "/check-runs" in path:
            return {"check_runs": [] if page2 else self.checks}
        if path.endswith("/status"):
            return self.status
        if "/reviews" in path:
            return [] if page2 else self.reviews
        if "/pulls?" in path:
            return [] if page2 else self.pulls
        if "/rulesets/" in path:
            return self.ruleset
        if "/rulesets" in path:
            return [] if page2 else self.rulesets
        raise AssertionError(f"unexpected GET {path}")


class Decide(unittest.TestCase):
    def verdict(self, api=None, **over):
        return am.decide(api or FakeApi(), REPO, pr(**over), AUTHORS)

    def test_green_agent_pr_on_ordinary_files_merges(self):
        self.assertEqual(self.verdict(), (True, "all rules hold"))

    def test_owner_session_pr_merges(self):
        self.assertTrue(self.verdict(user={"login": OWNER_LOGIN})[0])

    def test_stranger_draft_fork_wrong_base_and_hold_wait(self):
        cases = {
            "not the build agent": {"user": {"login": "mallory"}},
            "draft": {"draft": True},
            "fork": {"head": {"sha": SHA, "repo": {"full_name": "mallory/spot"}}},
            "deleted fork": {"head": {"sha": SHA, "repo": None}},
            "not main": {"base": {"ref": "release"}},
            "hold": {"labels": [{"name": "hold"}]},
        }
        for name, over in cases.items():
            with self.subTest(name):
                self.assertFalse(self.verdict(**over)[0])

    def test_owner_only_paths_wait(self):
        # S2: an auto pull request that touches a workflow or a guardrail is the owner's.
        for path in (".github/workflows/ci.yml", ".github/dependabot.yml",
                     ".GitHub/workflows/x.yml", ".factory/agent.json", "CLAUDE.md",
                     "proposed-workflows/digest.yml"):
            with self.subTest(path):
                ok, why = self.verdict(FakeApi(files=[{"filename": "a.py"},
                                                      {"filename": path}]))
                self.assertFalse(ok)
                self.assertIn("owner-only", why)

    def test_renaming_a_protected_file_away_waits(self):
        files = [{"filename": "old-ci.yml", "previous_filename": ".github/workflows/ci.yml"}]
        self.assertFalse(self.verdict(FakeApi(files=files))[0])

    def test_lookalike_paths_are_ordinary(self):
        files = [{"filename": "docs/.github/x.yml"}, {"filename": "github/y"},
                 {"filename": "docs/CLAUDE.md"}, {"filename": "CLAUDE.md.bak"}]
        self.assertEqual(am.protected_paths(files), ["CLAUDE.md.bak"])

    def test_empty_or_huge_pull_request_waits(self):
        self.assertFalse(self.verdict(FakeApi(files=[]))[0])

    def test_checks_must_be_green_and_finished(self):
        bad = {
            "running": [{"name": "checks", "status": "in_progress", "conclusion": None}],
            "failed": [{"name": "checks", "status": "completed", "conclusion": "failure"}],
            "cancelled": [{"name": "checks", "status": "completed", "conclusion": "cancelled"}],
            "other job failed": GREEN + [{"name": "sentinel", "status": "completed",
                                          "conclusion": "failure"}],
            "required job missing": [{"name": "lint", "status": "completed",
                                      "conclusion": "success"}],
            "required job skipped": [{"name": "checks", "status": "completed",
                                      "conclusion": "skipped"}],
            "no checks at all": [],
        }
        for name, checks in bad.items():
            with self.subTest(name):
                self.assertFalse(self.verdict(FakeApi(checks=checks))[0])

    def test_skipped_side_job_is_fine(self):
        checks = GREEN + [{"name": "deploy", "status": "completed", "conclusion": "skipped"}]
        self.assertTrue(self.verdict(FakeApi(checks=checks))[0])

    def test_failing_commit_status_waits(self):
        self.assertFalse(self.verdict(FakeApi(status={"state": "failure", "total_count": 1}))[0])
        self.assertTrue(self.verdict(FakeApi(status={"state": "success", "total_count": 1}))[0])

    def test_requested_changes_wait_until_withdrawn(self):
        asked = [{"user": {"login": "sentinel"}, "state": "CHANGES_REQUESTED"}]
        self.assertFalse(self.verdict(FakeApi(reviews=asked))[0])
        later = asked + [{"user": {"login": "sentinel"}, "state": "COMMENTED"}]
        self.assertFalse(self.verdict(FakeApi(reviews=later))[0])
        approved = asked + [{"user": {"login": "sentinel"}, "state": "APPROVED"}]
        self.assertTrue(self.verdict(FakeApi(reviews=approved))[0])


class MergeAll(unittest.TestCase):
    def run_merge(self, api, modes=None, dry_run=False):
        merges = []

        def merge_api(method, path, body=None):
            merges.append((method, path, body))
        rows = am.merge_all(api, merge_api, "labs", OWNER_LOGIN,
                            modes or {"spot": "auto"}, dry_run)
        return rows, merges

    def test_merges_with_the_checked_sha_and_only_through_the_merge_token(self):
        api = FakeApi()
        rows, merges = self.run_merge(api)
        self.assertEqual(merges, [("PUT", "repos/labs/spot/pulls/7/merge",
                                   {"merge_method": "squash", "sha": SHA})])
        self.assertEqual(api.writes, [])  # the read token never writes
        self.assertEqual(rows[0][:2], ("labs/spot#7", "merged"))

    def test_dry_run_merges_nothing(self):
        rows, merges = self.run_merge(FakeApi(), dry_run=True)
        self.assertEqual(merges, [])
        self.assertEqual(rows[0][1], "would merge")

    def test_manual_projects_are_never_looked_at(self):
        rows, merges = self.run_merge(FakeApi(), modes={"spot": "manual"})
        self.assertEqual((rows, merges), ([], []))

    def test_project_with_a_secrets_environment_is_skipped(self):
        rows, merges = self.run_merge(FakeApi(envs=["github-pages", "agent", "x"]))
        self.assertEqual(merges, [])
        self.assertEqual(rows[0][1], "skipped")
        self.assertIn("x", rows[0][2])

    def test_live_is_fine_only_while_the_owner_must_approve_it(self):
        gated = {"name": "live", "protection_rules": [{"type": "required_reviewers"}]}
        _, merges = self.run_merge(FakeApi(envs=["github-pages", gated]))
        self.assertEqual(len(merges), 1)
        for ungated in ({"name": "live"}, {"name": "live", "protection_rules": []},
                        {"name": "live", "protection_rules": [{"type": "branch_policy"}]}):
            with self.subTest(ungated):
                rows, merges = self.run_merge(FakeApi(envs=[ungated]))
                self.assertEqual(merges, [])
                self.assertIn("no required reviewer", rows[0][2])

    def test_a_reviewer_does_not_excuse_any_other_environment(self):
        other = {"name": "x", "protection_rules": [{"type": "required_reviewers"}]}
        _, merges = self.run_merge(FakeApi(envs=[other]))
        self.assertEqual(merges, [])

    def test_standard_environments_are_fine(self):
        _, merges = self.run_merge(FakeApi(envs=["github-pages", "agent"]))
        self.assertEqual(len(merges), 1)

    def test_a_refused_merge_is_reported_not_raised(self):
        def merge_api(*_):
            raise am.ApiError("PUT x: Head branch was modified (HTTP 409)")
        rows = am.merge_all(FakeApi(), merge_api, "labs", OWNER_LOGIN, {"spot": "auto"}, False)
        self.assertEqual(rows[0][1], "merge refused")


class Rules(unittest.TestCase):
    APP = 4242
    ADMIN = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}
    BOT = {"actor_id": APP, "actor_type": "Integration", "bypass_mode": "pull_request"}

    def test_auto_adds_the_app_once(self):
        self.assertEqual(am.desired_bypass([self.ADMIN], self.APP, True), [self.ADMIN, self.BOT])
        self.assertIsNone(am.desired_bypass([self.ADMIN, self.BOT], self.APP, True))

    def test_manual_removes_the_app_and_nothing_else(self):
        self.assertEqual(am.desired_bypass([self.ADMIN, self.BOT], self.APP, False), [self.ADMIN])
        self.assertIsNone(am.desired_bypass([self.ADMIN], self.APP, False))

    def test_a_wider_bypass_is_narrowed_to_pull_requests(self):
        wide = dict(self.BOT, bypass_mode="always")
        self.assertEqual(am.desired_bypass([self.ADMIN, wide], self.APP, True),
                         [self.ADMIN, self.BOT])

    def test_another_apps_bypass_is_left_alone(self):
        other = {"actor_id": 1, "actor_type": "Integration", "bypass_mode": "always"}
        self.assertIsNone(am.desired_bypass([self.ADMIN, other], self.APP, False))

    def test_app_id_comes_from_the_variable_or_the_apps_own_token(self):
        calls = []

        def admin_api(method, path, body=None):
            calls.append(path)
            return {"id": self.APP}
        self.assertEqual(am.app_id_from("77", "bot", admin_api), 77)
        self.assertEqual(calls, [])
        self.assertEqual(am.app_id_from("", "bot", admin_api), self.APP)
        self.assertEqual(calls, ["apps/bot"])
        with self.assertRaises(am.ApiError):
            am.app_id_from("7; rm", "bot", admin_api)

    def test_sync_updates_only_the_bypass_list(self):
        api = FakeApi()
        rows = am.sync_rules(api, api, "labs", self.APP, {"spot": "auto"})
        self.assertEqual(api.writes, [("PUT", "repos/labs/spot/rulesets/1",
                                       {"bypass_actors": [self.ADMIN, self.BOT]})])
        self.assertIn("auto", rows[0][1])

    def test_sync_takes_the_app_out_when_a_secrets_environment_appears(self):
        api = FakeApi(envs=["x"], ruleset={"id": 1, "bypass_actors": [self.ADMIN, self.BOT]})
        am.sync_rules(api, api, "labs", self.APP, {"spot": "auto"})
        self.assertEqual(api.writes[0][2], {"bypass_actors": [self.ADMIN]})

    def test_sync_skips_missing_repos_and_unexpected_rulesets(self):
        self.assertEqual(am.sync_rules(FakeApi(missing=True), FakeApi(), "labs", self.APP,
                                       {"spot": "auto"}), [])
        api = FakeApi(rulesets=[])
        rows = am.sync_rules(api, api, "labs", self.APP, {"spot": "auto"})
        self.assertEqual(api.writes, [])
        self.assertEqual(rows[0][1], "left alone")


class Modes(unittest.TestCase):
    def test_every_idea_on_this_branch_has_a_mode(self):
        modes = am.idea_modes()
        self.assertTrue(modes)
        self.assertLessEqual(set(modes.values()), {"auto", "manual"})


if __name__ == "__main__":
    unittest.main()
