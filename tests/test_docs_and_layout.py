"""Docs and code layout: walkthrough replays, word budgets, module layers, tidiness.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    NO_TOPICS,
    PACKAGE,
    REPO,
    RETRO,
    SPECMAKER,
    Project,
    commit,
    on_page,
    record,
    requirement,
    reviews,
    sign,
    start,
    write_area,
)

from ayuna_specmaker.model import roadmap
from ayuna_specmaker.model.record import parse_record
from ayuna_specmaker.setup import files
from ayuna_specmaker.setup.hosts import CHECK, HOSTS
from ayuna_specmaker.setup.site import ZENSICAL
from ayuna_specmaker.system import contracts as system_contracts
from ayuna_specmaker.system import page as system_page
from ayuna_specmaker.util import VERSION


class Walkthroughs(unittest.TestCase):
    """The walkthroughs in docs/ show real command output: a test replays each story and every output
    block must still match. docs/use-cases/growing-system.md also shows component and roadmap blocks, which
    must stay valid as the formats evolve, and every command a walkthrough shows must exist."""

    DOC = REPO / "docs/use-cases/growing-system.md"

    def blocks(self, lang: str) -> list:
        return re.findall(r"```" + lang + r"\n(.*?)```", self.DOC.read_text(), re.DOTALL)

    def test_blocks_parse_cleanly(self) -> None:
        md = self.blocks("markdown")
        roadmaps = [b for b in md if b.startswith("# Roadmap")]
        parts = [b for b in md if "### Component:" in b]
        self.assertTrue(roadmaps and len(parts) >= 4, "the walkthrough lost a component or roadmap block")
        for b in roadmaps:
            ms, rep = roadmap.parse_roadmap(b)
            self.assertEqual(rep.errors, [], b)
            self.assertTrue(all(m.goal and m.features for m in ms))
        for b in parts:
            text = b if b.startswith("## ") else "## Page: x/index.md\n\n## Component\n\n" + b
            record = parse_record("## 8. Changes to the design\n\n" + text)
            self.assertEqual(record.odd, (), b)
            for c in (c for c in record.changes if c.block.text.startswith("### Component:")):
                component, one = system_page.read_component(c.block)
                system_page.lint_component(component, one, "walkthrough", [])
                self.assertEqual(one.errors, [], b)
        decls = re.findall(r"`(- [a-z0-9-]+/[a-z0-9-]+: (?:compatible|breaking[^`]*))`", self.DOC.read_text())
        self.assertTrue(decls)
        for d in decls:
            self.assertRegex(d, system_contracts.CONTRACT_DECL_RE)

    def check_replay(self, doc: Path, replay: str) -> None:
        """Every output block of `doc` is found, in order, in a fresh replay of its story (dates and commit
        hashes normalised)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("walkthroughs", REPO / "tests" / "walkthroughs.py")
        story = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(story)
        tmp = Path(tempfile.mkdtemp(prefix="specmaker-walkthrough-"))
        try:
            transcript = getattr(story, replay)(tmp / "acme-notes")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        norm = lambda t: re.sub(r"\b[0-9a-f]{10,40}\b", "HASH", re.sub(r"\d{4}-\d{2}-\d{2}", "DATE", t))
        lines = norm(transcript).splitlines()
        stale = []
        blocks = re.findall(r"```text\n(.*?)```", doc.read_text(), re.DOTALL)
        self.assertTrue(blocks)
        for block in blocks:
            want = [ln for ln in norm(block).splitlines() if ln.strip() and ln.strip() != "..."]
            self.assertTrue(want[0].startswith("$ specmaker "), f"output blocks start with the command: {want[0]}")
            found = False
            for first in (i for i, ln in enumerate(lines) if ln == want[0]):
                rest = iter(lines[first + 1:])
                if all(any(ln == w for ln in rest) for w in want[1:]):
                    found = True
                    break
            if not found:
                stale.append(want[0])
        self.assertEqual(stale, [], f"these output blocks in {doc.name} no longer match the replay: update the "
                                    f"doc from tests/walkthroughs.py ({replay}), or fix the regression")

    def test_system_outputs_match_a_replay(self) -> None:
        self.check_replay(self.DOC, "replay_system")

    def test_tracks_outputs_match_a_replay(self) -> None:
        self.check_replay(REPO / "docs/walkthrough-lite.md", "replay_tracks")

    def test_unknowns_outputs_match_a_replay(self) -> None:
        self.check_replay(REPO / "docs/walkthrough-full.md", "replay_unknowns")

    def test_commands_exist(self) -> None:
        sub = subprocess.run([SPECMAKER, "-h"], capture_output=True, text=True, check=False).stdout
        known = set(re.search(r"\{([a-z,\-]+)\}", sub).group(1).split(","))
        for doc in (self.DOC, REPO / "docs/walkthrough-lite.md", REPO / "docs/walkthrough-full.md"):
            used = set(re.findall(r"^\$ specmaker ([a-z-]+)", doc.read_text(), re.MULTILINE))
            used |= set(re.findall(r"`specmaker ([a-z-]+) ", doc.read_text()))
            self.assertTrue(used, doc.name)
            self.assertEqual(sorted(used - known), [], doc.name)


