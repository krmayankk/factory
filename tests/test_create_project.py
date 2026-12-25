"""The all-or-nothing invariant of create_project.sh, exercised with a fake `gh`.

Invariant: a project repository never stays reachable without its guardrails. If a step
fails after the repository exists, the script must archive it and exit non-zero; if it
fails before, it must not touch anything.
"""
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
IDEA = textwrap.dedent("""\
    ---
    name: spot-price-tracker
    visibility: public
    cloud: none
    monthly_cap_usd: 0
    ---

    ## Problem
    GPU spot prices swing by region and hour; nobody watches them.

    ## Smallest useful version
    A page showing today's cheapest region for one instance type.

    ## How we'll know it works
    The page's price matches the public pricing data within one refresh.

    ## Cost
    $0: GitHub Pages plus a scheduled Action reading public data.

    ## Kill criteria
    If the data needs credentials to read, stop and archive.
    """)

# A fake gh: logs every call; fails the call whose arguments contain $FAIL_ON.
FAKE_GH = textwrap.dedent("""\
    #!/usr/bin/env bash
    echo "$*" >> "$GH_LOG"
    if [ -n "${FAIL_ON:-}" ] && [[ "$*" == *"$FAIL_ON"* ]]; then
      echo "simulated failure" >&2; exit 1
    fi
    case "$*" in *--jq\\ .id*) echo 42 ;; *--jq\\ .number*) echo 7 ;; esac
    """)

# A fake git: real git for everything local; `push` is logged and never leaves the
# machine (it fails when $FAIL_ON is "git-push").
FAKE_GIT = textwrap.dedent("""\
    #!/usr/bin/env bash
    if [[ " $* " == *" push "* ]]; then
      echo "git push" >> "$GH_LOG"
      [ "${FAIL_ON:-}" = git-push ] && { echo "simulated push failure" >&2; exit 1; }
      exit 0
    fi
    exec "$REAL_GIT" "$@"
    """)


