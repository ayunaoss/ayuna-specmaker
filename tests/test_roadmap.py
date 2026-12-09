"""The roadmap: milestones that group changes.

Run: python3 -m unittest discover -s tests -v   (or: python3 -m unittest tests.<module>)
"""

import json
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (  # noqa: E402
    Project, chat_gates, docs_only_to_retro, living_spec,
)


ROADMAP = """\
# Roadmap

## Milestone: m1-identity
- Goal: users sign in with SSO and have roles.
- Changes: sso-login,
  role-model

## Milestone: m2-storage
- Goal: documents are stored and searchable.
- Changes: doc-store, search-index
"""


class Roadmap(unittest.TestCase):
    """The optional roadmap: milestones that group changes, for planning only."""

    def setUp(self) -> None:
        self.p = Project()
        self.p.run("init")
        chat_gates(self.p)

    def tearDown(self) -> None:
        self.p.cleanup()

    def lint(self, text: str, ok: bool = True) -> str:
        self.p.write("specmaker/roadmap.md", text)
        return self.p.run("roadmap", "--lint", ok=ok).stdout

    def archived(self, cid: str, day: str = "2026-01-01") -> None:
        self.p.write(f"specmaker/archive/{day}-{cid}/change.json", json.dumps({"id": cid, "phase": "archived"}))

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
        for bad, msg in (
                (ROADMAP.replace("m2-storage", "M2 Storage"), "must be kebab-case"),
                (ROADMAP.replace("m2-storage", "m1-identity"), "also defined on line"),
                (ROADMAP.replace("- Goal: documents are stored and searchable.\n", ""), "needs a '- Goal: ...'"),
                (ROADMAP.replace("doc-store", "Doc Store"), "is not a change id"),
                (ROADMAP.replace("search-index", "sso-login"), "listed in milestone 'm1-identity' and in 'm2-storage'"),
                (ROADMAP.replace("- Changes: doc-store", "- Change: doc-store"), "'Change' in milestone 'm2-storage' is not"),
                (ROADMAP + "- Goal: twice\n", "sets 'Goal' twice"),
                (ROADMAP + "### Detail\n", "would be hidden"),
                (ROADMAP.replace("search-index", "doc-store"), "'doc-store' is listed twice in milestone 'm2-storage'"),
                ("### Milestone: m0-setup\n- Goal: g\n- Changes: a\n\n" + ROADMAP, "must read '## Milestone: <name>'")):
            self.assertIn(msg, self.lint(bad, ok=False), bad)
        # a milestone still being planned is a warning, not an error; prose and other headings are fine
        out = self.lint(ROADMAP + "\nSome notes.\n\n## Milestone: m3-agents\n- Goal: agents act.\n"
                        "- See https://wiki.example/agents\n- Changes: none\n\n## Notes\n- Risk: none\n")
        self.assertIn("'m3-agents' lists no changes yet", out)
        self.assertIn("PASS", out)
        # changes as nested bullets, the way the system map lists Gates and Contracts
        self.lint(ROADMAP.replace("- Changes: doc-store, search-index", "- Changes:\n  - doc-store\n  - search-index"))
        data = json.loads(self.p.run("roadmap", "--json").stdout)
        self.assertEqual([r["id"] for r in data["milestones"][1]["changes"]], ["doc-store", "search-index"])

    def test_progress_and_status(self) -> None:
        p = self.p
        p.write("specmaker/roadmap.md", ROADMAP)
        self.archived("sso-login")
        p.run("new", "role-model", "--track", "lite")
        p.run("new", "doc-store", "--track", "lite")
        p.run("new", "stray", "--track", "lite")
        out = p.run("roadmap").stdout
        self.assertIn("m1-identity  CURRENT  1/2 archived", out)
        self.assertIn("archived (2026-01-01-sso-login)", out)
        self.assertRegex(out, r"role-model\s+propose")
        self.assertRegex(out, r"search-index\s+planned")
        self.assertIn("change 'doc-store' (m2-storage) is active while earlier milestone 'm1-identity' is open "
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
        self.assertIn("is open (role-model planned); if work there was dropped, remove it from roadmap.md",
                      p.run("roadmap").stdout)
        # replanning: removing it finishes m1, and m2 becomes current
        p.write("specmaker/roadmap.md", ROADMAP.replace("sso-login,\n  role-model", "sso-login"))
        out = p.run("roadmap").stdout
        self.assertIn("m1-identity  done  1/1 archived", out)
        self.assertIn("m2-storage  CURRENT", out)
        self.assertNotIn("is active while", out)

    def test_archived_ids_are_exact_and_not_reused(self) -> None:
        p = self.p
        p.write("specmaker/roadmap.md", ROADMAP)
        self.archived("old-doc-store")                 # ends with '-doc-store', but is another change
        out = p.run("roadmap").stdout
        self.assertRegex(out, r"doc-store\s+planned")
        r = p.run("new", "doc-store", "--track", "lite")
        self.assertNotIn("archived change", r.stderr)
        shutil.rmtree(p.tmp / "specmaker/changes/doc-store")
        # an archived id the roadmap lists cannot be reused: the roadmap would count the new work as done
        self.archived("search-index")
        r = p.run("new", "search-index", "--track", "lite", ok=False)
        self.assertIn("already used the id 'search-index'", r.stderr)
        # an archived id the roadmap does not list only gets a note
        self.archived("misc")
        self.assertIn("an archived change named 'misc' exists (2026-01-01-misc)",
                      p.run("new", "misc", "--track", "lite").stderr)
        # an unreadable archived change.json falls back to its folder name instead of failing
        p.write("specmaker/archive/2026-02-02-broken/change.json", "{not json")
        self.assertRegex(p.run("roadmap").stdout, r"doc-store\s+planned")
        # an active change wins over an archived one with the same id, with a warning
        p.write("specmaker/roadmap.md", ROADMAP.replace("search-index", "search-index, misc"))
        out = p.run("roadmap").stdout
        self.assertRegex(out, r"misc\s+propose")
        self.assertIn("change 'misc' is active and an archived change (2026-01-01-misc) used the same id", out)

    def test_archive_reports_a_completed_milestone(self) -> None:
        p = self.p
        p.write("specmaker/roadmap.md", "# Roadmap\n\n## Milestone: m1-docs\n- Goal: document it.\n"
                "- Changes: first-doc, second-doc\n")
        for cid, cap, prefix in (("first-doc", "docs/one", "ONE"), ("second-doc", "docs/two", "TWO")):
            docs_only_to_retro(p, cid, living_spec(cap, prefix).replace("## Requirements", "## ADDED Requirements"),
                               cap)
        out = p.run("archive", "first-doc").stdout
        self.assertNotIn("complete", out)
        self.assertIn("this would complete milestone 'm1-docs'", p.run("archive", "second-doc", "--dry-run").stdout)
        self.assertIn("milestone 'm1-docs' complete", p.run("archive", "second-doc").stdout)
        self.assertIn("m1-docs  done  2/2 archived", p.run("roadmap").stdout)


if __name__ == "__main__":
    unittest.main()
