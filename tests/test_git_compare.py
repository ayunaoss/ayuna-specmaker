"""Which files belong to a sprint, and is signed content still there, whatever happens to the branch (design 8.1, 8.5).

These cases were first tried in a throwaway model. Each works on a real repository.
"""

import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner

from ayuna_specmaker.git.compare import (
    Signed,
    Start,
    altered_on_main,
    begin_sprint,
    early_code,
    expected,
    first_start,
    next_start,
    own_files,
    unsigned_in_pull_request,
)
from ayuna_specmaker.git.states import NoComparison, Repo
from ayuna_specmaker.model.workspace import Workspace

SAVE = "git add -A && git commit -qm x --allow-empty"


class Sandbox:
    """A repository with a main branch, and one change whose sprints are signed."""

    def __init__(self, test: unittest.TestCase, branch: str = "feat") -> None:
        d = tempfile.TemporaryDirectory(prefix="specmaker-git-")
        test.addCleanup(d.cleanup)
        self.dir = Path(d.name) / "repo"
        self.dir.mkdir()
        self.sh("git init -qb main && git config user.email t@example.com && git config user.name T && mkdir specmaker"
                " && for f in mine mate shared; do echo 1 >$f; done && seq 1 9 >big && git add . && git commit -qm base")
        if branch:
            self.sh(f"git checkout -qb {branch}")
        self.signed: list[Signed] = []
        self.starts: list[Start] = []
        self.start = first_start(self.repo)

    def sh(self, cmd: str) -> str:
        r = subprocess.run(cmd, shell=True, cwd=self.dir, capture_output=True, text=True, check=False)
        if r.returncode:
            raise AssertionError(f"{cmd}\n{r.stdout}{r.stderr}")
        return r.stdout

    @property
    def repo(self) -> Repo:
        return Repo(Workspace(self.dir / "specmaker"))

    def save(self, cmd: str) -> None:
        self.sh(f"{cmd} && {SAVE}")

    def mate(self, cmd: str, then: str = "git merge -q --no-edit main") -> None:
        """A teammate's commit on main, and how it reaches the branch."""
        self.sh(f"git checkout -q main && {cmd} && {SAVE} && git checkout -q - && {then}")

    def own(self) -> list[str]:
        return own_files(self.repo, self.start, self.signed)

    def unsigned(self) -> list[str]:
        return unsigned_in_pull_request(self.repo, self.signed, "main")

    def altered(self) -> list[str]:
        return altered_on_main(self.repo, self.signed)

    def sign(self, name: str) -> None:
        """Signs what is committed; the statement is committed afterwards."""
        now = self.repo.files("HEAD")
        code = {f: now.get(f) for f in self.own()}
        self.starts.append(self.start)
        self.start = next_start(self.repo, self.start)
        self.save(f"echo {name} >specmaker/{name}")
        self.signed.append(Signed(f"specmaker/{name}", code))

    def rewind(self, name: str) -> list[str]:
        """Puts the files back to before a sprint, as `rewind` will."""
        before = self.starts[[s.statement for s in self.signed].index(f"specmaker/{name}")]
        files, want = own_files(self.repo, before, self.signed), expected(self.repo, before, self.signed)
        for f in files:
            self.sh(f"git cat-file blob {want[f].id} >{f}" if f in want else f"rm -f {f}")
        self.sh(SAVE)
        self.sign("rewind-" + name)
        return files