class CreateProjectAllOrNothing(unittest.TestCase):
    def run_script(self, fail_on: str, claude_token: str = "") -> tuple[int, list[str]]:
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "bin").mkdir()
            gh = d / "bin" / "gh"
            gh.write_text(FAKE_GH)
            gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
            git = d / "bin" / "git"
            git.write_text(FAKE_GIT)
            git.chmod(git.stat().st_mode | stat.S_IEXEC)
            log = d / "gh.log"
            log.touch()
            idea = ROOT / "ideas" / "spot-price-tracker.md"
            idea.write_text(IDEA)
            try:
                env = dict(os.environ, PATH=f"{d / 'bin'}:{os.environ['PATH']}",
                           GH_LOG=str(log), FAIL_ON=fail_on, OWNER="labs",
                           APPROVER="someone", GH_TOKEN="fake", FACTORY_REPO="me/factory",
                           APP_SLUG="factory-provisioner",
                           CLAUDE_CODE_OAUTH_TOKEN=claude_token,
                           REAL_GIT=shutil.which("git"))
                r = subprocess.run(["bash", str(ROOT / "scripts" / "create_project.sh"),
                                    str(idea)], env=env, capture_output=True, text=True)
            finally:
                idea.unlink()
            return r.returncode, log.read_text().splitlines()

    def test_failure_after_creation_archives_the_repo(self):
        # The bot-id lookup happens after the repo exists and before any git push.
        code, calls = self.run_script(fail_on="%5Bbot%5D")
        self.assertNotEqual(code, 0)
        self.assertTrue(any(c.startswith("api -X POST orgs/labs/repos") for c in calls), calls)
        self.assertIn("api -X PATCH repos/labs/spot-price-tracker -F archived=true --silent",
                      calls)

    def test_failure_before_creation_touches_nothing(self):
        code, calls = self.run_script(fail_on="orgs/labs/repos")
        self.assertNotEqual(code, 0)
        self.assertFalse(any("archived=true" in c for c in calls), calls)


    def test_success_applies_every_guardrail_and_pages(self):
        code, calls = self.run_script(fail_on="")
        self.assertEqual(code, 0, calls)
        self.assertIn("git push", calls)
        rulesets = [c for c in calls if c.startswith("api -X POST repos/labs/spot-price-tracker/rulesets")]
        self.assertEqual(len(rulesets), 2, calls)  # `main` + `only admin merges`
        self.assertTrue(any("ruleset-only-admin-merges.json" in c for c in rulesets))
        self.assertTrue(any("environments/live" in c for c in calls))
        self.assertTrue(any("secret_scanning" in c or "PATCH repos/labs/spot-price-tracker --silent" in c
                            for c in calls))
        self.assertTrue(any("repos/labs/spot-price-tracker/pages" in c for c in calls))
        self.assertTrue(any("homepage=https://labs.github.io/spot-price-tracker/" in c
                            for c in calls), calls)
        self.assertFalse(any("archived=true" in c for c in calls), calls)

    def test_pages_failure_warns_but_keeps_the_guarded_repo(self):
        code, calls = self.run_script(fail_on="/pages")
        self.assertEqual(code, 0, calls)
        self.assertFalse(any("archived=true" in c for c in calls), calls)

    def test_push_failure_archives_the_repo(self):
        code, calls = self.run_script(fail_on="git-push")
        self.assertNotEqual(code, 0)
        self.assertIn("api -X PATCH repos/labs/spot-price-tracker -F archived=true --silent", calls)

    def test_second_ruleset_failure_archives_the_repo(self):
        code, calls = self.run_script(fail_on="ruleset-only-admin-merges")
        self.assertNotEqual(code, 0)
        self.assertIn("api -X PATCH repos/labs/spot-price-tracker -F archived=true --silent", calls)

    # F1.2 — the build agent. None of these steps is a guardrail: failures warn and
    # leave a guarded repo, never an archived one.
    def test_agent_starts_with_token_secret_only_after_main_only_policy(self):
        code, calls = self.run_script(fail_on="", claude_token="tok")
        self.assertEqual(code, 0, calls)
        env = calls.index("api -X PUT repos/labs/spot-price-tracker/environments/agent --silent --input -")
        policy = next(i for i, c in enumerate(calls)
                      if c.startswith("api -X POST repos/labs/spot-price-tracker/environments/agent/deployment-branch-policies"))
        secret = calls.index("secret set CLAUDE_CODE_OAUTH_TOKEN --env agent --repo labs/spot-price-tracker")
        issue = next(i for i, c in enumerate(calls) if c.startswith("api -X POST repos/labs/spot-price-tracker/issues --jq .number"))
        label = calls.index("api -X POST repos/labs/spot-price-tracker/issues/7/labels -f labels[]=agent:build --silent")
        self.assertLess(env, policy)
        self.assertLess(policy, secret)
        self.assertLess(secret, label)
        self.assertLess(issue, label)
        self.assertFalse(any("tok" in c.split() for c in calls), "token must not be on a command line")

    def test_no_token_opens_issue_but_does_not_start_the_agent(self):
        code, calls = self.run_script(fail_on="")
        self.assertEqual(code, 0, calls)
        self.assertFalse(any("environments/agent" in c or "secret set" in c for c in calls), calls)
        self.assertTrue(any(c.startswith("api -X POST repos/labs/spot-price-tracker/issues --jq .number") for c in calls))
        self.assertFalse(any("labels[]=agent:build" in c for c in calls), calls)

    def test_agent_policy_failure_never_sets_the_secret_and_keeps_the_repo(self):
        code, calls = self.run_script(fail_on="environments/agent/deployment-branch-policies",
                                      claude_token="tok")
        self.assertEqual(code, 0, calls)
        self.assertFalse(any("secret set" in c for c in calls), calls)
        self.assertFalse(any("labels[]=agent:build" in c for c in calls), calls)
        self.assertFalse(any("archived=true" in c for c in calls), calls)

    def test_issue_failure_warns_and_keeps_the_repo(self):
        code, calls = self.run_script(fail_on="/issues", claude_token="tok")
        self.assertEqual(code, 0, calls)
        self.assertFalse(any("archived=true" in c for c in calls), calls)


if __name__ == "__main__":
    unittest.main()
