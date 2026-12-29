"""What a rewind does to files of every kind, and that its undo leaves nothing behind (design 8.4).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import os
import subprocess
import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import Project, approved, commit, ready, start

from ayuna_specmaker.asks.common import Prepared, read_pending
from ayuna_specmaker.asks.rewind import prepare_rewind
from ayuna_specmaker.git.restore import back_up
from ayuna_specmaker.git.states import NoComparison, Repo
from ayuna_specmaker.model.workspace import Workspace

CID = "session-expiry"
COMMIT = "git -c user.name=x -c user.email=x@example.com commit -qm work"
# everything on disk but the workspace, with links and modes; Git's index; the commit
FILES = "find src pk lib lnk conf dist *.ign -not -type d -printf '%p %M %l ' -exec sh -c 'test -L \"$1\" || cat \"$1\"; echo' _ {} \\; 2>/dev/null | sort"
STATE = f"{FILES}; git ls-files --stage; git rev-parse HEAD; git status --porcelain"


def started(p: Project) -> None:
    start(p, branch="")
    for f in ("pk/a.py", "pk/b.py", "lib/a.py", "lib/b.py", "conf"):
        p.write(f, f"{f}\n")
    p.sh("ln -s lib lnk; printf '*.ign\\ndist/\\n' >> .gitignore; echo old > t.ign; git add -f t.ign")
    commit(p)
    p.sh("git checkout -qb feat")
    p.run("new", CID)
    approved(p)
    p.run("sprint-start", CID, "1")
    commit(p)


def rewind(p: Project, to: str) -> Prepared:
    p.run("ask", CID, "rewind", "--to", to, "--reason", "x")
    c = Workspace(p.tmp / "specmaker").change(CID)
    return prepare_rewind(c, read_pending(c), Repo(c.ws))


class Kinds(unittest.TestCase):
    def test_files_of_every_kind_go_back_and_forth(self) -> None:
        for name, to, work in (
                ("a folder becomes a link", "sprint:1", f"rm -r pk; ln -s lib pk; git add -A; {COMMIT}"),
                ("a folder becomes a file", "sprint:1", f"rm -r pk; echo f > pk; git add -A; {COMMIT}"),
                ("a link becomes a folder", "sprint:1", f"rm lnk; mkdir lnk; echo f > lnk/a.py; git add -A; {COMMIT}"),
                ("a file becomes a folder", "sprint:1", f"rm conf; mkdir conf; echo f > conf/a.py; git add -A; {COMMIT}"),
                ("a new file that Git ignores", "sprint:1", f"mkdir dist; echo f > dist/app.js; git add -f dist/app.js; {COMMIT}"),
                ("an ignored file is deleted", "sprint:1", f"git rm -q t.ign; {COMMIT}"),
                ("an ignored file is no longer tracked", "sprint:1", f"git rm -q --cached t.ign; {COMMIT}; echo mine > t.ign"),
                ("staged, then changed", "head", "echo 1 > lib/a.py; echo n > lib/n.py; git add -A; echo 2 > lib/a.py"),
                ("staged, and changed back", "head", "echo 1 > lib/a.py; git add lib/a.py; echo lib/a.py > lib/a.py; git rm -q --cached lib/b.py; echo x > conf"),
                ("an ignored file is staged, then changed", "head", "echo 1 > f.ign; git add -f f.ign; echo 2 > f.ign; echo x > lib/a.py")):
            with self.subTest(name):
                p = ready(started)
                self.addCleanup(p.cleanup)
                base, base_files = p.sh("git rev-parse HEAD").strip(), p.sh(FILES)
                p.sh(work)
                before, disk = p.sh(STATE), p.sh(FILES)
                r = rewind(p, to)
                r.act()
                self.assertEqual(p.sh(FILES), base_files)
                self.assertEqual(p.sh(f"git diff --cached --name-only; git diff --stat {base} HEAD -- . ':!specmaker'"), "")
                backup = p.sh("git for-each-ref --format='%(refname:short)' refs/heads/specmaker-backup").strip()
                r.undo()
                self.assertEqual(p.sh(STATE).replace("?? specmaker/changes/session-expiry/pending.json\n", ""), before)
                p.sh(f"git checkout -q -f {backup}")                                   # the backup holds all of it too
                self.assertEqual(p.sh(FILES), disk)

    def test_what_isnt_in_the_backup_is_never_removed(self) -> None:
        p = ready(started)
        self.addCleanup(p.cleanup)
        p.sh("rm conf; mkdir conf; echo f > conf/a.py; echo secret > conf/x.ign")
        before = p.sh(STATE)
        r = rewind(p, "head")
        with self.assertRaisesRegex(NoComparison, "conf/x.ign would be lost"):
            r.act()
        r.undo()
        self.assertEqual(p.sh(STATE).replace("?? specmaker/changes/session-expiry/pending.json\n", ""), before)

    def test_the_backup_of_a_project_in_a_subfolder_holds_the_whole_repository(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            top, app = Path(d), Path(d) / "app"
            app.mkdir()
            for f in ("root.txt", "other/a", "app/x"):
                (top / f).parent.mkdir(exist_ok=True)
                (top / f).write_text(f)
            sh = partial(subprocess.run, shell=True, cwd=top, check=True, capture_output=True, text=True)
            sh(f"git init -q; git add -A; {COMMIT}; echo new > app/x; echo new > app/y")
            repo = Repo(Workspace(app / "specmaker"))
            with mock.patch.dict(os.environ, {f"GIT_{who}_{x}": "x@example.com" for who in ("AUTHOR", "COMMITTER") for x in ("NAME", "EMAIL")}):
                back_up(repo, "kept")
            self.assertEqual(sh("git diff --name-status HEAD kept").stdout, "M\tapp/x\nA\tapp/y\n")
            self.assertEqual(set(repo.files_on_disk()), {"x", "y"})

    def test_a_check_without_git_still_answers(self) -> None:
        p = ready(started)
        self.addCleanup(p.cleanup)
        p.sh("mv .git ../$(basename $PWD).git-away")
        try:
            r = p.run("check", CID, "sprint:1", ok=None)
        finally:
            p.sh("mv ../$(basename $PWD).git-away .git")
        self.assertNotIn("needs Git to tell what changed", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