class OwnFiles(unittest.TestCase):
    """What belongs to a sprint that starts after `before` was approved."""

    def own(self, *steps: str, before: str = "true", branch: str = "feat") -> list[str]:
        s = Sandbox(self, branch)
        s.save(before)
        s.sign("before")
        s.start = begin_sprint(s.repo, s.start)
        for step in steps:
            s.sh(step)
        return s.own()

    MINE = f"echo 2 >mine && {SAVE}"
    MATE = f"git checkout -q main && echo 2 >mate && {SAVE} && git checkout -q feat"
    MERGE = "git merge -q --no-edit main"

    def test_the_way_main_reaches_the_branch_does_not_matter(self) -> None:
        self.assertEqual(self.own(self.MINE), ["mine"])
        self.assertEqual(self.own(self.MINE, self.MATE), ["mine"])                       # not merged yet
        self.assertEqual(self.own(self.MINE, self.MATE, self.MERGE), ["mine"])
        self.assertEqual(self.own(self.MINE, self.MATE, "git rebase -q main"), ["mine"])
        self.assertEqual(self.own(self.MINE, self.MATE, self.MERGE,
                                  f"git checkout -q main && echo 3 >mate && {SAVE} && git checkout -q feat"), ["mine"])

    def test_squashed_and_forgotten_commits(self) -> None:
        self.assertEqual(self.own(self.MINE, f"echo 3 >mine && {SAVE}", "git reset -q --soft main && git commit -qm all"), ["mine"])
        self.assertEqual(self.own(self.MINE, self.MATE, "git rebase -q main", "git reflog expire --expire=now --all"
                                  " && git gc -q --prune=now", before="echo 9 >pre"), ["mine"])

    def test_edits_of_the_same_files(self) -> None:
        self.assertEqual(self.own(self.MINE, self.MATE, self.MERGE, f"echo 1 >mate && {SAVE}"), ["mate", "mine"])   # undone
        self.assertEqual(self.own(f"sed -i s/1/mine/ big && {SAVE}", f"git checkout -q main && sed -i s/9/theirs/ big && {SAVE}"
                                  " && git checkout -q feat", self.MERGE), ["big"])
        self.assertEqual(self.own(f"git rm -q mine && echo 1 >new && {SAVE}", self.MATE, "git rebase -q main"), ["mine", "new"])

    def test_second_sprint(self) -> None:
        two, one = f"echo 1 >two && {SAVE}", "echo 2 >mine"
        self.assertEqual(self.own(two, self.MATE, self.MERGE, before=one), ["two"])
        squash = "git checkout -q main && git merge -q --squash feat && git commit -qm s1 && git checkout -qB feat"
        self.assertEqual(self.own(two, before=f"{one} && {SAVE} && {squash}"), ["two"])
        self.assertEqual(self.own(two, f"git checkout -q main && echo 2 >mine && {SAVE} && git checkout -q feat",
                                  self.MERGE, before=one), ["two"])                       # squashed while it runs

    def test_on_main_itself(self) -> None:
        self.assertEqual(self.own(self.MINE, branch=""), ["mine"])
        s = Sandbox(self, "")
        s.save("echo a >mine")
        s.sign("s1")
        self.assertEqual((s.own(), s.altered()), ([], []))
        s.save("echo b >mine")
        self.assertEqual((s.own(), s.altered()), (["mine"], []))
        s = Sandbox(self, "")                                                             # committed with later code
        s.save("echo a >mine")
        s.signed.append(Signed("specmaker/s1", {"mine": s.repo.files("HEAD")["mine"]}))
        s.save("echo 1 >specmaker/s1 && echo b >mine")
        self.assertEqual(s.altered(), ["mine"])


