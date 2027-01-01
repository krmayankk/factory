"""The README's project index lists every idea, safely, and CI catches a stale one."""
import pathlib
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import idea  # noqa: E402
import index  # noqa: E402

IDEA = textwrap.dedent("""\
    ---
    name: {name}
    visibility: public
    cloud: none
    monthly_cap_usd: 0
    {extra}
    ---

    ## Problem
    {problem}

    ## Smallest useful version
    A single static page that lists the three slowest things each morning.

    ## How we'll know it works
    The page loads on a phone and shows today's list within one refresh.

    ## Cost
    GitHub Pages and a scheduled Action on a public repo: $0 a month.

    ## Kill criteria
    If nobody opens the page for a month, archive the repository.
    """)


def write(d, name, problem="Things are slow. Very slow.", extra=""):
    p = pathlib.Path(d) / "ideas" / f"{name}.md"
    p.parent.mkdir(exist_ok=True)
    p.write_text(IDEA.format(name=name, problem=problem, extra=extra))
    return p


class Index(unittest.TestCase):
    def test_lists_every_idea_with_links_and_summary(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [write(d, "zeta-app", extra="summary: A tiny app"),
                     write(d, "alpha-app", problem="Too many tabs | and <b>noise</b>. More.")]
            out = index.block(paths, "Labs-Org")
        self.assertIn("2 projects so far", out)
        alpha, zeta = [l for l in out.splitlines() if l.startswith("| [")]
        self.assertTrue(alpha.startswith("| [alpha-app](https://github.com/Labs-Org/alpha-app) |"))
        self.assertIn("Too many tabs \\| and &lt;b&gt;noise&lt;/b&gt;.", alpha)  # escaped, first sentence
        self.assertIn("[site](https://labs-org.github.io/alpha-app/)", alpha)
        self.assertIn("| A tiny app |", zeta)

    def test_long_problem_is_cut(self):
        self.assertLessEqual(len(index.summary("## Problem\n" + "word " * 100 + ".")), index.MAX_SUMMARY + 1)

    def test_render_replaces_only_between_markers(self):
        readme = f"top\n{index.START}\nold\n{index.END}\nbottom\n"
        out = index.render(readme, [], "o")
        self.assertTrue(out.startswith("top\n") and out.endswith("\nbottom\n"))
        self.assertNotIn("old", out)
        self.assertIn("0 projects so far", out)

    def test_repo_readme_is_current(self):
        self.assertEqual(index.main(["--check"]), 0)


class SummaryField(unittest.TestCase):
    def errors(self, summary):
        with tempfile.TemporaryDirectory() as d:
            return idea.validate(write(d, "some-app", extra=f"summary: {summary}"), idea.load_config())

    def test_plain_summary_ok_and_markup_refused(self):
        self.assertEqual(self.errors("A daily digest of my bookmarks"), [])
        for bad in ("<script>x</script>", "a | b", "see [x](y)", "visit https://x.y", "x" * 121):
            self.assertTrue(self.errors(bad), bad)


if __name__ == "__main__":
    unittest.main()