class DocsInSync(unittest.TestCase):
    """The reference covers every command and option, the guide every command and setting (design 12.3)."""

    DOCS = REPO / "docs"
    GITHUB = "https://github.com/ayunaoss/ayuna-specmaker/blob/main/"

    def commands(self, *args: str) -> list[str]:
        out = subprocess.run([SPECMAKER, *args, "-h"], capture_output=True, text=True, check=False).stdout
        m = re.search(r"\{([a-z,\-]+)\}", out)
        return m[1].split(",") if m else []

    def options(self, *args: str) -> set[str]:
        out = subprocess.run([SPECMAKER, *args, "-h"], capture_output=True, text=True, check=False).stdout
        return set(re.findall(r"(--[a-z][a-z-]+)", out)) - {"--help"}

    def test_every_command_and_option_is_documented(self) -> None:
        ref = (self.DOCS / "reference/commands.md").read_text()
        guide = (self.DOCS / "guide.md").read_text()
        guide = guide[guide.index("## Every command"):guide.index("## Settings")]
        everywhere = ref + "".join(f.read_text() for f in (self.DOCS / "reference").glob("*.md"))
        missing = []
        for cmd in self.commands():
            missing += [f"command {cmd} in {name}" for name, text in (("commands.md", ref), ("the guide", guide)) if not re.search(rf"`{cmd}\b", text)]
            for h in [[cmd, x] for x in self.commands(cmd)] if cmd in ("ask", "cr", "approvers") else [[cmd]]:
                missing += [f"option {' '.join(h)} {opt}" for opt in self.options(*h) if opt not in everywhere]
        self.assertEqual(missing, [])

    def test_the_settings_are_those_of_the_template(self) -> None:
        policy = (PACKAGE / "templates/project.md").read_text()
        policy = policy[policy.index("## Review Policy"):policy.index("## Approvers")]
        self.assertIn("`- Main branch: <name>`", policy)             # the one that is only needed if it can't be found
        there = {"Main branch", *re.findall(r"(?m)^- ([A-Z][^:\n]*):", policy)}
        self.assertEqual(there, {"Default preset", "Reviewer model", "Reviewer agent", "Mode", "Human gates", "Sprint capacity", "Main branch"})
        for name in there:
            self.assertIn(f"`{name}`", (self.DOCS / "guide.md").read_text())
            self.assertIn(f"| `{name}` |", (self.DOCS / "reference/project.md").read_text())

    def test_what_belongs_to_a_list_item_is_indented_by_four(self) -> None:
        """GitHub is content with three spaces; on the website the list ends there, and the numbers start again."""
        for f in self.DOCS.rglob("*.md"):
            at, fence, block, prev = 0, False, False, ""
            for n, ln in enumerate(f.read_text().splitlines(), 1):
                inside, fence = fence, fence != bool(re.match(r"\s*```", ln))
                if m := re.match(r"(\d+)\. ", ln) if not inside else None:
                    self.assertIn(int(m[1]), (1, at + 1), f"{f.name}:{n}: something not indented ended the list before")
                    self.assertFalse(block and prev, f"{f.name}:{n}: needs an empty line before it")
                    at, block = int(m[1]), False
                elif at and ln.startswith(" "):
                    self.assertTrue(ln.startswith("    "), f"{f.name}:{n}")
                    block = block or not prev
                elif ln:
                    at = 0
                prev = ln

    def test_the_guide_is_short_and_shows_pictures(self) -> None:
        text = (self.DOCS / "guide.md").read_text()
        self.assertLessEqual(len(text.split()), 3000)
        for f in (self.DOCS / "guide.md", *self.DOCS.glob("walkthrough-*.md"), *(self.DOCS / "use-cases").glob("*.md")):
            self.assertIn("```mermaid", f.read_text(), f.name)

    def test_every_link_leads_somewhere(self) -> None:
        """Files and headings. A link that leaves docs/ names GitHub, because the website holds only docs/."""
        gone = []
        for f in [*self.DOCS.rglob("*.md"), REPO / "README.md", REPO / "examples/acme-notes/README.md"]:
            text = re.sub(r"(?ms)^\s*```.*?^\s*```", "", f.read_text())
            for to in re.findall(r"\]\(([^)\s]+)\)", text):
                at, _, anchor = to.partition("#")
                if at.startswith(self.GITHUB):
                    target = REPO / at.removeprefix(self.GITHUB)
                elif "://" in at:
                    continue
                else:
                    target = (f.parent / at).resolve() if at else f
                    if self.DOCS in f.parents and self.DOCS not in target.parents:
                        gone.append(f"{f.name}: {to} leaves docs/")
                if not target.exists() or anchor and anchor not in self.anchors(target):
                    gone.append(f"{f.relative_to(REPO)}: {to}")
        self.assertEqual(gone, [])

    def test_the_readme_works_on_pypi_too(self) -> None:
        """PyPI shows it as the project's page, where a relative link leads nowhere."""
        text = re.sub(r"(?ms)^\s*```.*?^\s*```", "", (REPO / "README.md").read_text())
        links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|href)="([^"]+)"', text)
        self.assertGreater(len(links), 20)
        self.assertEqual([x for x in links if not x.startswith("https://")], [])

    @staticmethod
    def anchors(f: Path) -> set[str]:
        text = re.sub(r"(?ms)^\s*```.*?^\s*```", "", f.read_text())
        return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in re.findall(r"(?m)^#+ (.+)$", text)}

    def test_the_website_shows_every_page(self) -> None:
        site = (REPO / "zensical.toml").read_text()
        self.assertEqual({f.relative_to(self.DOCS).as_posix() for f in self.DOCS.rglob("*.md")}, set(re.findall(r'"([\w./-]+\.md)"', site)))
        for text in (site, (REPO / "README.md").read_text()):
            self.assertIn(f"uvx zensical@{ZENSICAL} serve", text)

    def test_the_workflow_and_the_host_settings_are_documented_as_shipped(self) -> None:
        page = (self.DOCS / "reference/ci-and-audit.md").read_text()
        self.assertIn(f"uvx ayuna-specmaker@{VERSION} ", CHECK)                 # `specmaker` on PyPI is another project
        self.assertIn(f"uvx ayuna-specmaker@{VERSION} ", (PACKAGE / "templates/ci.sh").read_text())
        shown = re.findall(r"(?ms)^\*\*(\w[\w ]+)\*\*, `[^`]+`.*?^```yaml\n(.*?)^```", page)
        self.assertEqual({host for host, _ in shown}, set(HOSTS))
        for host, flow in shown:
            for what in (CHECK, "SPECMAKER_BASE"):
                self.assertIn(what, flow, host)
            self.assertEqual([x for x in re.findall(r"uses: (\S+)", flow) if not re.search(r"@[0-9a-f]{40}$", x)], [])
        release = (REPO / ".github/workflows/release.yml").read_text()
        self.assertEqual([x for x in re.findall(r"uses: (\S+)", release) if not re.search(r"@[0-9a-f]{40}$", x)], [])
        for host in HOSTS:
            self.assertIn(f"| {host} |", page)


