"""Rule S7: only the owner and the factory bot start the build agent, only through the
label, an @claude comment, or a manual run."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from agent_gate import decide  # noqa: E402

CFG = {"approver": "owner", "factory_bot": "factory-provisioner[bot]", "label": "agent:build"}


class Gate(unittest.TestCase):
    def test_factory_bot_labelling_the_build_issue_starts_it(self):
        self.assertTrue(decide(CFG, "issues", "factory-provisioner[bot]", "agent:build", "", "7")[0])

    def test_owner_label_and_comment_and_dispatch_start_it(self):
        self.assertTrue(decide(CFG, "issues", "owner", "agent:build", "", "3")[0])
        self.assertTrue(decide(CFG, "issue_comment", "owner", "", "please @claude fix CI", "3")[0])
        self.assertTrue(decide(CFG, "workflow_dispatch", "owner", "", "", "3")[0])

    def test_strangers_and_other_bots_never_start_it(self):
        for actor in ("stranger", "claude[bot]", "dependabot[bot]", "Owner", ""):
            for event, label, body in (("issues", "agent:build", ""),
                                       ("issue_comment", "", "@claude do it"),
                                       ("workflow_dispatch", "", "")):
                self.assertFalse(decide(CFG, event, actor, label, body, "3")[0], (actor, event))

    def test_wrong_label_plain_comment_or_bad_number_do_not_start_it(self):
        self.assertFalse(decide(CFG, "issues", "owner", "bug", "", "3")[0])
        self.assertFalse(decide(CFG, "issue_comment", "owner", "", "thanks!", "3")[0])
        for n in ("", "0", "abc", "3; rm -rf /", "12345678"):
            self.assertFalse(decide(CFG, "workflow_dispatch", "owner", "", "", n)[0], n)

    def test_pr_comments_only_on_the_agents_or_owners_pull_requests(self):
        self.assertTrue(decide(CFG, "issue_comment", "owner", "", "@claude fix", "7",
                               is_pr=True, pr_author="claude[bot]")[0])
        self.assertTrue(decide(CFG, "issue_comment", "owner", "", "@claude fix", "7",
                               is_pr=True, pr_author="owner")[0])
        for author in ("stranger", "dependabot[bot]", ""):
            self.assertFalse(decide(CFG, "issue_comment", "owner", "", "@claude fix", "7",
                                    is_pr=True, pr_author=author)[0], author)
        # On a plain issue the author does not matter: no pull request code is run.
        self.assertTrue(decide(CFG, "issue_comment", "owner", "", "@claude go", "7",
                               is_pr=False, pr_author="stranger")[0])

    def test_other_events_never_start_it(self):
        self.assertFalse(decide(CFG, "pull_request", "owner", "agent:build", "@claude", "3")[0])

    def test_script_writes_outputs_from_its_own_agent_json(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            (d / "agent_gate.py").write_text((ROOT / "scripts" / "agent_gate.py").read_text())
            (d / "agent.json").write_text(json.dumps(CFG))
            out = d / "out"
            env = dict(os.environ, EVENT="issues", ACTOR="owner", LABEL="agent:build",
                       ISSUE="5", GITHUB_OUTPUT=str(out))
            subprocess.run([sys.executable, str(d / "agent_gate.py")], env=env, check=True,
                           capture_output=True)
            self.assertEqual(out.read_text().splitlines(),
                             ["run=true", "issue=5", "bot=factory-provisioner[bot]"])

    def test_template_renders_into_the_gate_config(self):
        tmpl = (ROOT / "template" / ".factory" / "agent.json.tmpl").read_text()
        cfg = json.loads(tmpl.replace("{{APPROVER}}", "owner").replace("{{APP_SLUG}}", "factory-provisioner"))
        self.assertEqual(cfg, CFG)


if __name__ == "__main__":
    unittest.main()
