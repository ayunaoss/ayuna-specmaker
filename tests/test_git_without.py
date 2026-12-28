"""What the files would be if a change had never been made: dropping it needs that (design 3.6, 8.5)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from test_git_compare import SAVE, Sandbox

from ayuna_specmaker.git.without import Step, left_over


class Without(unittest.TestCase):
    def sandbox(self, branch: str = "feat") -> Sandbox:
        s = Sandbox(self, branch)
        self.first = s.start
        return s

    def left(self, s: Sandbox, others: tuple = ()) -> list[str]:
        after = [*s.starts, s.start][1:]
        steps = [Step(a, b, c) for a, b, c in zip(s.starts, s.signed, after, strict=True)]
        return left_over(s.repo, self.first, steps, others)

    def test_a_change_without_code(self) -> None:
        for branch in ("feat", ""):
            s = self.sandbox(branch)
            self.assertEqual(self.left(s), [])
            s.sh("echo 2 >mine && echo 1 >new")
            self.assertEqual(self.left(s), ["mine", "new"], branch)
            s.save("true")
            self.assertEqual(self.left(s), ["mine", "new"], branch)
            s.save("echo 1 >mine && rm new")
            self.assertEqual(self.left(s), [], branch)

    def test_teammates_edits_do_not_count(self) -> None:
        for way in ("git merge -q --no-edit main", "git rebase -q main", "true"):
            s = self.sandbox()
            s.save("echo 2 >mine")
            s.sign("one")
            s.mate("echo 2 >mate && rm shared", way)
            self.assertEqual(self.left(s), ["mine"], way)
            s.save("echo 1 >mine")
            self.assertEqual(self.left(s), [], way)

    def test_merged_sprints_are_undone(self) -> None:
        for merge in ("git merge -q --no-ff --no-edit feat", "git merge -q --squash feat && git commit -qm squash"):
            s = self.sandbox()
            s.save("echo 2 >mine && echo 1 >new")
            s.sign("one")
            s.save("echo 3 >mine")
            s.sign("two")
            s.sh(f"git checkout -q main && {merge} && git checkout -qb later")
            self.assertEqual(self.left(s), ["mine", "new"], merge)
            s.save("echo 1 >mine && rm new")
            self.assertEqual(self.left(s), [], merge)

    def test_on_main_directly(self) -> None:
        s = self.sandbox("")
        s.save("echo 2 >mine")
        s.sign("one")
        self.assertEqual(self.left(s), ["mine"])
        s.save("echo 1 >mine")
        self.assertEqual(self.left(s), [])

    def test_both_changed_other_lines_of_a_file(self) -> None:
        s = self.sandbox()
        s.save("sed -i s/1/mine/ big")
        s.sign("one")
        s.sh("git checkout -q main && git merge -q --no-ff --no-edit feat")
        s.save("sed -i s/9/theirs/ big")
        s.sh("git checkout -qb later")
        self.assertEqual(self.left(s), ["big"])
        s.save("sed -i s/mine/1/ big")                                       # their line stays
        self.assertEqual(self.left(s), [])
        s.save("sed -i s/theirs/9/ big")
        self.assertEqual(self.left(s), ["big"])

    def test_the_same_lines_need_a_person(self) -> None:
        s = self.sandbox()
        s.save("echo 2 >shared && echo 1 >new")
        s.sign("one")
        s.sh("git checkout -q main && git merge -q --no-ff --no-edit feat")
        s.save("echo 3 >shared && echo 3 >new")
        s.sh("git checkout -qb later")
        s.save("echo 1 >shared && rm new")
        self.assertEqual(self.left(s), ["new", "shared"])

    def test_what_another_change_signed_is_not_this_ones(self) -> None:
        s = self.sandbox()
        s.save("echo 2 >mine")
        s.sign("one")
        other = s.signed.pop()
        s.starts.pop()
        s.start = self.first
        self.assertEqual(self.left(s), ["mine"])
        self.assertEqual(self.left(s, (other,)), [])
        s.sh(f"echo 3 >mine && {SAVE}")
        self.assertEqual(self.left(s, (other,)), ["mine"])


if __name__ == "__main__":
    unittest.main()