class LiteRecords(unittest.TestCase):
    """The lite track has a short retro. Its template, the guide that names it and the docs must agree, and a
    docs-only change must run the whole cycle with it."""

    RETRO = PACKAGE / "templates"

    def test_lite_template_is_named_and_short(self) -> None:
        text = (self.RETRO / "retro-lite.md").read_text()
        self.assertIn("lite", (PACKAGE / "guides/phases/retro.md").read_text())
        self.assertLess(len(text.splitlines()), 20)
        self.assertLess(len(text), len((self.RETRO / "retro.md").read_text()) * 7 // 10)
        self.assertIn("retro-lite-template", (PACKAGE / "skill/SKILL.md").read_text())
        self.assertIn("a short form: what shipped, drift, one lesson", (REPO / "docs/reference/tracks.md").read_text())

    def test_docs_change_runs_the_whole_cycle_with_the_short_record(self) -> None:
        p = Project()
        try:
            start(p)
            write_area(p, "docs/one", "ONE")
            commit(p)
            cid = "tweak"
            p.run("new", cid, "--track", "lite", "--kind", "docs")
            record(p, cid, {8: NO_TOPICS + on_page("docs/one", requirement("ONE-02"))})
            p.run("phase", cid, "accredit")
            reviews(p, cid)
            sign(p, "design", cid=cid)
            p.run("phase", cid, "retro")
            f = p.change(cid) / "retro.md"
            self.assertIn("- Lesson:", f.read_text())        # `phase retro` wrote the short form
            self.assertIn("still empty: TL;DR, Shipped, Drift, Lesson", p.run("archive", cid, ok=False).stdout)
            f.write_text(RETRO)
            commit(p)
            p.run("archive", cid)
            self.assertIn("ONE-02", (p.tmp / "docs/design/app/docs/one.md").read_text())
        finally:
            p.cleanup()


class SetupDocs(unittest.TestCase):
    """The setup sections describe what `init`, `update` and `uninstall` really do."""

    def test_documented_places_and_commands_are_real(self) -> None:
        section = (REPO / "docs/reference/setup.md").read_text()
        readme = (REPO / "README.md").read_text()
        for at in (files.SKILL_AT, files.LINK_AT, files.CLAUDE_AT, files.OPENCODE_AT, files.CODEX_AT, "AGENTS.md", "CLAUDE.md",
                   "/etc/specmaker/allowed_signers", "~/.config/specmaker/", "~/.cache/specmaker"):
            self.assertIn(at, section, at)
        for text in (section, readme):
            for said in ("uv tool install ayuna-specmaker", "specmaker init --tools", "specmaker update", "specmaker uninstall", "uvx specmaker"):
                self.assertIn(said, text)

    def test_no_text_names_what_is_gone(self) -> None:
        """Old names of files, skills and commands. The design documents tell the history, so they may."""
        old = re.compile(r"references/|review-protocol|install\.sh|npx skills|SPECMAKER_HOME|\$SM\b|"
                         r"specmaker-(?:ideate|propose|accredit|scrum|sprint|retro)\b|specmaker (?:spec|system|coverage|list|verify|signoff)\b(?!:)|`(?:spec|system|coverage|signoff) --")
        in_package = re.compile(r"how-to §|goldfish")
        found = [f"{f.relative_to(REPO)}:{n}: {m[0]}" for f in [*PACKAGE.rglob("*.py"), *PACKAGE.rglob("*.md"), REPO / "README.md", *(REPO / "docs").rglob("*.md")]
                 if f.name not in ("design.md", "from-0.5.md", "copies.py")
                 for n, ln in enumerate(f.read_text().splitlines(), 1) if (m := old.search(ln) or (in_package.search(ln) if PACKAGE in f.parents else None))]
        self.assertEqual(found, [])


class CodeLayout(unittest.TestCase):
    """The rules live in one package, ayuna_specmaker. The
    size limits are those of the design (11.1). The layer order keeps imports one-way, so there are no import cycles."""

    CORE = PACKAGE
    FILE_LINES, FUNCTION_LINES, SKILL_WORDS, GUIDE_WORDS = 300, 60, 600, 1000          # design 11.1
    # lower layers never import higher ones
    LAYERS: ClassVar = ["shape", "markdown", "util", "model.blocks", "model.state", "model.workspace", "system.map", "system.component",
              "system.places", "system.order", "files", "model.ledger", "model.record", "model.design_files", "model.header", "model.master",
              "model.layout10", "model.archived", "model.shown", "model.completions", "model.building", "system.drafts", "system.revisions",
              "model.oldrecords", "model.attempts", "specs", "git.states", "git.history", "git.compare", "git.restore", "git.without",
              "approvals.signers", "approvals.keys", "approvals.parts", "approvals.signature", "approvals.unfinished", "approvals.statement",
              "approvals.mode", "approvals.progress", "approvals.moved", "model.roadmap", "evidence.results", "system.charter", "system.guarded",
              "evidence.code", "system.page", "system.delta", "system.contracts", "system.relations", "system.repositories", "system.check",
              "model.parts", "rows", "sizing", "model.named", "model.backlog", "unknowns", "spikes", "plan_order", "documents", "git.snapshot",
              "linked.projects", "rework", "reopening", "checks.master", "checks.changes", "checks.challenge", "checks.template", "checks.impact",
              "checks.experiment", "checks.dependencies", "checks.record", "checks.verifier", "model.versions", "guides", "model.reports",
              "model.seen", "model.rounds", "instructions", "checks.findings", "checks.answers", "checks.reviews", "checks.backlog", "checks.lite",
              "requests", "approvals.verify", "needs", "targets", "approvals.marks", "linked.copy", "linked.current", "ready", "evidence.gates",
              "system.carried", "checks.proof", "checks.sprint", "checks.fixes", "checks.accreditation", "phases", "asks.common", "checks.closing",
              "asks.decisions", "asks.shown", "setup.block", "setup.edits", "setup.site", "asks.showing", "asks.summary", "asks.design",
              "asks.agreed", "asks.rewind", "checks.scanners", "evidence.trace", "forms", "asks.sprint", "audit.project", "audit.statements",
              "audit.rules", "linked.reported", "audit.replay", "audit.pages", "audit.pull_request", "audit.merged", "audit.report", "asks.finish",
              "asks.drop", "kinds", "steps", "cli.status", "cli.changes", "cli.approvers", "retro", "cli.archive", "cli.ask", "setup.link",
              "setup.line", "setup.rules", "setup.files", "setup.foreign", "setup.relocate", "linked.trust", "linked.complete", "audit.others",
              "cli.audit", "cli.settings", "cli.lifecycle", "cli.sign", "cli.attempt", "setup.hosts", "setup.copies", "setup.isolation",
              "setup.doctor", "setup.move", "cli.carry", "cli.setup", "cli.update", "work", "cli.sprint", "cli.records", "cli.review", "cli.check",
              "cli.next", "cli.phase", "cli.gates", "linked.take", "cli.design", "cli.doctor", "cli.complete", "cli.parser", "cli.main"]

    def modules(self) -> dict:
        return {".".join(f.relative_to(self.CORE).with_suffix("").parts): f
                for f in sorted(self.CORE.rglob("*.py")) if not f.name.startswith("__")}

    def test_sizes(self) -> None:
        import ast
        over = []
        for name, f in self.modules().items():
            text = f.read_text()
            if (n := len(text.splitlines())) > self.FILE_LINES:
                over.append(f"{name}: {n} lines")
            over += [f"{name}.{x.name}: {x.end_lineno - x.lineno + 1} lines" for x in ast.walk(ast.parse(text))
                     if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.end_lineno - x.lineno + 1 > self.FUNCTION_LINES]
        guides = sorted((self.CORE / "guides").rglob("*.md"))
        self.assertGreater(len(guides), 40)
        for f, limit in [(self.CORE / "skill/SKILL.md", self.SKILL_WORDS), *((g, self.GUIDE_WORDS) for g in guides)]:
            if (n := len(f.read_text().split())) > limit:
                over.append(f"{f.relative_to(self.CORE)}: {n} words")
        self.assertEqual(over, [], "split it by topic or responsibility, never just by size")

    def test_ruff_finds_nothing(self) -> None:
        r = subprocess.run([sys.executable, "-m", "ruff", "check", "--output-format", "concise"], cwd=REPO,
                           capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode, 0, "run `uv run ruff check --fix`\n" + r.stdout + r.stderr)

    def test_test_files_stay_small(self) -> None:
        """Tests are split by feature so an edit loads one small file, not a 3,000-line one. Same rule as
        modules: split along a real seam, or raise the limit here with a reason."""
        tests = REPO / "tests"
        limits = {"support.py": 420}
        over = [f"{f.name}: {len(f.read_text().splitlines())} lines > {limits.get(f.name, 700)}"
                for f in sorted(tests.glob("*.py"))
                if f.name != "walkthroughs.py" and len(f.read_text().splitlines()) > limits.get(f.name, 700)]
        self.assertEqual(over, [])
        # every test lives in a test_*.py file that unittest discovers
        self.assertFalse((tests / "test_specmaker.py").exists(), "the old monolithic test file is back")

    def test_imports_follow_the_layers(self) -> None:
        import ast
        mods = self.modules()
        self.assertEqual(sorted(mods), sorted(self.LAYERS), "add the new module to LAYERS")
        rank = {m: i for i, m in enumerate(self.LAYERS)}
        upward = []
        for name, f in mods.items():
            pkg = name.split(".")[:-1]
            for node in ast.walk(ast.parse(f.read_text())):
                targets = []
                if isinstance(node, ast.Import):          # import ayuna_specmaker.x
                    targets = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level:                        # from .x import y / from . import x
                        base = ["ayuna_specmaker"] + pkg[:len(pkg) - (node.level - 1)]
                    else:                                 # from ayuna_specmaker.x import y
                        base = []
                    mod = base + (node.module.split(".") if node.module else [])
                    targets = [".".join(mod)] + [".".join(mod + [a.name]) for a in node.names]
                for t in targets:
                    t = t[len("ayuna_specmaker."):] if t.startswith("ayuna_specmaker.") else None
                    if t in rank and rank[t] >= rank[name]:
                        upward.append(f"{name} imports {t}")
        self.assertEqual(upward, [])


class Tidiness(unittest.TestCase):
    """Markdown stays tidy."""

    def markdown_files(self) -> list:
        return [p for p in REPO.rglob("*.md") if not {".git", ".venv"} & {*p.parts}]

    def test_no_empty_or_unclosed_code_blocks(self) -> None:
        problems = []
        for p in self.markdown_files():
            text = p.read_text()
            fences = re.findall(r"(?m)^[ \t]*(`{3,}|~{3,})", text)
            if len(fences) % 2:
                problems.append(f"{p.relative_to(REPO)}: unclosed code block")
            for m in re.finditer(r"(?ms)^[ \t]*```[\w-]*\n(.*?)^[ \t]*```", text):
                if not m.group(1).strip():
                    problems.append(f"{p.relative_to(REPO)}:{text[:m.start()].count(chr(10)) + 1}: empty code block")
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