class Signatures(unittest.TestCase):
    def test_from_the_first_to_the_second_sprint(self) -> None:
        s = Sandbox(self)
        s.save("echo early >early")
        s.save("echo 2 >mine")
        self.assertEqual(s.own(), ["early", "mine"])                                      # code before the sprint counts too
        self.assertEqual(s.unsigned(), ["early", "mine"])
        s.sign("s1")
        self.assertEqual((s.own(), s.unsigned()), ([], []))
        s.save("echo late >mine")
        self.assertEqual((s.own(), s.unsigned()), (["mine"], ["mine"]))
        s.sign("s1-run2")
        self.assertEqual(s.unsigned(), [])
        s.save("echo s2 >mine && echo s2 >two")
        s.sign("s2")
        self.assertEqual(s.unsigned(), [])
        s.mate("echo 9 >mate")
        self.assertEqual((s.own(), s.unsigned()), ([], []))
        s.mate("echo 9 >mate2", then="git rebase -q main")
        self.assertEqual((s.own(), s.unsigned()), ([], []))

    def test_code_before_the_design_signature(self) -> None:
        s = Sandbox(self)
        s.save("echo e >pre")
        s.start = first_start(s.repo)
        self.assertEqual(s.own(), ["pre"])
        s.save("echo two >two")                      # signing the design again doesn't move the starting point
        self.assertEqual(s.own(), ["pre", "two"])

    def test_early_code_when_a_sprint_starts(self) -> None:
        for branch in ("feat", ""):
            s = Sandbox(self, branch)
            s.save("echo e >early")
            self.assertEqual(early_code(s.repo, s.start, []), ["early"])
        s = Sandbox(self)                                                     # merged unsigned, and the sprint is on main
        s.save("echo 2 >mine")
        s.sign("s1")
        s.save("echo e >early")
        s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1")
        s.save("echo 7 >mate")
        self.assertEqual(early_code(s.repo, s.starts[0], s.signed), ["early", "mate"])
        self.assertEqual(early_code(s.repo, first_start(s.repo), s.signed), [])
        s.save("git rm -q early && echo 1 >mate")
        self.assertEqual(early_code(s.repo, s.start, s.signed), [])
        s.save("echo 1 >mine")                                                # signed work undone on main
        self.assertEqual(early_code(s.repo, s.start, s.signed), ["mine"])
        s = Sandbox(self, "")                                                 # signed on main, and the sprint is on a branch
        s.save("echo 2 >mine")
        s.sign("s1")
        s.save("echo e >early")
        s.sh("git checkout -qb feat")
        self.assertEqual(early_code(s.repo, s.start, s.signed), ["early"])
        s = Sandbox(self)                                                     # a fast-forward, as `git merge` does alone
        s.save("echo 2 >mine")
        s.sign("s1")
        s.save("echo late >late && echo 3 >mine")
        s.sh("git checkout -q main && git merge -q feat")
        self.assertEqual(early_code(s.repo, s.start, s.signed), ["late", "mine"])

    def test_unsigned_code_that_was_merged_with_a_signature(self) -> None:
        for bring in ("git merge -q --squash feat && git commit -qm s1", "git merge -q --no-ff --no-edit feat"):
            s = Sandbox(self)
            s.save("echo 2 >mine")
            s.sign("s1")
            s.save("echo e >late && rm mate")
            s.sh(f"git checkout -q main && {bring}")
            s.save("echo 7 >shared")                                          # a teammate's, afterwards
            self.assertEqual(s.altered(), ["late", "mate"], bring)

    def test_one_pull_request_per_sprint_on_one_branch(self) -> None:
        for bring in ("git merge -q --no-edit main", "git rebase -q main"):
            s = Sandbox(self)
            s.save("sed -i s/1/one/ big")
            s.sign("s1")
            s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1 && git checkout -q feat")
            s.save("sed -i s/9/nine/ big")
            s.sign("s2")
            s.sh(bring)
            self.assertEqual((s.own(), s.unsigned()), ([], []), bring)
            s.save("sed -i s/5/five/ big")
            self.assertEqual((s.own(), s.unsigned()), (["big"], ["big"]), bring)

    def test_a_sprint_that_undoes_an_earlier_one(self) -> None:
        for bring, want in (("git rebase -q main", []),
                            ("git merge -q --no-edit main", ["mine", "new"])):    # Git itself brings the old work back
            s = Sandbox(self)
            s.save("echo n >new && echo 2 >mine")
            s.sign("s1")
            s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1 && git checkout -q feat")
            s.save("rm new && echo 1 >mine")
            s.sign("s2")
            s.sh(bring)
            self.assertEqual((s.own(), s.unsigned()), (want, want), bring)

    def test_a_teammates_revert_that_a_merge_undoes(self) -> None:
        s = Sandbox(self)
        s.save("sed -i s/1/one/ big")
        s.sign("s1")
        s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1 && git checkout -q feat")
        s.save("sed -i s/9/nine/ big")
        s.sign("s2")
        s.mate("sed -i s/one/1/ big")                                         # Git brings `one` back without a conflict
        self.assertIn("one", (s.dir / "big").read_text())
        self.assertEqual(s.own(), ["big"])
        s.sign("s2-run2")
        self.assertEqual((s.own(), s.unsigned()), ([], []))

    def test_a_merge_that_drops_a_teammates_change(self) -> None:
        for theirs in ("sed -i s/9/nine/ big", "git rm -q big"):
            s = Sandbox(self)
            s.save("sed -i s/1/one/ big")
            s.sign("s1")
            s.mate(theirs, then="git merge -q --no-edit -s ours main")
            self.assertEqual(s.own(), ["big"], theirs)
            s.sign("s1-run2")                                                 # a person has seen it
            self.assertEqual((s.own(), s.unsigned()), ([], []), theirs)

    def test_commits_on_local_main_before_the_branch(self) -> None:
        s = Sandbox(self, "")
        s.sh("git clone -q --bare . ../origin && git remote add origin ../origin && git fetch -q")
        s.save("echo 7 >shared")
        s.start = first_start(s.repo)
        s.sh("git checkout -qb feat")
        s.save("echo 2 >mine")
        s.sign("s1")
        self.assertEqual(s.own(), [])

    def test_teammates_and_signed_files(self) -> None:
        s = Sandbox(self)
        s.save("sed -i 1itop big")
        s.sign("s1")
        s.mate("echo mate >>shared")
        self.assertEqual((s.own(), s.unsigned()), ([], []))
        s.save("echo merged >>big")
        self.assertEqual((s.own(), s.unsigned()), (["big"], ["big"]))
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sign("s1")
        s.mate("echo theirs >mine", then="git merge -q --no-edit -X theirs main")        # main's version is kept
        self.assertEqual((s.own(), s.unsigned()), (["mine"], ["mine"]))
        s.sign("s1-run2")
        self.assertEqual((s.own(), s.unsigned()), ([], []))

    def test_signed_work_that_was_dropped(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine && echo n >new")
        s.sign("s1")
        s.save("git checkout -q main -- mine && git rm -qf new")
        self.assertEqual(s.unsigned(), ["mine", "new"])

    def test_merged_by_squash_or_queue(self) -> None:
        for bring in ("git merge -q --squash feat && git commit -qm s1", "git merge -q --no-ff --no-edit feat",
                      f"echo 5 >mate && {SAVE} && git merge -q --no-ff --no-edit feat"):  # a queue: others go first
            s = Sandbox(self)
            s.save("echo 2 >mine")
            s.sign("s1")
            s.sh(f"git checkout -qb queue main && {bring}")
            self.assertEqual(s.unsigned(), ["mate"] if "mate" in bring else [], bring)    # the other's is checked with theirs
            s.sh("git checkout -q main && git merge -q --ff-only queue && git checkout -qb feat2")
            self.assertEqual((s.own(), s.altered()), ([], []))
            s.save("echo two >two")
            s.sign("s2")
            self.assertEqual(s.unsigned(), [])
            s.sh("git checkout -q main && git merge -q --squash feat2 && git commit -qm s2")
            s.save("echo later >mine && git mv specmaker/s1 specmaker/archived")          # edits on main later don't count
            self.assertEqual(s.altered(), [])

    def test_content_altered_while_merging(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sign("s1")
        s.sh("git checkout -q main && git merge -q --no-commit --no-ff feat")
        s.save("echo evil >mine")
        self.assertEqual(s.altered(), ["mine"])

    def test_rewind(self) -> None:
        def two() -> Sandbox:
            s = Sandbox(self)
            s.save("echo 2 >mine")
            s.sign("s1")
            s.save("echo 3 >mine && echo n >two")
            s.sign("s2")
            return s
        s = two()
        self.assertEqual(s.rewind("s2"), ["mine", "two"])
        self.assertEqual(s.repo.files("HEAD")["mine"], s.signed[0].code["mine"])
        self.assertEqual((s.own(), s.unsigned()), ([], []))
        s = two()
        s.mate("echo 7 >mate")
        self.assertEqual(s.rewind("s1"), ["mine", "two"])
        self.assertEqual((s.dir / "mate").read_text(), "7\n")
        self.assertEqual((s.own(), s.unsigned()), ([], []))

    def test_a_merged_sprint_is_no_longer_yours(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sign("s1")
        s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1 && git checkout -qb feat2")
        self.assertEqual(s.own(), [])
        s.save("echo 4 >k")
        s.mate("echo z >mine")
        self.assertEqual(s.own(), ["k"])

    def test_archiving_moves_a_statement(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sign("s1")
        s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1 && git checkout -qb feat2")
        s.save("mkdir specmaker/archive && git mv specmaker/s1 specmaker/archive/s1")
        s.signed = [Signed("specmaker/archive/s1", s.signed[0].code)]
        s.mate("echo z >mine")
        self.assertEqual((s.own(), s.unsigned()), ([], []))
        s.sh("git checkout -q main && git merge -q --no-ff --no-edit feat2")  # archived after a later edit on main
        self.assertEqual(s.altered(), [])

    def test_signed_content_that_comes_back(self) -> None:
        for on_main in ("1", "3"):                                            # reverted, or fixed later
            s = Sandbox(self)
            s.save("echo 2 >mine")
            s.sign("s1")
            s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1")
            s.save(f"echo {on_main} >mine")
            s.sh("git checkout -qb feat2")
            self.assertEqual((s.own(), s.unsigned()), ([], []))
            s.save("echo 2 >mine && chmod +x specmaker/s1")                   # the mode makes no new signature
            self.assertEqual((s.own(), s.unsigned()), (["mine"], ["mine"]))

    def test_pull_request_against_its_base(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sign("s1")
        s.save("rm mate")                                                     # never signed
        self.assertEqual(s.unsigned(), ["mate"])
        s.save("git checkout -q main -- mate && echo 3 >mine")                # signed, but with other content
        self.assertEqual(s.unsigned(), ["mine"])
        s.sh("git checkout -q main && git clone -q --bare . ../origin && git remote add origin ../origin && git fetch -q")
        s.save("echo 7 >mate")                                                # main itself, not pushed
        self.assertEqual(unsigned_in_pull_request(s.repo, [], "origin/main"), ["mate"])
        with self.assertRaisesRegex(NoComparison, "commit nowhere"):
            unsigned_in_pull_request(s.repo, [], "nowhere")

    def test_a_sprint_ends_where_it_began(self) -> None:
        for branch, move in (("", "git checkout -qb feat"), ("", "git checkout -q --detach"),
                             ("feat", "git checkout -q main && git merge -q feat")):
            s = Sandbox(self, branch)
            s.start = begin_sprint(s.repo, s.start)
            s.save("echo 2 >mine")
            s.sh(move)
            with self.assertRaisesRegex(NoComparison, "finish it there"):
                s.own()
            with self.assertRaisesRegex(NoComparison, "finish it there"):     # starting it again is no way out
                begin_sprint(s.repo, s.start)
        s = Sandbox(self, "")                                                 # design on main, sprint on a branch
        s.sh("git checkout -qb feat")
        s.start = begin_sprint(s.repo, s.start)
        s.save("echo 2 >mine")
        s.mate("echo 7 >mate")
        self.assertEqual(s.own(), ["mine"])

    def test_on_main_after_a_merged_sprint(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sign("s1")
        s.sh("git checkout -q main && git merge -q --squash feat && git commit -qm s1")
        s.save("echo 7 >mate")                                                # a teammate's
        self.assertEqual((s.own(), s.altered()), ([], []))
        s.start = begin_sprint(s.repo, s.start)                               # the next sprint is on main
        self.assertEqual(s.own(), [])
        s.save("echo n >new && echo 3 >mine")
        self.assertEqual(s.own(), ["mine", "new"])

    def test_signed_on_main_before_it_is_pushed(self) -> None:
        s = Sandbox(self, "")
        s.sh("git clone -q --bare . ../origin && git remote add origin ../origin && git fetch -q")
        s.save("echo 2 >mine")
        s.sign("s1")
        s.save("echo late >mine")
        self.assertEqual((s.own(), s.altered()), (["mine"], []))
        right, s.signed = s.signed, [Signed("specmaker/s1", {"mine": None})]
        self.assertEqual(s.altered(), ["mine"])                               # looked up on the local main
        s.signed = right
        s.sh("git reset -q --hard HEAD~1 && git checkout -qb feat")
        s.start = begin_sprint(s.repo, s.start)
        self.assertEqual(s.own(), [])
        s.save("echo two >two")
        self.assertEqual(s.own(), ["two"])

    def test_merges_in_both_directions(self) -> None:
        for _ in range(4):                                                    # Git's own pick depends on commit IDs
            s = Sandbox(self)
            s.save("echo 2 >mine")
            s.sign("s1")
            tip = s.sh("git rev-parse HEAD").strip()
            s.sh(f"git checkout -q main && echo 7 >mate && {SAVE} && git branch before && git merge -q --no-ff --no-edit {tip}"
                 " && git checkout -q feat && git merge -q --no-edit before")
            self.assertEqual(len(s.sh("git merge-base --all feat main").split()), 2)
            self.assertEqual((s.own(), s.unsigned()), ([], []))
            self.assertNotIn("mate", next_start(s.repo, s.start).ahead)


class Limits(unittest.TestCase):
    """What Git can do to files, and when the comparison is refused."""

    def refused(self, s: Sandbox, why: str) -> None:
        with self.assertRaisesRegex(NoComparison, why):
            s.own()

    def on_disk(self, s: Sandbox) -> list[str]:
        return own_files(s.repo, s.start, s.signed, now=s.repo.files_on_disk())

    def test_what_counts_as_code(self) -> None:
        s = Sandbox(self)
        s.save("mkdir -p docs/design/areas/a docs/design/decisions && cd docs/design && touch README.md components.md"
               " areas/a/b.md decisions/x.md notes.md areas/a.png decisions/x.py && cd ../.. && echo 1 >specmaker/x.py"
               " && echo 1 >specmaker.py")
        self.assertEqual(s.own(), ["docs/design/areas/a.png", "docs/design/decisions/x.py", "docs/design/notes.md", "specmaker.py"])

    def test_names_modes_and_links(self) -> None:
        s = Sandbox(self)
        s.save("chmod +x mine && ln -s mate link && echo 1 >'a \"b\"\té\n.py' && echo 1 >-x")
        self.assertEqual(s.own(), ["-x", 'a "b"\té\n.py', "link", "mine"])
        s.sign("s1")
        s.save("chmod -x mine")
        self.assertEqual(s.own(), ["mine"])

    def test_a_project_in_a_subfolder(self) -> None:
        s = Sandbox(self)
        s.save("mkdir -p app/specmaker && echo 1 >app/a && echo 1 >outside")
        self.assertEqual(own_files(Repo(Workspace(s.dir / "app/specmaker")), s.start, []), ["a"])
        s.sh("echo 2 >app/b && echo 2 >outside && echo b >.gitignore && git add -f app/b")
        self.assertEqual(sorted(Repo(Workspace(s.dir / "app/specmaker")).files_on_disk()), ["a", "b"])

    def test_files_on_disk(self) -> None:
        s = Sandbox(self)
        s.sh("echo 2 >mine && rm mate && echo 1 >new && git add new && echo 3 >shared && echo i >ignored && echo ignored >.gitignore"
             " && git add -f ignored && git config core.fileMode false && git update-index --chmod=+x big"
             " && git update-index --assume-unchanged mine && git update-index --skip-worktree shared")
        status, objects = s.sh("git status --porcelain"), s.sh("git count-objects")
        self.assertNotIn("mine", status)
        self.assertEqual(self.on_disk(s), [".gitignore", "big", "ignored", "mate", "mine", "new", "shared"])
        self.assertEqual((s.sh("git status --porcelain"), s.sh("git count-objects")), (status, objects))   # nothing left behind
        self.assertEqual(s.own(), [])                                                     # nothing is committed

    def test_files_on_disk_with_unusual_settings(self) -> None:
        s = Sandbox(self)
        s.sh("git config core.autocrlf true && git config core.safecrlf true && git config core.splitIndex true && ls .git >../a")
        s.sh("mv ../repo '../a:\"b' && ln -s 'a:\"b' ../repo && echo 2 >mine && printf 1 >\"$(printf 'Icon\\r')\"")
        s.dir = s.dir.resolve()
        self.assertEqual(self.on_disk(s), ["Icon\r", "mine"])
        self.assertEqual(s.sh("ls .git"), s.sh("cat ../a"))

    def test_files_on_disk_in_the_middle_of_something(self) -> None:
        s = Sandbox(self)
        s.sh("git init -q inner && touch inner/x")
        with self.assertRaisesRegex(NoComparison, "`git add` failed.*inner"):
            s.repo.files_on_disk()
        s.sh("mv inner ../inner")
        s.sh("git checkout -qb other && echo 5 >big && git commit -qam x && git checkout -q feat && echo 6 >big && git commit -qam y"
             " && ! git cherry-pick other")
        s.sh("rm .git/CHERRY_PICK_HEAD")                         # only the conflict itself is left
        with self.assertRaisesRegex(NoComparison, "a merge is unfinished"):
            s.repo.files_on_disk()
        s.sh("git reset -q --hard")
        s.mate("echo 7 >mate", then="git merge -q --no-commit --no-ff main")
        with self.assertRaisesRegex(NoComparison, "a merge is unfinished"):
            s.repo.files_on_disk()

    def test_inside_a_git_hook(self) -> None:
        s = Sandbox(self)
        s.save("mkdir -p app/specmaker && echo 1 >app/a")
        with unittest.mock.patch.dict("os.environ", GIT_DIR=str(s.dir / ".git"), GIT_INDEX_FILE="nowhere"):
            repo = Repo(Workspace(s.dir / "app/specmaker"))
            self.assertEqual((own_files(repo, s.start, []), list(repo.files_on_disk())), (["a"], ["a"]))

    def test_line_endings_and_large_file_filters(self) -> None:
        s = Sandbox(self)
        s.sh("git config filter.big.clean 'tr a-z A-Z' && git config filter.big.smudge 'tr A-Z a-z'")   # as Git LFS works
        s.save("echo '*.txt text eol=crlf\n*.bin filter=big' >.gitattributes && printf 'a\\nb\\n' >t.txt && echo abc >l.bin")
        s.sign("s1")
        s.sh("rm t.txt l.bin && git checkout -q -- t.txt l.bin")
        self.assertEqual((s.dir / "t.txt").read_bytes(), b"a\r\nb\r\n")
        self.assertEqual((s.dir / "l.bin").read_text(), "abc\n")
        self.assertEqual(self.on_disk(s), [])
        s.sh("echo c >>l.bin")
        self.assertEqual(self.on_disk(s), ["l.bin"])

    def test_a_submodule_counts_by_its_commit(self) -> None:
        s = Sandbox(self)
        lib = s.dir.parent / "lib"
        s.sh(f"git init -q {lib} && cd {lib} && git config user.email t@example.com && git config user.name T"
             " && git commit -qm a --allow-empty && git commit -qm b --allow-empty")
        s.save(f"git -c protocol.file.allow=always submodule --quiet add {lib} lib")
        self.assertEqual(s.own(), [".gitmodules", "lib"])
        s.sign("s1")
        s.sh("cd lib && echo 1 >uncommitted")
        self.assertEqual(self.on_disk(s), [])                    # only a new commit in it is seen
        s.sh("cd lib && git checkout -q HEAD~1")
        self.assertEqual(self.on_disk(s), ["lib"])

    def test_which_branch_is_main(self) -> None:
        s = Sandbox(self)
        s.sh("git branch -m main master")
        self.assertEqual(s.repo.main(), "refs/heads/master")
        s.sh("git branch -m master trunk")
        self.refused(s, "Main branch: <name>")
        s.sh("echo '- Main branch: trunk' >specmaker/project.md")
        self.assertEqual(s.repo.main(), "refs/heads/trunk")
        s.sh("git branch main")                                  # the setting wins over a guess
        self.assertEqual(s.repo.main(), "refs/heads/trunk")
        s.sh("echo '- Main branch: gone' >specmaker/project.md")
        self.refused(s, "main branch gone doesn't exist")
        s.sh("git branch -d main && git checkout -q feat && rm specmaker/project.md")
        s.sh(f"git clone -q {s.dir} ../clone && cd ../clone && git remote set-head origin trunk")
        clone = Repo(Workspace(s.dir.parent / "clone/specmaker"))
        self.assertEqual(clone.main(), "refs/remotes/origin/trunk")
        s.sh("cd ../clone && git branch main && git update-ref refs/remotes/origin/main HEAD && git remote set-head -d origin")
        self.assertEqual(clone.main(), "refs/remotes/origin/main")      # not the local one, which can be old
        s.sh("cd ../clone && git remote set-head origin trunk")
        self.assertFalse(clone.on_main())                        # it has `feat` checked out
        s.sh("cd ../clone && git checkout -q trunk")
        self.assertTrue(clone.on_main())
        s.sh("cd ../clone && git checkout -q --detach")
        self.assertFalse(clone.on_main())

    def test_when_nothing_can_be_compared(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sh(f"git clone -q --depth 1 file://{s.dir} ../shallow")
        with self.assertRaisesRegex(NoComparison, "fetch --unshallow"):
            Repo(Workspace(s.dir.parent / "shallow/specmaker"))
        with self.assertRaisesRegex(NoComparison, "not a git repository"):
            Repo(Workspace(s.dir.parent / "specmaker"))
        s.sh("git init -q ../empty")
        with self.assertRaisesRegex(NoComparison, "no commit yet"):
            Repo(Workspace(s.dir.parent / "empty/specmaker"))
        gone = Start("1" * 40, {})
        with self.assertRaisesRegex(NoComparison, "starting point is gone"):
            own_files(s.repo, gone, [])
        s.sh("git checkout -q --orphan other && git commit -qm o")
        self.refused(s, "no clear commit in common")
        s.sh("git checkout -q feat && git config core.sparseCheckout true")
        with self.assertRaisesRegex(NoComparison, "sparse checkout"):
            s.repo.files_on_disk()

    def test_replaced_objects_do_not_hide_a_change(self) -> None:
        s = Sandbox(self)
        s.save("echo 2 >mine")
        s.sh("git replace HEAD HEAD~1")
        self.assertEqual(s.own(), ["mine"])


if __name__ == "__main__":
    unittest.main()
