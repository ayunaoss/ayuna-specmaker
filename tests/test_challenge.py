"""Impact analysis, the challenge, ordering, dependencies and the security gate (design 4.2, 4.3, 4.4, 4.6).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from planning import challenge
from support import (
    BACKLOG,
    CHALLENGE,
    CHANGES,
    FULL,
    LITE,
    NAMED_LINES,
    NO_TOPICS,
    Project,
    approved,
    built,
    commit,
    design,
    on_page,
    ready,
    record,
    report,
    requirement,
    reviews,
    sign,
    start,
    verify_sprint,
    write_area,
    write_sections,
)

CID = "session-expiry"
C = f"specmaker/changes/{CID}"


def begin(p: Project) -> None:
    start(p)
    p.run("new", CID)


def to_sprint(p: Project) -> None:
    begin(p)
    approved(p)
    p.run("sprint-start", CID, "1")


class Case(unittest.TestCase):
    from_here = staticmethod(begin)

    def setUp(self) -> None:
        self.p = ready(self.from_here)
        self.addCleanup(self.p.cleanup)

    def out(self, *args: str, ok: bool | None = None) -> str:
        r = self.p.run(*args, ok=ok)
        return r.stdout + r.stderr


class Impact(Case):
    def test_the_impact_is_confirmed_before_anything_is_designed(self) -> None:
        """Acceptance A15."""
        p, f = self.p, self.p.record()
        write_sections(f, {1: "> **TL;DR** x\n\n### Problem\nCookies work forever.\n", 2: "None: nothing exists.\n", 3: challenge()})
        self.assertIn("has section 1 (its summary), section 3: move that draft aside", self.out("impact", CID, "--confirm", "yes", ok=False))
        write_sections(f, {1: "### Problem\nCookies work forever.\n", 2: ""})
        self.assertIn("section 2 (Impact) is empty", self.out("impact", CID, "--confirm", "yes", ok=False))
        write_sections(f, {1: "### Problem\nCookies work forever.\n", 2: "None: nothing exists.\n"})
        self.assertIn("own words", self.out("impact", CID, "--confirm", " ", ok=False))
        self.assertIn("L-001", self.out("impact", CID, "--confirm", "yes, that is all", ok=True))
        self.assertIn("confirmed already", self.out("impact", CID, "--confirm", "yes", ok=False))
        self.out("ledger", CID, "--kind", "confirmed", "[section 2 abc] me", ok=False)            # only the script writes that
        record(p, sections={6: "", 7: "", 8: ""})
        self.assertNotIn("impact", self.out("check", CID, "record"))
        f.write_text(f.read_text().replace("Only the session middleware changes", "The middleware and sign-in change"))
        self.assertIn("changed after the user confirmed it", self.out("check", CID, "record", ok=False))
        self.assertIn("changed after the user confirmed it", self.out("check", CID, "design", "--prepare-review", ok=False))

    def test_section_2_names_what_exists_and_is_changed(self) -> None:
        p = self.p
        p.sh("git checkout -q main")
        write_area(p, "identity/session", "AUTH")
        p.write("src/session.py", "x = 0\n")
        commit(p)
        p.sh("git checkout -q feat && git merge -q main")
        changes = {8: CHANGES.split("## Page: app/")[0] + on_page("identity/session", requirement("AUTH-01", "Works", "modified"))}
        good = "Changes AUTH-01 and `src/session.py`.\n\n### Must keep working\n- `test_sign_in`\n"
        design(p, {**changes, 2: good})
        self.assertNotIn("section 2", self.out("check", CID, "record"))
        for bad, says in ((good.replace("AUTH-01", "the timeout"), "has AUTH-01 modified, and section 2 (Impact) doesn't name it"),
                          (good.replace("`src/session.py`", "code"), "doesn't name src/session.py"),
                          (good.replace("- `test_sign_in`", ""), "needs '### Must keep working'"),
                          (good.replace("- `test_sign_in`", "- signing in"), "'signing in' must start with a scenario ID"),
                          (good.replace("- `test_sign_in`", "- AUTH-09.1"), "the master design has no such scenario")):
            with self.subTest(says):
                record(p, sections={**changes, 2: bad})
                self.assertIn(says, self.out("check", CID, "record", ok=False))
        for fine in (good.replace("- `test_sign_in`", "- none: no test exists"), good.replace("src/session.py", "src/"), good.replace("- `test_sign_in`", "- `no-cache test`")):
            record(p, sections={**changes, 2: fine})
            self.assertNotIn("section 2", self.out("check", CID, "record"))

    def test_a_known_difference_is_resolved_or_stays(self) -> None:
        p = self.p
        page = write_area(p, "identity/session", "AUTH")
        page.write_text(page.read_text().replace("- **THEN** it works\n", "- **THEN** it works\n\nKnown difference: the limit is 20, not 30\n"))
        changes = {8: CHANGES.split("## Page: app/")[0] + on_page("identity/session", requirement("AUTH-01", "Works", "modified"))}
        said = "Changes AUTH-01 in `src/` and `tests/`.\n{}\n### Must keep working\n- none: new tests come\n"
        design(p, {**changes, 2: said.format("")})
        self.assertIn("has a known difference in the master", self.out("check", CID, "record", ok=False))
        for mark in ("resolved", "stays"):
            record(p, sections={**changes, 2: said.format(f"\n- Known difference: the limit is 20, not 30: {mark}\n")})
            self.assertNotIn("known difference", self.out("check", CID, "record"))


class RegressionChecks(Case):
    @staticmethod
    def from_here(p: Project) -> None:
        begin(p)
        p.write("src/session.py", "x = 0\n")
        p.sh("git add -A && git commit -qm base && git branch -f main")
        approved(p, {2: "Changes `src/session.py`.\n\n### Must keep working\n- `other`\n- `test sign in`\n"})
        p.run("sprint-start", CID, "1")

    def test_what_must_keep_working_is_proven_or_accepted(self) -> None:
        """Acceptance A10."""
        p = self.p
        built(p)
        gates = json.loads((p.change() / "reviews/sprint-01-gates.json").read_text())
        self.assertEqual(gates["checks"], {"other": "passed", "test sign in": "missing"})
        self.assertIn("test sign in", self.out("ask", CID, "sprint", "1", ok=False))
        self.assertIn("gap:other is nothing that is open", self.out("ask", CID, "sprint", "1", "--accept", "gap:test sign in", "manual", "--accept", "gap:other", "x", ok=False))
        self.assertIn("accepted without a passing test: test sign in - tried by hand",
                      self.out("ask", CID, "sprint", "1", "--accept", "gap:test sign in", "tried by hand", ok=True))
        sign(p, "sprint", "1", "--accept", "gap:test sign in", "tried by hand")
        s = json.loads((p.change() / "approvals/002-sprint.json").read_text())
        self.assertEqual(s["sprint"]["checks"], {"other": "passed", "test sign in": "missing"})
        self.assertIn("test sign in", p.run("audit", "--allow-unsigned").stdout)


class Challenged(Case):
    def test_every_goal_and_requirement_has_its_row(self) -> None:
        """Acceptance A18."""
        design(self.p)
        row = "| AUTH-01 | G1 | Sessions never end | None found in the code | Kept |\n"
        good = CHALLENGE + row + "\nContradictions: none\n"
        for bad, says in ((good.replace(row, ""), "has no row for AUTH-01"), (good.replace("| G1 | G1 |", "| Speed | G2 |"), "serves G2, which is no goal"),
                          (good.replace("Sessions never end", ""), "1 blank cell(s)"), (good.replace("Sessions never end", "none"), "what happens without it"),
                          (good.replace("None found in the code", "none"), "which simpler or existing option was checked"),
                          (good.replace(row, row.replace("Kept", "Dropped: not needed")), "section 3 says that AUTH-01 is dropped, and section 8 still has it"),
                          ("Contradictions: none\n", "needs its table")):
            with self.subTest(says):
                record(self.p, sections={3: bad})
                self.assertIn(says, self.out("check", CID, "record", ok=False))
        record(self.p, sections={3: good, 1: FULL[1].replace("- G1:", "- G2: it is fast\n- G1:")})
        self.assertIn("says nothing about G2", self.out("check", CID, "record", ok=False))

    def round(self, findings: str = "None above a Nit.", mark: str = "same") -> int:
        n = reviews(self.p)
        v = json.loads((self.p.change() / f"reviews/design-r{n}.json").read_text())
        self.p.write(f"{C}/reviews/accredit-r{n}-challenger.md", report(v["fingerprint"], tuple(v["changed"]), mark, findings, name=f"accredit-r{n}-challenger", folder=self.p.change() / "reviews"))
        return n

    def test_ideate_ends_when_each_challenge_is_settled(self) -> None:
        p = self.p
        record(p, sections={6: "", 7: "", 8: ""})
        self.assertIn("no review was prepared", self.out("phase", CID, "propose", ok=False))
        out = p.run("check", CID, "design", "--prepare-review").stdout
        self.assertEqual(re.findall(r"-> reviews/(\S+)", out), ["accredit-r1-challenger.md"])
        self.round("### G1 [Blocker] Not needed\n- Evidence: doc:record#3\n- Breaks: G1")
        self.assertIn("a challenge is a Major at most", self.out("phase", CID, "propose", ok=False))
        self.round("### G1 [Major] Not needed\n- Evidence: doc:record#3\n- Breaks: G1")
        self.assertIn("accredit-r1-challenger#G1 is open", self.out("phase", CID, "propose", ok=False))
        p.run("ledger", CID, "--kind", "kept", "--ref", "accredit-r1-challenger#G1", "Dana wants it")
        p.run("phase", CID, "propose")
        # what was kept isn't argued away later: the person who signs reads it
        record(p)
        p.run("phase", CID, "accredit")
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG)
        out = self.out("ask", CID, "design", ok=True)
        for says in ("kept against a challenge: ", "Dana wants it", "impact confirmed: L-00", "challenge: AUTH-01: Kept"):
            self.assertIn(says, out)
        sign(p, "design")
        self.assertRegex(p.run("audit", "--allow-unsigned").stdout, r"Kept against a challenge.*\n\n- L-\d+ kept: Dana wants it")

    def test_goals_have_ids_and_a_dropped_one_is_gone(self) -> None:
        design(self.p)
        row = "| AUTH-01 | G1 | Sessions never end | None found in the code | Kept |\n"
        good = CHALLENGE + row + "\nContradictions: none\n"
        for sections, says in (({1: FULL[1].replace("- G1:", "-"), 3: good}, "needs its goals as a list with IDs"),
                               ({3: good.replace("| AUTH-01 | G1 |", "| AUTH-01 | whatever |")}, "names no goal of section 1"),
                               ({3: good.replace(row, "| AUTH-01, AUTH-02 | G1 | x is lost | None found in the code | Dropped: no use |\n")}, "AUTH-01 is dropped, and section 8"),
                               ({3: good.replace(row, row + "| G1 | G1 | x is lost | None found in the code | Dropped: no use |\n")}, "G1 is dropped, and section 1")):
            with self.subTest(says):
                record(self.p, sections=sections)
                self.assertIn(says, self.out("check", CID, "record", ok=False))

    def test_contradictions_and_dependencies_are_read_as_lists(self) -> None:
        from ayuna_specmaker.model.record import named_items, named_line
        label = "New dependencies or services"
        for body, want in ((f"{label}: redis 8\n", ["redis 8"]), (f"{label}:\n- redis 8\n- kafka 4\n\nTouches login: no\n", ["redis 8", "kafka 4"]),
                           (f"{label}:\n\n- redis 8\n\n- kafka 4\n", ["redis 8", "kafka 4"]), (f"- {label}:\n    - redis 8\n    - kafka 4\n- Other: x\n", ["redis 8", "kafka 4"]),
                           (f"{label}: redis 8,\nkafka 4\n\nMore text.\n", ["redis 8, kafka 4"]), ("Else: x\n", [])):
            with self.subTest(body):
                self.assertEqual(named_items(body, label), want)
        self.assertEqual(named_line(f"{label}:\n- a\n- b\n", label), "a; b")

    def test_the_dependencies_in_a_line_or_a_list(self) -> None:
        from ayuna_specmaker.model.parts import new_dependencies
        from ayuna_specmaker.model.record import SECTIONS, parse_record
        for said, want in ((" redis 8.0 - cache, kafka 3.1 - queue", ["redis", "kafka"]), (" redis: cache; kafka: queue", ["redis", "kafka"]), (" none, except redis 8", ["redis"]),
                           (" none: nothing new\n- D9: x", []), ("\n- redis 8: cache, locks and queues\n- kafka 4", ["redis", "kafka"]), (" redis and kafka", ["redis", "kafka"]),
                           ("\n- redis 8.0, kafka 3.1 or later\n- pika 1.3", ["redis", "kafka", "pika"]), ("\n- redis, kafka\n- pika", ["redis", "kafka", "pika"])):
            with self.subTest(said):
                self.assertEqual(new_dependencies(parse_record(f"## 6. {SECTIONS[6]}\n\nNew dependencies or services:{said}\n")), want)

    def test_a_row_may_put_its_id_anywhere(self) -> None:
        design(self.p)
        row = "| {} | G1 | Sessions never end | None found in the code | {} |\n"
        for name in ("[AUTH-01] Idle expiry", "Idle expiry (AUTH-01)", "**AUTH-01**: idle"):
            with self.subTest(name):
                record(self.p, sections={3: CHALLENGE + row.format(name, "Kept") + row.format("AUTH-01.3", "Dropped: no use") + "\nContradictions: none\n"})
                self.assertIn("record: PASS", self.out("check", CID, "record"))

    def test_a_scenario_is_no_row_of_its_requirement(self) -> None:
        design(self.p)
        record(self.p, sections={3: CHALLENGE + "| AUTH-01.3 | G1 | nothing | - | Dropped: rare |\n\nContradictions: none\n"})
        self.assertIn("has no row for AUTH-01", self.out("check", CID, "record", ok=False))

    def test_a_name_that_starts_with_no_is_a_name(self) -> None:
        from ayuna_specmaker.model.parts import NONE_RE
        self.assertTrue(all(NONE_RE.match(x) for x in ("none", "None: nothing", "no", "n/a", "- none")))
        self.assertFalse(NONE_RE.match("no-login"))

    def test_a_note_accepts_nothing_after_a_signature(self) -> None:
        p = self.p
        two = CHANGES.split("<!--", maxsplit=1)[0].rstrip() + "\n\n" + requirement("AUTH-02", "Second")
        approved(p, {8: two}, BACKLOG.replace("AUTH-01.1, AUTH-01.2\n", "AUTH-01.1, AUTH-01.2, AUTH-02.1\n", 1))
        p.run("cr", "add", CID, "--title", "less", "--by", "PM")
        sign(p, "request", "CR-001", "--outcome", "amend", "--reason", "yes")
        p.run("amend", CID, "--reason", "less", "--cr", "CR-001", "--to", "propose")
        record(p, sections={8: CHANGES})
        p.run("phase", CID, "accredit")
        reviews(p, mark="weaker")
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG)
        p.run("ledger", CID, "--kind", "decision", "--ref", "AUTH-02, AUTH-02.1", "Dana doesn't need it")
        self.assertRegex(self.out("ask", CID, "design", ok=False), r'--accept "weaker:[^"]*AUTH-02"')

    def test_what_the_user_drops_is_no_weakening(self) -> None:
        for decided in (True, False):
            with self.subTest(decided=decided):
                self.setUp()
                p = self.p
                two = FULL[1].replace("- G1:", "- G2: it is fast\n- G1:")
                rows = CHALLENGE + "| G2 | G2 | It is slow | None found in the code | {} |\n| AUTH-01 | G1 | It lasts | None found in the code | Kept |\n\nContradictions: none\n"
                record(p, sections={1: two, 3: rows.format("Open"), 6: "", 7: "", 8: ""})
                self.round("### G1 [Major] Nobody asked for speed\n- Evidence: doc:record#1\n- Breaks: rule:challenger-1")
                dropped = {3: rows.format("Dropped: Dana doesn't need it")}
                record(p, sections={1: two, **dropped, 6: "", 7: "", 8: ""})
                self.assertIn("section 3 says that G2 is dropped, and section 1", self.out("check", CID, "design", "--prepare-review", ok=False))
                record(p, sections={1: two, 3: rows.format("Kept: Dana wants it"), 6: "", 7: "", 8: ""})             # an outcome alone is no edit
                self.assertIn("round 1", p.run("check", CID, "design", "--prepare-review").stdout)
                record(p, sections={**dropped, 6: "", 7: "", 8: ""})
                self.assertIn("only the user changes what the design promises", self.out("check", CID, "design", "--prepare-review", ok=False))
                p.run("ledger", CID, "--kind", "decision" if decided else "fix", "--ref", "G2", "Dana doesn't need speed")
                self.round(mark="weaker")
                p.run("phase", CID, "propose")
                record(p, sections=dropped)
                p.run("phase", CID, "accredit")
                reviews(p)
                p.run("phase", CID, "scrum")
                p.write(f"{C}/backlog.md", BACKLOG)
                out = self.out("ask", CID, "design", ok=decided)
                self.assertIn("1/goals - the user dropped it after a challenge (L-00" if decided else '--accept "weaker:1/goals"', out)


class Order(Case):
    def backlog(self, text: str) -> str:
        (self.p.change() / "backlog.md").write_text(text)
        return self.out("check", CID, "backlog")

    def test_stories_and_tasks_say_what_they_need(self) -> None:
        """Acceptance A10."""
        design(self.p)
        self.assertIn("backlog: PASS", self.backlog(BACKLOG))
        for old, new, says in (("- **Depends**: none\n", "", "has no '- **Depends**: ...' line"), ("**Depends**: none", "**Depends**: S9", "unknown story S9"),
                               ("**Depends**: none", "**Depends**: S1", "depends on itself"), (" - needs: none", "", "T1.1: task has no 'needs:'"),
                               ("needs: T1.1", "needs: T1.3", "needs T1.3, which is no earlier task"), ("needs: T1.1", "needs: T2.1", "belongs to another story"),
                               ("needs: T1.1", "needs: the tests", "names no task")):
            with self.subTest(says):
                self.assertIn(says, self.backlog(BACKLOG.replace(old, new)))

    def test_a_need_names_a_story(self) -> None:
        design(self.p)
        self.assertIn("'Depends: the login page' names no story", self.backlog(BACKLOG.replace("**Depends**: none", "**Depends**: the login page")))

    def test_the_order_and_its_cycles(self) -> None:
        design(self.p)
        head, plan = BACKLOG.split("#### S1", 1)[0], "\n## Sprint Plan\n\n| Sprint | Goal | Stories | Points |\n|---|---|---|---|\n| 1 | All | S1, S2, S3 | 3 |\n"

        def story(n: int, needs: str, priority: str = "Must", file: str = "") -> str:
            return (f"#### S{n} - As a user, I want {n}, so that x\n- **Covers**: {'AUTH-01.1, AUTH-01.2' if n == 1 else 'none'}\n- **Design**: Build\n- **Points**: 1\n- **Priority**: "
                    f"{priority}\n- **Depends**: {needs}\n- **Type**: {'story' if n == 1 else 'chore'}\n- [ ] T{n}.1 Do - files: {file or f'src/{n}.py'} - needs: none\n\n")
        self.assertIn("dependency cycle: S1 -> S2 -> S1", self.backlog(head + story(1, "S2") + story(2, "S1") + story(3, "none") + plan))
        out = self.backlog(head + story(1, "none", file="src/a.py") + story(2, "none", file="src/a.py") + story(3, "S2", file="src/a.py") + plan)
        self.assertIn("S1 and S2 both change src/a.py", out)
        self.assertNotIn("S2 and S3 both", out)
        from ayuna_specmaker.model.backlog import parse_backlog
        from ayuna_specmaker.plan_order import story_order
        b = parse_backlog(head + story(1, "S3") + story(2, "none", "Could") + story(3, "none", "Should") + plan)[0]
        self.assertEqual(story_order(b, 1), ["S3", "S1", "S2"])


REDIS = "| redis | redis.io, official | none | 2025-12-01 | valkey: no gain | BSD-3-Clause | one package | 8.0.1 | 2026-01-02 with osv-scanner |\n"
HEAD = "| Dependency | Source | Known weaknesses | Maintenance | Compared with | Licence | Reach | Pinning | Checked on |\n|---|---|---|---|---|---|---|---|---|\n"


class Security(Case):
    def test_a_new_dependency_has_its_check(self) -> None:
        """Acceptance A19."""
        p = self.p
        design(p)
        changes = CHANGES.replace("- Technology and deployment: N/A: nothing new\n", "").replace(
            "## Page: app/", "## Page: index.md\n\n## Technology and deployment\n\n### Redis\nChange: added\n\nRedis 8.0.\n\n## Page: app/", 1)
        said = FULL[6].replace("services: none", "services: redis 8.0")
        for table, says in (("", "lists redis without its security check"), (HEAD + REDIS.replace("BSD-3-Clause", ""), "doesn't say: Licence"),
                            (HEAD + REDIS.replace("2026-01-02 with", "last week with"), "needs its date"),
                            (HEAD + REDIS.replace("2025-12-01", "active"), "needs the date of its last release"),
                            (HEAD + REDIS.replace("valkey: no gain", ""), "doesn't say: Compared with"),
                            (HEAD + REDIS.replace("BSD-3-Clause", "SSPL-1.0"), "'SSPL-1.0' is no permissive licence"),
                            (HEAD + REDIS + REDIS.replace("| redis |", "| kafka |"), "checks kafka, which the line")):
            with self.subTest(says):
                record(p, sections={6: said + "\n" + table, 8: changes})
                self.assertIn(says, self.out("check", CID, "record", ok=False))
        record(p, sections={6: said + "\n" + HEAD + REDIS.replace("BSD-3-Clause", "SSPL-1.0, because the team runs it already"), 8: changes})
        self.assertIn("record: PASS", self.out("check", CID, "record"))
        record(p, sections={6: said + "\n" + HEAD + REDIS, 8: changes})
        self.assertIn("record: PASS", self.out("check", CID, "record"))
        p.run("phase", CID, "accredit")
        self.assertIn("accredit-r2-security.md", p.run("check", CID, "design", "--prepare-review").stdout)
        reviews(p)
        p.run("phase", CID, "scrum")
        p.write(f"{C}/backlog.md", BACKLOG.replace("Build, D1", "Build, D1, index.md#redis"))
        self.assertIn("security check of redis; Source: redis.io, official", self.out("ask", CID, "design", ok=True))


class Licences(unittest.TestCase):
    def test_which_licences_come_first(self) -> None:
        from ayuna_specmaker.checks.dependencies import PERMISSIVE_RE
        for yes in ("MIT", "`MIT`", "BSD-3-Clause", "3-clause BSD", "Apache-2.0", "Apache License 2.0", "ISC", "PSF-2.0", "Apache-2.0 OR MIT"):
            self.assertTrue(PERMISSIVE_RE.search(yes), yes)
        for no in ("GPL-3.0", "LGPL-2.1", "AGPL-3.0-only", "SSPL-1.0", "BUSL-1.1", "MPL-2.0", "proprietary", "unknown", "permitted"):
            self.assertFalse(PERMISSIVE_RE.search(no), no)

    def test_a_signed_design_keeps_the_columns_of_1_0(self) -> None:
        from ayuna_specmaker.checks.dependencies import check_dependencies
        from ayuna_specmaker.model.record import parse_record
        from ayuna_specmaker.util import Report
        old = "| Dependency | Source | Known weaknesses | Licence | Reach | Pinning | Checked on |\n|---|---|---|---|---|---|---|\n"
        text = "## 6. Decisions\n\nNew dependencies or services: redis 8.0\n\n" + old + "| redis | redis.io | none | SSPL | one package | 8.0.1 | 2026-01-02 |\n"
        for signed in (True, False):
            rep = Report()
            check_dependencies(parse_record(text), rep, signed)
            self.assertEqual(bool(rep.errors), not signed, rep.errors)


class Scanner(Case):
    from_here = staticmethod(to_sprint)

    def gate(self, line: str) -> None:
        pm = self.p.tmp / "specmaker/project.md"
        pm.write_text(re.sub(r"(?m)^- security: .*\n", line, pm.read_text()))

    def test_without_a_gate_a_person_accepts_it(self) -> None:
        self.gate("")
        built(self.p)
        self.assertIn("security:no-gate", self.out("ask", CID, "sprint", "1", ok=False))
        self.assertIn("accepted for security: no-gate - a toy", self.out("ask", CID, "sprint", "1", "--accept", "security:no-gate", "a toy", ok=True))
        self.assertIn("security", self.out("doctor"))
        self.gate("")
        pm = self.p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("- test: ", "- security: `false`\n- test: "))
        verify_sprint(self.p, ok=False)
        self.assertIn("security", self.out("ask", CID, "sprint", "1", ok=False))

    def test_a_new_line_in_the_ignore_file_is_accepted_by_name(self) -> None:
        self.p.write(".scanner-ignore", "# why\nCVE-2026-1\n")
        self.p.write(".gitleaksignore", "abc\n")
        built(self.p, deviations="- `.scanner-ignore`: a false alarm\n- `.gitleaksignore`: a test key\n")
        out = self.out("ask", CID, "sprint", "1", ok=False)
        self.assertIn('security:.scanner-ignore: CVE-2026-1', out)
        self.assertNotIn("why", out)
        ok = ("--accept", "security:.scanner-ignore: CVE-2026-1", "not reachable")
        out = self.out("ask", CID, "sprint", "1", *ok, ok=True)
        self.assertIn("accepted for security: .scanner-ignore: CVE-2026-1 - not reachable", out)
        self.assertIn("new line in .gitleaksignore: abc", out)
        self.assertIn("security:no-gate is nothing that is open", self.out("ask", CID, "sprint", "1", *ok, "--accept", "security:no-gate", "x", ok=False))
        self.p.write(".gitignore", "results.xml\n.scanner-ignore\n")
        self.p.sh("git rm -q --cached .scanner-ignore && git add -A && git commit -qm hide")
        verify_sprint(self.p)
        self.assertIn("isn't in Git", self.out("ask", CID, "sprint", "1", ok=False))


class EarlyIgnores(Case):
    def test_a_line_from_before_the_sprint_is_accepted_too(self) -> None:
        p = self.p
        approved(p)
        p.write(".scanner-ignore", "CVE-2026-9 # until March\n")
        commit(p)
        p.run("sprint-start", CID, "1", "--accept", "early-code:all", "until March")
        built(p)
        out = self.out("ask", CID, "sprint", "1", ok=False)
        self.assertIn("--accept 'security:.scanner-ignore: CVE-2026-9 # until March'", out)

    def test_another_gate_is_shown_and_hides_nothing(self) -> None:
        p = self.p
        approved(p)
        p.run("sprint-start", CID, "1")
        pm = p.tmp / "specmaker/project.md"
        pm.write_text(pm.read_text().replace("`true` ignores `.scanner-ignore`", "`true` ignores `.other-ignore`"))
        p.write(".scanner-ignore", "CVE-2026-9\n")
        built(p, deviations="- `.scanner-ignore`: a false alarm\n")
        out = self.out("ask", CID, "sprint", "1", ok=False)
        self.assertIn("security:.scanner-ignore: CVE-2026-9", out)
        out = self.out("ask", CID, "sprint", "1", "--accept", "security:.scanner-ignore: CVE-2026-9", "false alarm", ok=True)
        self.assertRegex(out, r"quality gate removed or replaced: .*\.scanner-ignore")
        self.assertRegex(out, r"quality gate now: .*\.other-ignore")


class Lite(Case):
    @staticmethod
    def from_here(p: Project) -> None:
        start(p)
        p.run("new", CID, "--track", "lite")

    def test_the_same_questions_on_lite(self) -> None:
        self.assertIn("impact", self.out("status", CID).lower())
        record(self.p, base={**LITE, 3: "Contradictions: none\n", 6: "None: no choice.\n\n" + NAMED_LINES, 8: NO_TOPICS + on_page("a", requirement("A-01"), new=True)},
               sections={3: "Contradictions: none\n"})
        self.assertIn("needs its table", self.out("check", CID, "record", ok=False))


if __name__ == "__main__":
    unittest.main()
