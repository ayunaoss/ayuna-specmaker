"""The check that every Git host runs, `specmaker guide ci`: the script itself runs here, against real repositories (design 9).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import repositories as r
from support import SPECMAKER, Project, commit, ready

from ayuna_specmaker.setup.hosts import CHECK
from ayuna_specmaker.util import VERSION

UVX = f'#!/bin/sh\n[ "$1" = ayuna-specmaker@{VERSION} ] || {{ echo "another program: $1" >&2; exit 9; }}\nshift\nexec {SPECMAKER} "$@"\n'


def one_project(p: Project) -> None:
    """Design and code in one repository, with a signed design on main."""
    r.designed(p, here=True, signed=True)


def only_design(p: Project) -> None:
    r.designed(p, signed=True)


class Host(unittest.TestCase):
    """What a host does: it clones the repository, checks out the pull request, and starts the job."""

    def setUp(self) -> None:
        self.at = Path(tempfile.mkdtemp(prefix="specmaker-ci-"))
        self.addCleanup(shutil.rmtree, self.at)
        (self.at / "bin").mkdir()
        (self.at / "bin/uvx").write_text(UVX)
        (self.at / "bin/uvx").chmod(0o755)
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("SPECMAKER_", "GIT_"))}, "PATH": f"{self.at / 'bin'}{os.pathsep}{os.environ['PATH']}",
                    "TMPDIR": str(self.at), "GIT_CONFIG_GLOBAL": "/dev/null"}

    def sh(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *args], cwd=cwd or self.at, env=self.env, check=True, capture_output=True, text=True).stdout

    def served(self, p: Project, name: str) -> Path:
        """The repository on the host, with main and the branch of the pull request."""
        there = self.at / f"{name}.git"
        self.sh("clone", "-q", "--bare", str(p.tmp), str(there))
        self.sh("symbolic-ref", "HEAD", "refs/heads/main", cwd=there)
        return there

    def pull_request(self, p: Project, edit: dict[str, str] | None = None) -> None:
        p.sh("git checkout -q main && git checkout -qb request")
        for name, text in (edit or {"README.md": "A note.\n"}).items():
            p.write(name, text)
        commit(p, "request")

    def checkout(self, p: Project, *how: str, name: str = "app") -> Path:
        there, here = self.served(p, name), self.at / "checkout"
        self.sh("clone", "-q", *how, "--branch", "request", there.as_uri(), str(here))
        return here

    def job(self, here: Path, p: Project, ok: bool = True, **more: str) -> str:
        env = {**self.env, "SPECMAKER_BASE": "main", "SPECMAKER_APPROVERS": (p.tmp / ".git/keys/allowed").read_text(), **more}
        q = subprocess.run(["sh", "-c", CHECK.replace("/tmp/", f"{self.at}/")], cwd=here, env={k: v for k, v in env.items() if v}, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
        self.assertEqual(q.returncode == 0, ok, q.stdout + q.stderr)
        self.assertEqual([f.name for f in self.at.glob("tmp.*")], [])            # the list of approvers doesn't stay on the machine
        return q.stdout + q.stderr

    def project(self, make) -> Project:
        p = ready(make)
        self.addCleanup(p.cleanup)
        return p


class OneRepository(Host):
    def test_a_good_request_passes_however_the_host_names_main(self) -> None:
        for make in (one_project, only_design):
            with self.subTest(make=make.__name__):
                p = self.project(make)
                self.pull_request(p)
                here = self.checkout(p)
                for base in ("main", "refs/heads/main", self.sh("rev-parse", "origin/main", cwd=here).strip()):
                    self.assertIn("# specmaker audit: PASS", self.job(here, p, SPECMAKER_BASE=base))
                shutil.rmtree(here)
                shutil.rmtree(self.at / "app.git")

    def test_a_clone_of_one_commit_and_one_branch_is_completed(self) -> None:
        p = self.project(one_project)
        self.pull_request(p)
        here = self.checkout(p, "--depth", "1", "--single-branch")
        self.assertIn("# specmaker audit: PASS", self.job(here, p))

    def test_an_edit_of_the_signed_design_fails(self) -> None:
        p = self.project(one_project)
        f = p.tmp / "docs/design/lib-a/work.md"
        self.pull_request(p, {"docs/design/lib-a/work.md": f.read_text().replace("The system SHALL work.", "The system MAY work.")})
        self.assertIn("# specmaker audit: FAIL", self.job(self.checkout(p), p, ok=False))

    def test_an_older_main_on_the_machine_is_not_trusted(self) -> None:
        p = self.project(one_project)
        self.pull_request(p)
        here = self.checkout(p)
        new = self.sh("rev-parse", "origin/main", cwd=here).strip()
        self.sh("update-ref", "refs/remotes/origin/main", f"{new}~1", cwd=here)
        self.job(here, p)
        self.assertEqual(self.sh("rev-parse", "origin/main", cwd=here).strip(), new)

    def test_nothing_passes_when_something_is_missing(self) -> None:
        p = self.project(one_project)
        self.pull_request(p)
        here = self.checkout(p)
        self.assertIn("SPECMAKER_BASE: set it to the target branch", self.job(here, p, ok=False, SPECMAKER_BASE=""))
        self.assertIn("SPECMAKER_APPROVERS: set it to the content", self.job(here, p, ok=False, SPECMAKER_APPROVERS=""))
        self.job(here, p, ok=False, SPECMAKER_APPROVERS="nobody")
        self.job(here, p, ok=False, SPECMAKER_BASE="no-such-branch")
        (self.at / "bin/uvx").write_text("#!/bin/sh\nexit 1\n")
        self.job(here, p, ok=False)                                             # a program that doesn't start is no empty script that passes


class SeparateRepositories(Host):
    """The script fetches the design from the repository that main names."""

    def setUp(self) -> None:
        super().setUp()
        self.d, self.p = Project(), Project()
        self.addCleanup(self.d.cleanup)
        self.addCleanup(self.p.cleanup)
        r.designed(self.d, signed=True)
        r.linked(self.p, "lib-repo", self.d, signed="sam")
        self.serve("system-design", self.d)

    def serve(self, name: str, p: Project) -> None:
        """The host answers under the URL that project.md has."""
        there = self.served(p, name)
        n = int(self.env.get("GIT_CONFIG_COUNT", "0"))
        self.env |= {"GIT_CONFIG_COUNT": str(n + 1), f"GIT_CONFIG_KEY_{n}": f"url.{there.as_uri()}.insteadOf", f"GIT_CONFIG_VALUE_{n}": r.url(name)}

    def test_it_fetches_the_design_and_compares_the_copy(self) -> None:
        self.pull_request(self.p)
        here = self.checkout(self.p)
        self.assertIn("# specmaker audit: PASS", self.job(here, self.p))
        r.design_change(self.d, "better-a", r.page("lib-a", "The system SHALL work well.", "modified"))
        self.sh("push", "-q", "-f", str(self.at / "system-design.git"), "main", cwd=self.d.tmp)
        self.assertIn("the design moved on since the copy was made", self.job(here, self.p, ok=False))

    def test_a_request_cant_send_it_to_another_design(self) -> None:
        pm = self.p.tmp / "specmaker/project.md"
        self.pull_request(self.p, {"specmaker/project.md": pm.read_text().replace(r.url("system-design"), r.url("another"))})
        here = self.checkout(self.p)
        self.assertIn("# specmaker audit: PASS", self.job(here, self.p))          # it asked the repository that main names
        self.assertIn("Design repository", self.job(here, self.p))                # and the edit is listed

    def test_a_design_that_cant_be_fetched_fails(self) -> None:
        self.pull_request(self.p)
        here = self.checkout(self.p)
        shutil.rmtree(self.at / "system-design.git")
        self.job(here, self.p, ok=False)
        self.assertIn("# specmaker audit: PASS", self.job(here, self.p, SPECMAKER_DESIGN=str(self.d.tmp)))      # the host has fetched it itself


if __name__ == "__main__":
    unittest.main()
