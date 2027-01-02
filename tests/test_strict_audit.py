"""What CI must not let through: an empty check, unsigned designs, settings that weaken it, code that no change builds (design 8.5, 10).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import repositories as r
from support import Project, commit, ready, sign
from test_pull_request import CID, Case, design_signed, sprint_signed, with_pages
from test_repository_urls import only_design

from ayuna_specmaker.system.repositories import url_problem

ALONE = "edited beside other work; that goes into a pull request of its own"


class Compared(Case):
    def test_there_is_something_to_check(self) -> None:
        """A host variable that names the source branch, or a checkout of the target."""
        p = self.project(sprint_signed)
        self.fails("there is nothing to check", base="feat")
        p.sh("git checkout -q main")
        self.fails("there is nothing to check")

    def test_code_that_waits_for_a_build_needs_a_change(self) -> None:
        """The design is signed, and somebody builds it without a sprint, in a file that no boundary names."""
        p = self.project(design_signed)
        p.sh("git checkout -q main && git merge -q feat && git checkout -qb small")
        p.write("src/impl.py", "sneaked in\n")
        commit(p)
        self.fails("src/impl.py: belongs to app, and no change is there that builds it")

    def test_no_program_hides_in_the_workspace(self) -> None:
        p = self.project(sprint_signed)
        p.write("specmaker/gate.sh", "true\n")
        commit(p)
        self.fails("specmaker/gate.sh: no signature covers this folder")
        self.assertIn("specmaker/gate.sh", p.run("audit", "--allow-unsigned", ok=False).stdout)

    def test_the_verdict_names_code_without_a_change(self) -> None:
        p = self.project(design_signed)
        p.sh("git checkout -q main && git merge -q feat && git checkout -qb small")
        p.write("README.md", "typo\n")
        commit(p)
        self.assertRegex(self.passes(), r"# specmaker audit: PASS.*; 1 file\(s\) changed without a change")


class Settings(Case):
    def test_what_checks_rely_on_is_edited_alone(self) -> None:
        p = self.project(with_pages)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text() + "\n## More\n\n- Main branch: main\n")
        commit(p)
        p.sh("git branch -f main")
        good = pm.read_text()
        gate = next(ln for ln in good.splitlines() if ln.startswith("- test: `"))
        url = next(ln for ln in good.splitlines() if ln.startswith("- Repository: http"))
        mode = next(ln for ln in good.splitlines() if ln.startswith("- Human gates: "))
        for old, new, what in ((gate, "- test: `true`", "'gate test'"), (url, "- Repository: https://git.example.com/another/one.git", "'repository'"),
                               (mode, "- Human gates: maybe", "'human gates'"), ("- Main branch: main", "- Main branch: feat", "'main branch'")):
            with self.subTest(what):
                pm.write_text(good.replace(old, new))
                p.write("src/x.py", f"{new!r}\n")
                commit(p)
                out = p.run("audit", "--allow-unsigned", "--base", p.sh("git rev-parse main").strip(), ok=None).stdout
                self.assertIn(f"project.md: {what}: {ALONE}", out)
        pm.write_text(good + "\n")
        commit(p)
        self.assertNotIn(ALONE, self.p.run("audit", "--allow-unsigned", "--base", "main", ok=None).stdout)


class Signer(Case):
    def test_it_sees_the_words_and_the_stops(self) -> None:
        from support import built
        from test_lite import TICKED, agreed
        p = self.project(agreed)
        p.run("sprint-start", CID, "1")
        for _ in range(3):
            p.run("attempt", CID, "S1", "--failed", "it does not work", ok=None)
        p.run("attempt", CID, "S1", "--resume", "the person said go on")
        built(p, backlog=TICKED)
        said = p.run("ask", CID, "sprint", "1").stdout
        for text in ("agreed in chat on ", "The words that were written down (L-0", "stopped (L-0", "went on, as written down (L-0", "the person said go on"):
            self.assertIn(text, said)
        commit(p)
        sign(p, "sprint", "1")
        self.assertIn("the person said go on", p.run("audit", "--allow-unsigned").stdout)


class Unsigned(unittest.TestCase):
    def test_a_signed_project_builds_no_unsigned_design(self) -> None:
        d, p = Project(), Project()
        self.addCleanup(d.cleanup)
        self.addCleanup(p.cleanup)
        r.designed(d)                                                       # unsigned
        r.linked(p, "lib-repo", d)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- Human gates: unsigned", "- Human gates: signed"))
        commit(p)
        why = "holds decisions that are unsigned, and this project only builds what somebody signed"
        self.assertIn(why, p.run("design", "--lint", ok=False).stdout)
        self.assertIn(why, p.run("audit", ok=False).stdout)
        self.assertNotIn(why, p.run("audit", "--allow-unsigned", ok=None).stdout)


class Urls(unittest.TestCase):
    def test_no_secret_gets_into_the_file_or_the_log(self) -> None:
        secret = "ghp_" + "0123456789abcdefghijklmnopqrstuvwxyz"          # in two parts, so that no scanner takes it for a real one
        for url in (f"https://git.example.com/a/b.git?private_token={secret}", f"https://git.example.com/a/b#{secret}", f"ssh://{secret}@git.example.com/a/b", f"{secret}@git.example.com:a/b",
                    f"http://{secret}@git.example.com/a/b", "glpat-abcdef@git.example.com:a/b", f"ftp://x:{secret}@h/a"):
            self.assertTrue(url_problem(url), url)
            self.assertNotIn(secret, url_problem(url))
            self.assertNotIn("glpat", url_problem(url))
        self.assertIn("is the example", url_problem("https://<host>/<path>"))

    def test_it_is_there_as_soon_as_git_has_one(self) -> None:
        p = ready(only_design)
        self.addCleanup(p.cleanup)
        pm = p.tmp / "specmaker/project.md"
        good = pm.read_text()
        pm.write_text(good.replace(f"- Repository: {Project.repository}", "- Repository: none yet"))
        self.assertNotEqual(pm.read_text(), good)
        commit(p)
        self.assertIn("neither CI nor other people can check this project", p.run("doctor", ok=None).stdout + p.run("next", ok=None).stdout)
        p.sh("git remote remove origin; git remote add origin https://git.example.com/acme/design.git")
        for args in (("next",), ("audit", "--allow-unsigned"), ("doctor",)):
            q = p.run(*args, ok=False)
            self.assertIn("says `none yet`, and Git fetches this project from somewhere", q.stdout + q.stderr)

    def test_each_project_has_its_own(self) -> None:
        p = ready(only_design)
        self.addCleanup(p.cleanup)
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace(r.url("app-repo"), r.url("lib-repo").replace("https://", "ssh://git@")))
        self.assertIn("is also that of", p.run("design", "--lint", ok=False).stdout)
        pm.write_text(pm.read_text().replace(f"- lib-repo: {r.url('lib-repo')}\n", ""))
        self.assertIn("the repository of 'lib-repo' is missing", p.run("audit", "--allow-unsigned", ok=False).stdout)


if __name__ == "__main__":
    unittest.main()
