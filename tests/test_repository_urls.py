"""Every project says where its repository is, whether it holds only a design, design and code, or code for a design elsewhere (design 4.10).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import repositories as r
from signing import dialogue
from support import Project, commit, ready

from ayuna_specmaker.system.repositories import repositories, url_problem

GOOD = ("https://git.example.com/acme/app.git", "https://git.example.com:8443/a/b", "ssh://git@git.example.com:22/acme/app.git", "git@git.example.com:acme/app.git", "ssh://git.example.com/app")
BAD = ("", "app", "/srv/app.git", "../app", "file:///srv/app.git", "http://git.example.com/app", "ext::sh -c touch% /tmp/x", "--upload-pack=x", "-oProxyCommand=x@h:a", "ssh://-oProxyCommand=x/a",
       "https://git.example.com", "https://git.example.com/a b", "https://[x/a", "git://h/a")


def only_design(p: Project) -> None:
    r.designed(p)


def one_repository(p: Project) -> None:
    r.designed(p, here=True)


class Urls(unittest.TestCase):
    def test_the_forms(self) -> None:
        for url in GOOD:
            self.assertEqual(url_problem(url), "", url)
        for url in BAD:
            self.assertIn("is no URL", url_problem(url), url)
        for url in ("https://me:secret@git.example.com/a", "https://token@git.example.com/a", "ssh://git:secret@git.example.com/a"):
            self.assertIn("is committed", url_problem(url))
            self.assertNotIn("secret", url_problem(url).replace("or a secret", ""))

    def test_only_the_section_counts(self) -> None:
        text = "- app: https://h/wrong\n\n## Projects\n\nWords.\n- **Repository**: `https://h/a:b`\n- `app`: git@h:a/b\n\n## Next\n\n- lib: https://h/wrong\n"
        self.assertEqual(repositories(text), {"repository": "https://h/a:b", "app": "git@h:a/b"})


class Mandatory(unittest.TestCase):
    def project(self, make) -> Project:
        p = ready(make)
        self.addCleanup(p.cleanup)
        return p

    def no(self, p: Project, *args: str) -> str:
        q = p.run(*args, ok=False)
        return q.stdout + q.stderr

    def put(self, p: Project, old: str, new: str) -> None:
        pm = p.tmp / "specmaker/project.md"
        self.assertEqual(pm.read_text().count(old), 1)
        pm.write_text(pm.read_text().replace(old, new))

    def check_own(self, p: Project) -> None:
        line = f"- Repository: {p.repository}\n"
        for said, why in (("", "doesn't say where this project's repository is"), ("- Repository:\n", "doesn't say where"), ("- Repository: TODO\n", "'TODO' is no URL"),
                          ("<!-- " + line.strip() + " -->\n", "doesn't say where")):
            self.put(p, line, said or "\n<!-- gone -->\n")
            for args in (("next",), ("new", "other"), ("check", "other"), ("design", "--lint"), ("audit", "--allow-unsigned"), ("doctor",)):
                self.assertIn(why, self.no(p, *args), args)
            p.run("status")
            self.put(p, said or "\n<!-- gone -->\n", line)
        p.run("next")

    def test_in_a_repository_with_only_the_design(self) -> None:
        self.check_own(self.project(only_design))

    def test_in_one_repository_for_design_and_code(self) -> None:
        self.check_own(self.project(one_repository))

    def test_in_a_repository_that_builds_a_design_from_elsewhere(self) -> None:
        d, p = self.project(only_design), Project()
        self.addCleanup(p.cleanup)
        r.linked(p, "lib-repo", d)
        self.check_own(p)
        line = f"- Design repository: {r.url('system-design')}\n"
        for said, why in (("", "and not where its repository is"), ("- Design repository: none yet\n", "'none yet' is no URL")):
            self.put(p, line, said or "\n<!-- gone -->\n")
            for args in (("next",), ("new", "other"), ("status",), ("audit", "--allow-unsigned"), ("doctor",)):
                self.assertIn(why, self.no(p, *args), args)
            self.put(p, said or "\n<!-- gone -->\n", line)

    def test_the_design_names_every_repository_that_builds_it(self) -> None:
        p = self.project(only_design)
        self.put(p, f"- app-repo: {r.url('app-repo')}\n", "")
        why = "the repository of 'app-repo' is missing: ask the user for its URL"
        for args in (("design", "--lint"), ("doctor",), ("audit", "--allow-unsigned")):
            self.assertIn(why, self.no(p, *args), args)
        with self.assertRaisesRegex(AssertionError, why):                       # no design is approved before it is there
            r.design_change(p, "better-a", r.page("lib-a", "The system SHALL work well.", "modified"))
        self.put(p, "- lib-repo:", "- app-repo: none yet\n- lib-repo:")          # a repository that nobody has created
        p.run("design", "--lint")
        self.put(p, "- app-repo: none yet", "- app-repo: here")
        self.assertIn("the repository of 'app-repo': 'here' is no URL", self.no(p, "design", "--lint"))


class Asked(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()
        self.addCleanup(self.p.cleanup)
        self.p.repository = ""
        self.pm = self.p.tmp / "specmaker/project.md"

    def init(self, *args: str, ok: bool = False) -> str:
        q = self.p.run("init", *args, ok=ok)
        return q.stdout + q.stderr

    def test_without_an_answer_nothing_is_created(self) -> None:
        self.assertIn("the URL of this project's repository is missing", self.init())
        self.assertIn("is no URL", self.init("--repository", "app"))
        link = ("--repository", "none yet", "--design-project", "system-design", "--project", "lib-repo")
        self.assertIn("--design-repository is missing", self.init(*link))
        self.assertIn("is no URL", self.init(*link, "--design-repository", "none yet"))
        self.assertFalse((self.p.tmp / "specmaker").exists())
        self.init(*link, "--design-repository", r.url("system-design"), ok=True)
        text = self.pm.read_text()
        self.assertIn(f"- Repository: none yet\n- Design project: system-design\n- Design repository: {r.url('system-design')}\n- This project: lib-repo\n", text)
        self.assertEqual(text.count("## Projects"), 1)

    def test_what_git_knows_is_taken_and_a_secret_is_not(self) -> None:
        self.p.sh("git remote add origin https://me:secret@git.example.com/acme/app.git")
        self.assertIn("is missing", self.init())
        self.p.sh("git remote set-url origin git@git.example.com:acme/app.git")
        self.init(ok=True)
        self.assertIn("- Repository: git@git.example.com:acme/app.git\n", self.pm.read_text())
        self.assertIn("If it moved, a person changes the line", self.init("--repository", "git@git.example.com:acme/other.git"))

    def test_a_person_is_asked_until_the_answer_is_one(self) -> None:
        self.p.sh("git remote add origin git@git.example.com:acme/app.git")
        env = {**__import__("os").environ, "SPECMAKER_ALLOWED_SIGNERS": str(self.p.tmp / ".git/none")}
        code, out = dialogue(self.p, env, "init", "--design-project", "system-design", "--project", "lib-repo",
                             answers=[("people and CI fetch the design: ", "here"), ("people and CI fetch the design: ", r.url("system-design")), ("acme/app.git]: ", ""), ("signing key now?", "n")])
        self.assertEqual(code, 0, out)
        self.assertIn("- Repository: git@git.example.com:acme/app.git\n", self.pm.read_text())

    def test_update_adds_it_to_a_project_from_before(self) -> None:
        self.init("--repository", "none yet", ok=True)
        self.pm.write_text(self.pm.read_text().replace("- Repository: none yet\n", ""))
        commit(self.p)
        self.assertIn("is missing", self.p.run("update", ok=False).stderr)
        self.p.run("update", "--repository", self.p.__class__.repository, say="y\n" * 3)
        self.assertIn("## Projects\n", self.pm.read_text())
        self.assertIn(f"- Repository: {self.p.__class__.repository}\n", self.pm.read_text())
        self.p.run("next")


if __name__ == "__main__":
    unittest.main()
