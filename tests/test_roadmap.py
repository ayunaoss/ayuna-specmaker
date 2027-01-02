"""The roadmap: milestones that group changes.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import milestone, planned, roadmap, row
from support import (
    NO_TOPICS,
    Project,
    docs_to_retro,
    on_page,
    requirement,
    start,
    write_area,
)

ROADMAP = roadmap(milestone("m1-identity", row("sso-login"), row("role-model"), goal="users sign in with SSO and have roles."),
                  milestone("m2-storage", row("doc-store"), row("search-index"), goal="documents are stored and searchable."))


class Roadmap(unittest.TestCase):
    """The optional roadmap: milestones that group features."""

    def setUp(self) -> None:
        self.p = Project()
        start(self.p, branch="")

    def tearDown(self) -> None:
        self.p.cleanup()

    def lint(self, text: str, ok: bool = True) -> str:
        self.p.write("docs/design/roadmap.md", text)
        return self.p.run("roadmap", "--lint", ok=ok).stdout

    def archived(self, cid: str, day: str = "2026-01-01") -> None:
        self.p.write(f"specmaker/archive/{day}-{cid}/change.json", json.dumps({"id": cid, "phase": "archived", "format": 1}))

    def test_no_roadmap_changes_nothing(self) -> None:
        p = self.p
        self.assertIn("no roadmap", p.run("roadmap").stdout)
        self.assertIn("no roadmap", p.run("roadmap", "--lint").stdout)
        p.run("new", "x", "--track", "lite")
        # without a roadmap, status never reads the archive (a damaged archived change.json is not its concern)
        p.write("specmaker/archive/2026-01-01-old/change.json", "{not json")
        self.assertNotIn("milestone", p.run("status", "x").stdout)
        self.assertNotIn("roadmap", p.run("doctor").stdout)

    def test_lint_rules(self) -> None:
        self.assertIn("PASS", self.lint(ROADMAP))
        search = row("search-index")
        for bad, msg in (
                (ROADMAP.replace("m2-storage", "M2 Storage"), "must be kebab-case"),
                (ROADMAP.replace("m2-storage", "m1-identity"), "also defined on line"),
                (ROADMAP.replace("- Goal: documents are stored and searchable.\n", ""), "needs a '- Goal: ...'"),
                (ROADMAP.replace("| doc-store |", "| Doc Store |"), "'Doc Store'"),
                (ROADMAP.replace("| search-index |", "| sso-login |"), "'sso-login'"),
                (ROADMAP + "- Goal: twice\n", "has two goals"),
                (ROADMAP + "### Detail\n", "would hide what follows"),
                (ROADMAP + "- Changes: a, b\n", "'Changes' in milestone 'm2-storage' is not read"),
                (ROADMAP.replace(search, row("search-index", needs="nowhere")), "nowhere"),
                (ROADMAP.replace(search, row("search-index", priority="Won't")), "must be Must, Should or Could"),
                (ROADMAP.replace(search, row("search-index", risk="huge")), "must be High, Medium or Low"),
                (ROADMAP.replace(search, search.replace("| 1 |", "| 0 |")), "at least 1"),
                (ROADMAP.replace(search, search.replace("Gives search-index", "")), "doesn't say what it gives"),
                (ROADMAP.replace(row("role-model"), row("role-model", needs="doc-store")), "belongs to a later milestone"),
                (ROADMAP.replace(search, row("search-index", needs="doc-store").replace("Uses its result", "")), "Because"),
                (ROADMAP.replace(search, row("search-index", needs="doc-store")).replace(row("doc-store"), row("doc-store", needs="search-index")),
                 "doc-store -> search-index -> doc-store"),
                (ROADMAP.replace("| Risk |", "| Danger |"), "needs exactly the columns"),
                ("### Milestone: m0-setup\n- Goal: g\n\n" + ROADMAP, "must read '## Milestone: <name>'")):
            with self.subTest(msg):
                self.assertIn(msg, self.lint(bad, ok=False), bad)
        # a milestone still being planned is a warning, not an error; prose and other headings are fine
        out = self.lint(ROADMAP + "\nSome notes.\n\n## Milestone: m3-agents\n- Goal: agents act.\n"
                        "- See https://wiki.example/agents\n\n## Notes\n- Risk: none\n")
        self.assertIn("'m3-agents'", out)
        self.assertIn("PASS", out)
        data = json.loads(self.p.run("roadmap", "--json").stdout)
        self.assertEqual([r["id"] for r in data["milestones"][1]["features"]], ["doc-store", "search-index"])

    def test_the_order_is_worked_out(self) -> None:
        """Needs first, then priority, then risk, then position (acceptance A20)."""
        self.p.write("docs/design/roadmap.md", roadmap(milestone(
            "m1", row("late", priority="Could"), row("risky", priority="Should", risk="High"), row("calm", priority="Should"),
            row("needy", needs="base"), row("base", priority="Could"), row("first"))))
        out = self.p.run("roadmap").stdout
        self.assertEqual(sorted(re.findall(r"\b(late|risky|calm|needy|base|first)\s+planned", out), key=out.index),
                         ["first", "risky", "calm", "late", "base", "needy"])

    def test_progress_and_status(self) -> None:
        p = self.p
        planned(p, "the-plan", ROADMAP)
        self.archived("sso-login")
        p.run("new", "role-model", "--track", "lite")
        p.run("new", "doc-store", "--track", "lite")
        p.run("new", "stray", "--track", "lite")
        out = p.run("roadmap").stdout
        self.assertIn("m1-identity  CURRENT  1/2 archived", out)
        self.assertIn("archived (2026-01-01-sso-login)", out)
        self.assertRegex(out, r"role-model\s+propose")
        self.assertRegex(out, r"search-index\s+planned")
        self.assertIn("'doc-store' (m2-storage) is active while earlier milestone 'm1-identity' is open "
                      "(role-model propose)", out)
        self.assertIn("active change 'stray' is in no milestone", out)
        data = json.loads(p.run("roadmap", "--json").stdout)
        self.assertEqual([(m["name"], m["done"], m["current"]) for m in data["milestones"]],
                         [("m1-identity", False, True), ("m2-storage", False, False)])
        self.assertIn("milestone: m1-identity (1/2 archived, current)", p.run("status", "role-model").stdout)
        self.assertIn("milestone: m2-storage (0/2 archived)", p.run("status", "doc-store").stdout)
        self.assertIsNone(json.loads(p.run("status", "stray", "--json").stdout)["milestone"])
        self.assertIn("roadmap.md: current milestone m1-identity", p.run("doctor").stdout)
        # a planned change that never started holds its milestone open, and the warning says so
        shutil.rmtree(p.tmp / "specmaker/changes/role-model")
        self.assertIn("is open (role-model planned); if work there was dropped, take it out of the roadmap",
                      p.run("roadmap").stdout)
        # replanning: removing it finishes m1, and m2 becomes current
        p.write("docs/design/roadmap.md", ROADMAP.replace(row("role-model"), ""))
        out = p.run("roadmap").stdout
        self.assertIn("m1-identity  done  1/1 archived", out)
        self.assertIn("m2-storage  CURRENT", out)
        self.assertNotIn("is active while", out)

    def test_archived_ids_are_exact_and_not_reused(self) -> None:
        p = self.p
        planned(p, "the-plan", ROADMAP)
        self.archived("old-doc-store")                 # ends with '-doc-store', but is another change
        out = p.run("roadmap").stdout
        self.assertRegex(out, r"doc-store\s+planned")
        r = p.run("new", "doc-store", "--track", "lite")
        self.assertNotIn("archived change", r.stderr)
        shutil.rmtree(p.tmp / "specmaker/changes/doc-store")
        p.record("doc-store").unlink()
        # an archived id the roadmap lists cannot be reused: the roadmap would count the new work as done
        self.archived("search-index")
        r = p.run("new", "search-index", "--track", "lite", ok=False)
        self.assertIn("'search-index' was used before, and an ID is used once", r.stderr)
        # nor one that the roadmap does not list
        self.archived("misc")
        self.assertIn("an ID is used once", p.run("new", "misc", "--track", "lite", ok=False).stderr)
        # an unreadable archived change.json falls back to its folder name instead of failing
        p.write("specmaker/archive/2026-02-02-broken/change.json", "{not json")
        self.assertRegex(p.run("roadmap").stdout, r"doc-store\s+planned")

    def test_archive_reports_a_completed_milestone(self) -> None:
        p = self.p
        planned(p, "the-plan", roadmap(milestone("m1-docs", row("first-doc"), row("second-doc"))))
        p.sh("git checkout -qb both")
        write_area(p, "docs/zero", "ZERO")
        for cid, cap, prefix in (("first-doc", "docs/one", "ONE"), ("second-doc", "docs/two", "TWO")):
            docs_to_retro(p, cid, NO_TOPICS + on_page(cap, requirement(f"{prefix}-01"), new=True))
        out = p.run("archive", "first-doc").stdout
        self.assertNotIn("complete", out)
        self.assertIn("this would complete milestone 'm1-docs'", p.run("archive", "second-doc", "--dry-run").stdout)
        self.assertIn("milestone 'm1-docs' complete", p.run("archive", "second-doc").stdout)
        self.assertIn("m1-docs  done  2/2 archived", p.run("roadmap").stdout)


if __name__ == "__main__":
    unittest.main()
