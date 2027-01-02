"""Setting up a project for the four tools: init, update, uninstall, the version line and doctor (design 11.4).

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
import forked
from support import REPO, SPECMAKER, Project, commit, set_gate_mode, start

from ayuna_specmaker.cli.parser import build
from ayuna_specmaker.model.workspace import Workspace
from ayuna_specmaker.setup import rules
from ayuna_specmaker.setup.files import CLAUDE_AT, CODEX_AT, LINK_AT, OPENCODE_AT, SKILL, SKILL_AT
from ayuna_specmaker.setup.line import record
from ayuna_specmaker.setup.site import plan_site
from ayuna_specmaker.util import VERSION

ALL = "claude,opencode,codex,antigravity"


# what stays when specmaker goes: the record, the design and the website
RECORD = ("specmaker/", "docs/", "zensical.toml")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()
        self.addCleanup(self.p.cleanup)
        self.home = self.p.tmp / ".git/home"          # Git doesn't look at it
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith("SPECMAKER_")}, "HOME": str(self.home),
                    "XDG_CONFIG_HOME": str(self.home / ".config"), "XDG_CACHE_HOME": str(self.home / ".cache"),
                    "SPECMAKER_ALLOWED_SIGNERS": str(self.home / "none")}

    def run_(self, *args: str, say: str = "", ok: bool = True) -> str:
        if args[0] in ("init", "update") and "--repository" not in args:
            args = (*args, "--repository", self.p.repository)
        r = forked.run(list(args), self.p.tmp, self.env, say)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def files(self) -> dict[str, str]:
        return {f.relative_to(self.p.tmp).as_posix(): os.readlink(f) if f.is_symlink() else f.read_text()
                for f in self.p.tmp.rglob("*") if ".git" not in f.relative_to(self.p.tmp).parts and (f.is_file() or f.is_symlink())}

    def at(self, name: str) -> Path:
        return self.p.tmp / name


class Init(Case):
    def test_all_four_tools(self) -> None:
        out = self.run_("init", "--tools", ALL, say="y\n")
        self.assertEqual(self.at(SKILL_AT).read_bytes(), SKILL.read_bytes())
        self.assertEqual((self.at(LINK_AT) / "SKILL.md").resolve(), self.at(SKILL_AT).resolve())
        self.assertIn("specmaker next", self.at("AGENTS.md").read_text())
        claude = json.loads(self.at(CLAUDE_AT).read_text())["permissions"]
        self.assertIn("Bash(specmaker sign *)", claude["deny"])
        self.assertEqual(claude["ask"], ["Bash(specmaker gates *)"])
        self.assertIn({"action": "shell", "resource": "specmaker sign *", "effect": "deny"}, json.loads(self.at(OPENCODE_AT).read_text())["permissions"])
        self.assertIn('prefix_rule(pattern=["specmaker", "approvers", "add"], decision="forbidden"', self.at(CODEX_AT).read_text())
        self.assertIn('"command(specmaker sign)"', out)                      # Antigravity: only printed
        self.assertIn("What each tool and its sandbox need from you", out)
        self.assertIn("start `claude` once in this folder and accept that you trust it", out)
        self.assertIn("- Version line: 1.1\n- Tools: claude, opencode, codex, antigravity\n", self.at("specmaker/project.md").read_text())
        before = self.files()
        self.assertNotIn("[y/N]", self.run_("init", say="y\n"))               # the recorded tools, and nothing to change
        self.assertEqual(self.files(), before)

    def test_a_settings_file_changes_only_after_a_yes(self) -> None:
        mine = '{\n    "model": "x",\n    "permissions": {"allow": ["Bash(ls)"], "deny": []}\n}\n'
        self.p.write(CLAUDE_AT, mine)
        out = self.run_("init", "--tools", "claude")                          # nobody answers
        self.assertIn('+            "Bash(specmaker sign *)"', out)
        self.assertEqual(self.at(CLAUDE_AT).read_text(), mine)
        self.assertTrue(self.at(SKILL_AT).is_file())
        self.run_("init", say="y\n")
        data = json.loads(self.at(CLAUDE_AT).read_text())
        self.assertEqual((data["model"], data["permissions"]["allow"][0]), ("x", "Bash(ls)"))
        self.assertIn('\n    "model"', self.at(CLAUDE_AT).read_text())        # with the indentation it had

    def test_settings_that_no_program_can_change_are_printed(self) -> None:
        for name, text in ((CLAUDE_AT, "{ // mine\n}"), (OPENCODE_AT, '{"permissions": {"bash": "ask"}}'), ("opencode.jsonc", "{}")):
            with self.subTest(name):
                self.p.write(name, text)
                out = self.run_("init", "--tools", "claude" if "claude" in name else "opencode", say="y\ny\n")
                self.assertIn("by hand", out)
                self.assertIn("specmaker sign *", out)
                self.assertEqual(self.at(name).read_text(), text)
                self.at(name).unlink()

    def test_without_tools_only_the_workspace(self) -> None:
        self.assertIn("no tool is set up", self.run_("init"))
        self.assertEqual({f.split("/")[0] for f in self.files()}, {"specmaker", "docs", "zensical.toml"})
        self.assertIn("emacs is unknown", self.run_("init", "--tools", "emacs", ok=False))

    def site(self) -> dict:
        return tomllib.loads(self.at("zensical.toml").read_text())["project"]

    def test_the_website_shows_the_design_and_the_rest_is_the_persons(self) -> None:
        self.assertIn("uvx zensical@", self.run_("init"))
        self.assertEqual((self.site()["docs_dir"], self.site()["site_name"], self.site()["theme"]["font"]), ("docs", self.p.tmp.name, False))
        self.assertEqual(self.site()["nav"], [{"Home": "index.md"}, {"Design": ["design/index.md"]}])
        self.assertIn("No component is designed yet.", self.at("docs/index.md").read_text())
        before = self.files()
        self.assertNotIn("zensical", self.run_("init"))
        self.assertEqual(self.files(), before)
        odd = self.at("a{nav}\"b")
        odd.mkdir()
        text = next(e.new for e in plan_site(Workspace(odd / "specmaker")).edits if e.path.name == "zensical.toml")
        self.assertEqual(tomllib.loads(text)["project"]["site_name"], "a{nav}\"b")

    def test_a_website_that_is_there_gets_the_design_after_a_yes(self) -> None:
        self.p.write("docs/index.md", "# Ours\n\nWelcome.\n")
        mine = '[project]\nsite_name = "Ours"\nnav = [\n  { "Home" = "index.md" },\n  { "Help" = "help.md" }\n]\n\n[project.theme]\nfont = false\n'
        self.p.write("zensical.toml", mine)
        out = self.run_("init")                                                 # nobody answers
        self.assertIn("not changed: docs/index.md", out)
        self.assertEqual(self.at("zensical.toml").read_text(), mine)
        self.run_("init", say="y\ny\n")
        self.assertRegex(self.at("docs/index.md").read_text(), r"(?s)^# Ours\n\nWelcome\.\n\n<!-- specmaker:start -->.*<!-- specmaker:end -->\n$")
        self.assertEqual(self.site()["nav"], [{"Home": "index.md"}, {"Help": "help.md"}, {"Design": ["design/index.md"]}])
        self.assertEqual(self.site()["theme"], {"font": False})
        for nav in ('["index.md"]', '[]', '[\n  "index.md" # first\n]'):        # the person's comments and layout stay
            with self.subTest(nav):
                self.p.write("zensical.toml", f"[project] # ours\nnav = {nav} # all\n")
                self.run_("init", say="y\n")
                self.assertEqual(self.site()["nav"], [*(["index.md"] if "index" in nav else []), {"Design": ["design/index.md"]}])
                self.assertEqual([x in self.at("zensical.toml").read_text() for x in ("# ours", "# all", "# first")], [True, True, "first" in nav])

    def test_a_website_that_no_program_can_extend(self) -> None:
        for text in ("mine = 1\n", '[project]\nsite_name = "x"\n', '[project]\ndocs_dir = "pages"\nnav = ["index.md"]\n'):
            with self.subTest(text):
                self.p.write("zensical.toml", text)
                self.assertIn('give it `docs_dir = "docs"` and these lines', self.run_("init"))
                self.assertEqual(self.at("zensical.toml").read_text(), text)
        self.at("zensical.toml").unlink()
        self.at("zensical.toml").mkdir()
        self.assertIn("zensical.toml is no file", self.run_("init"))

    def test_claude_md_gets_the_block_when_it_is_there(self) -> None:
        self.p.write("CLAUDE.md", "# Mine\n")
        self.run_("init", "--tools", "claude", say="y\n")
        self.assertRegex(self.at("CLAUDE.md").read_text(), r"(?s)^# Mine\n\n<!-- specmaker:start -->.*<!-- specmaker:end -->\n$")

    def test_a_0_x_workspace_is_left_alone(self) -> None:
        for name, text in (("specmaker/specs/auth/spec.md", "x"), ("specmaker/project.md", "# Project\n"),
                           ("specmaker/changes/a/change.json", '{"id": "a"}')):
            with self.subTest(name):
                self.p.write(name, text)
                before = self.files()
                for args in (("init", "--tools", ALL), ("update",)):
                    self.assertIn("docs/from-0.5.md", self.run_(*args, say="y\ny\ny\n", ok=False))
                self.assertEqual(self.files(), before)
                shutil.rmtree(self.at("specmaker"))

    def test_old_copies_are_listed(self) -> None:
        for f in (self.at(".agents/skills/specmaker-scrum/SKILL.md"), self.home / ".claude/plugins/cache/ayuna/specmaker/0.5.0/skills/specmaker/SKILL.md"):
            f.parent.mkdir(parents=True)
            f.write_text("---\nname: x\n---\n")
        out = self.run_("init", "--tools", "opencode", say="y\n")
        self.assertRegex(out, r"\.agents/skills: specmaker-scrum\n")
        self.assertIn("cache/ayuna/specmaker/0.5.0/skills: specmaker", out)
        self.assertIn("an old copy", self.run_("doctor", ok=False))

    def test_nothing_is_written_through_a_link_that_leaves_the_project(self) -> None:
        out_there = Path(tempfile.mkdtemp(prefix="specmaker-elsewhere-"))
        self.addCleanup(shutil.rmtree, out_there)
        self.at(".agents").symlink_to(out_there)
        self.assertIn("leads out of the project", self.run_("init", "--tools", "opencode", say="y\n"))
        self.assertEqual(list(out_there.iterdir()), [])


    def test_a_file_that_cant_be_changed_is_named_and_the_rest_is_done(self) -> None:
        def text(f: Path) -> None:
            f.write_bytes(b"\xff\xfe")

        def locked(f: Path) -> None:
            f.write_text("mine\n")
            f.chmod(0o444)

        for name in ("AGENTS.md", CLAUDE_AT, SKILL_AT):
            for make, why in ((text, "is not UTF-8 text"), (Path.mkdir, "is no file"), (locked, "can't be written"), (lambda f: f.symlink_to("gone/x"), "is a link to nothing")):
                with self.subTest(name=name, why=why):
                    shutil.rmtree(self.p.tmp / "specmaker", ignore_errors=True)
                    self.at(name).parent.mkdir(parents=True, exist_ok=True)
                    make(self.at(name))
                    self.assertIn(f"{name} {why}", self.run_("init", "--tools", "claude", say="y\ny\n"))
                    self.assertIn("- Tools: claude", self.at("specmaker/project.md").read_text())
                    self.assertIn(f"{name} {why}", self.run_("update", say="y\ny\n"))
                    self.assertIn(f"{name} {why}", self.run_("doctor", ok=False))
                    if why != "is a link to nothing" and why != "is no file":
                        self.assertIn(f"{name} {why}", self.run_("uninstall", say="y\ny\n"))
                    shutil.rmtree(self.at(name)) if self.at(name).is_dir() else self.at(name).unlink()

    def test_links_in_a_circle_and_closed_folders(self) -> None:
        self.at("AGENTS.md").symlink_to("AGENTS.md")
        self.at("CLAUDE.md").write_text("mine\n")
        self.at(".claude").mkdir()
        self.at(".claude").chmod(0)
        self.addCleanup(self.at(".claude").chmod, 0o755)
        for args, ok in ((("init", "--tools", ALL), True), (("update",), True), (("doctor",), False), (("uninstall",), True)):
            out = self.run_(*args, say="y\ny\n", ok=ok)
            self.assertIn("AGENTS.md can't be reached", out, args)
            self.assertNotIn("Traceback", out)
        self.assertIn(CLAUDE_AT, self.run_("init", say="y\n"))

    def test_nothing_that_is_closed_or_loops_ends_in_a_traceback(self) -> None:
        def close(f: Path) -> None:
            f.chmod(0)

        def loop(f: Path) -> None:
            shutil.rmtree(f) if f.is_dir() and not f.is_symlink() else f.unlink(missing_ok=True)
            f.symlink_to(f.name)

        places = (".agents", ".agents/skills", ".claude/skills", LINK_AT, ".codex", "docs/design", "docs/design/index.md", "specmaker", "specmaker/project.md",
                  "specmaker/changes", "specmaker/archive", "specmaker/.gitattributes")
        for copied in (False, True):
            for name in places:
                for spoil in (close, loop):
                    with self.subTest(name=name, spoil=spoil.__name__, copied=copied):
                        self.p.cleanup()
                        self.p.tmp.mkdir()
                        self.p.sh("git init -q")
                        (self.home / ".codex").mkdir(parents=True)
                        self.run_("init", "--tools", ALL, say="y\n")
                        if copied:                                               # where the system refuses links
                            self.at(LINK_AT).unlink()
                            shutil.copytree(self.at(".agents/skills/specmaker"), self.at(LINK_AT))
                        f, at_home = self.at(name), self.home / ".codex"
                        if os.path.islink(f) and spoil is close:
                            continue
                        try:
                            spoil(f)
                            at_home.chmod(0)
                            for args in (("init",), ("update",), ("doctor",), ("status",), ("next",), ("audit",), ("uninstall",)):
                                r = forked.run(list(args), self.p.tmp, self.env, "y\ny\ny\n")
                                self.assertNotIn("Traceback", r.stdout + r.stderr, args)
                                if args == ("uninstall",) and not name.startswith("specmaker"):
                                    self.assertFalse(self.at("AGENTS.md").exists())                  # the rest is done
                        finally:
                            at_home.chmod(0o755)
                            if os.path.lexists(f) and not os.path.islink(f):
                                f.chmod(0o755)

    def test_a_link_in_the_way_of_a_new_workspace(self) -> None:
        self.at("specmaker").mkdir()
        self.at("specmaker/.gitattributes").symlink_to(".gitattributes")
        before = self.files()
        self.assertIn(".gitattributes can't be reached", self.run_("init", ok=False))
        self.assertEqual(self.files(), before)

    def test_a_link_that_someone_moved_is_asked_for(self) -> None:
        self.run_("init", "--tools", "claude", say="y\n")
        self.at("cfg/x").mkdir(parents=True)
        self.at(".claude").rename(self.at("cfg/x/claude"))
        self.at(".claude").symlink_to("cfg/x/claude")
        self.assertIn(f"{LINK_AT} was edited here", self.run_("uninstall", say="y\ny\n"))
        self.assertFalse(os.path.lexists(self.at(LINK_AT)))

    def test_the_workspace_needs_folders(self) -> None:
        for name in ("docs", "specmaker"):
            self.at(name).write_text("x\n")
            before = self.files()
            self.assertIn(f"because {name} is no folder", self.run_("init", "--tools", "claude", say="y\n", ok=False))
            self.assertEqual(self.files(), before)
            self.at(name).unlink()

    def test_the_link_leads_to_the_skill_from_wherever_it_stands(self) -> None:
        for where, to in ((".claude/skills", "skills"), (".claude", "conf/tools/claude")):
            with self.subTest(where):
                self.at(to).mkdir(parents=True)
                self.at(where).parent.mkdir(exist_ok=True)
                self.at(where).symlink_to(self.at(to))
                self.run_("init", "--tools", "claude", say="y\n")
                self.assertEqual((self.at(LINK_AT) / "SKILL.md").read_bytes(), SKILL.read_bytes())
                self.assertIn("up to date", self.run_("update"))
                self.at(LINK_AT).unlink()
                self.at(LINK_AT).symlink_to("../../nowhere")
                self.assertIn(LINK_AT, self.run_("doctor", ok=False))
                self.run_("update", say="y\n")
                self.assertTrue((self.at(LINK_AT) / "SKILL.md").is_file())
                self.run_("uninstall", say="y\n")
                self.assertFalse(os.path.lexists(self.at(LINK_AT)))
                self.assertTrue(self.at(where).is_symlink())
                self.at(where).unlink()
                shutil.rmtree(self.at(".claude"), ignore_errors=True)

    def test_a_folder_that_is_a_file(self) -> None:
        self.at(".claude").write_text("x\n")
        out = self.run_("init", "--tools", "claude", say="y\n")
        self.assertIn(f"{LINK_AT} can't be made, because .claude is no folder", out)
        self.assertIn(f"{CLAUDE_AT} can't be there", out)

    def test_a_prepared_project_file(self) -> None:
        for text in ("# Project\n\n## Stack\n\n- x: y\n", "# P\n\n## Specmaker\n\nText.\n", "# P\n\n## Specmaker", "# P\n\n## Specmaker\n\n- Tools: codex\n\n## Next\n",
                     "# P\n\n<!--\n## Specmaker\n-->\n"):
            with self.subTest(text=text):
                once = record(text, ["claude"])
                self.assertIn("## Specmaker\n\n- ", once)
                self.assertEqual((once.count("- Version line: 1.1\n"), once.count("- Tools: claude\n")), (1, 1))
                self.assertEqual(record(once, ["claude"]), once)
                self.assertNotIn("\n\n\n", once)


class Update(Case):
    def setUp(self) -> None:
        super().setUp()
        self.run_("init", "--tools", ALL, say="y\n")

    def test_twice_changes_nothing(self) -> None:
        before = self.files()
        self.assertIn("up to date", self.run_("update", say="y\ny\ny\n"))
        self.assertEqual(self.files(), before)

    def test_what_is_missing_comes_back_and_what_was_edited_is_kept_unless_agreed(self) -> None:
        self.at(CODEX_AT).unlink()
        self.at(SKILL_AT).write_text("mine\n")
        out = self.run_("update", say="y\n")                                  # yes to the first, no answer to the second
        self.assertTrue(self.at(CODEX_AT).is_file())
        self.assertIn("-mine", out.replace("    ", ""))
        self.assertIn(f"kept as it is: {SKILL_AT}", out)
        self.assertEqual(self.at(SKILL_AT).read_text(), "mine\n")
        self.assertIn("pull request of their own", out)
        self.run_("update", say="y\n")
        self.assertEqual(self.at(SKILL_AT).read_bytes(), SKILL.read_bytes())

    def test_a_rule_that_someone_loosened_is_shown(self) -> None:
        f = self.at(CLAUDE_AT)
        data = json.loads(f.read_text())
        data["permissions"]["deny"].remove("Bash(specmaker sign *)")
        data["permissions"]["allow"].append("Bash(specmaker sign *)")
        f.write_text(json.dumps(data, indent=2) + "\n")
        self.assertIn('-      "Bash(specmaker sign *)"', self.run_("update", say="y\n"))
        self.assertIn("Bash(specmaker sign *)", json.loads(f.read_text())["permissions"]["deny"])

    def test_the_rule_for_sign_follows_the_mode(self) -> None:
        set_gate_mode(self.p, "unsigned")
        self.run_("update", say="y\ny\ny\ny\n")
        self.assertIn("Bash(specmaker sign *)", json.loads(self.at(CLAUDE_AT).read_text())["permissions"]["ask"])
        self.assertIn('prefix_rule(pattern=["specmaker", "sign"], decision="prompt")', self.at(CODEX_AT).read_text())

    def test_it_never_touches_the_record(self) -> None:
        self.p.write("specmaker/changes/x/notes.md", "x")
        before = {k: v for k, v in self.files().items() if k.startswith(("specmaker/", "docs/"))}
        self.at("AGENTS.md").unlink()
        self.run_("update", say="y\n")
        self.assertEqual({k: v for k, v in self.files().items() if k.startswith(("specmaker/", "docs/"))}, before)


    def test_a_line_that_cant_be_written(self) -> None:
        f = self.at("specmaker/project.md")
        f.write_text(f.read_text().replace("- Version line: 1.1\n", ""))
        f.chmod(0o444)
        self.assertIn("project.md can't be written", self.run_("update", say="y\n"))

    def test_a_linked_project_file_stays_a_link(self) -> None:
        f = self.at("specmaker/project.md")
        text = f.read_text().replace("- Version line: 1.1\n", "")
        f.unlink()
        self.at("shared.md").write_bytes(text.replace("\n", "\r\n").encode() + b"x\n")
        f.symlink_to("../shared.md")
        self.assertIn("line endings: CRLF and LF -> CRLF", self.run_("init", say="y\n"))
        self.assertTrue(f.is_symlink())
        self.assertIn(b"- Version line: 1.1\r\n", self.at("shared.md").read_bytes())


class Uninstall(Case):
    def test_a_folder_that_keeps_its_files(self) -> None:
        for name in (".agents/skills/specmaker", ".claude/skills", ".claude", ".codex/rules"):
            with self.subTest(name):
                self.run_("init", "--tools", ALL, say="y\n")
                self.at(name).chmod(0o555)
                try:
                    out = self.run_("uninstall", say="y\n")
                finally:
                    self.at(name).chmod(0o755)
                self.assertIn("can't be removed", out)
                self.assertFalse(self.at("AGENTS.md").exists())                  # the rest is done
                self.run_("uninstall", say="y\n")
                self.assertEqual([f for f in self.files() if not f.startswith(RECORD)], [])

    def test_it_takes_out_exactly_what_init_wrote(self) -> None:
        self.p.write("AGENTS.md", "# Ours\n\nText.\n")
        self.p.write(CLAUDE_AT, '{\n  "permissions": {\n    "allow": [\n      "Bash(ls)"\n    ]\n  }\n}\n')
        self.p.write(OPENCODE_AT, '{\n  "theme": "x"\n}\n')
        self.p.write(".agents/skills/other/SKILL.md", "other\n")
        self.p.write("zensical.toml", "[project]\nnav = [\n  { \"Home\" = \"index.md\" }\n]\n")
        mine = self.files()
        self.run_("init", "--tools", ALL, say="y\n")
        out = self.run_("uninstall", say="y\n")
        self.assertEqual({k: v for k, v in self.files().items() if not k.startswith(("specmaker/", "docs/"))}, mine)
        self.assertIn("uv tool uninstall ayuna-specmaker", out)
        self.assertIn("git rm -r specmaker docs/design", out)
        self.assertTrue(self.at("specmaker/project.md").is_file())
        self.assertIn("no skill, block or rule", self.run_("uninstall"))

    def test_every_byte_of_the_users_text_stays(self) -> None:
        texts = {"AGENTS.md": (b"# Ours\r\n\r\nText  \r\n", b"Text  \n\n\n", b"# Mixed\r\nlines\nhere\r\n", b"\n\nx\n", b"\n \n"),
                 CLAUDE_AT: (b'{\r\n  "model": "x"\r\n}\r\n',)}
        for name, all_ in texts.items():
            for mine in all_:
                with self.subTest(name=name, mine=mine):
                    self.at(name).parent.mkdir(exist_ok=True)
                    self.at(name).write_bytes(mine)
                    self.run_("init", "--tools", "claude", say="y\n")
                    new = self.at(name).read_bytes()
                    self.assertTrue(new != mine and (name != "AGENTS.md" or new.startswith(mine)))
                    if b"\r\n" in mine and mine.count(b"\n") == mine.count(b"\r\n"):
                        self.assertEqual(new.count(b"\n"), new.count(b"\r\n"))
                    self.assertNotIn("[y/N]", self.run_("init"))
                    self.run_("uninstall", say="y\n")
                    self.assertEqual(self.at(name).read_bytes(), mine)

    def test_links_of_the_user(self) -> None:
        """The whole skills folder of Claude Code, the common folder, or the instruction file may be a link."""
        self.at(".claude").mkdir()
        self.at(".agents/skills").mkdir(parents=True)
        self.at(".agents/skills/mine.md").write_text("x\n")
        self.at(".claude/skills").symlink_to("../.agents/skills")
        self.at("CLAUDE.md").write_text("")
        self.at("AGENTS.md").symlink_to("CLAUDE.md")
        before = self.files()
        self.run_("init", "--tools", ALL, say="y\n")
        self.assertTrue(self.at(LINK_AT).is_dir())
        self.assertIn("specmaker next", self.at("CLAUDE.md").read_text())
        self.assertIn("up to date", self.run_("update"))
        self.run_("uninstall", say="y\n")
        self.assertEqual({k: v for k, v in self.files().items() if not k.startswith(RECORD)}, before)

    def test_a_folder_that_is_a_link_stays(self) -> None:
        self.at("tools").mkdir()
        self.at(".agents").symlink_to("tools", target_is_directory=True)
        self.run_("init", "--tools", "opencode", say="y\n")
        self.run_("uninstall", say="y\n")
        self.assertTrue(self.at(".agents").is_symlink())
        self.assertEqual(list(self.at("tools").iterdir()), [])

    def test_a_copy_outside_the_project_is_left_alone(self) -> None:
        out_there = Path(tempfile.mkdtemp(prefix="specmaker-elsewhere-"))
        self.addCleanup(shutil.rmtree, out_there)
        (out_there / "skills/specmaker").mkdir(parents=True)
        shutil.copy(SKILL, out_there / "skills/specmaker/SKILL.md")
        self.run_("init", "--tools", "opencode", say="y\n")
        self.at(".claude").symlink_to(out_there)
        self.assertIn("leads out of the project", self.run_("uninstall", say="y\ny\n"))
        self.assertTrue((out_there / "skills/specmaker/SKILL.md").is_file())

    def test_new_files_go_and_edited_ones_need_a_yes(self) -> None:
        self.run_("init", "--tools", ALL, say="y\n")
        self.at(SKILL_AT).write_text("mine\n")
        self.run_("uninstall", say="y\n")
        self.assertEqual([f for f in self.files() if not f.startswith(RECORD)], [SKILL_AT])

    def test_no_answer_removes_nothing(self) -> None:
        self.run_("init", "--tools", ALL, say="y\n")
        before = self.files()
        self.run_("uninstall")
        self.assertEqual(self.files(), before)

    def test_audit_still_works_and_names_the_missing_skill(self) -> None:
        start(self.p)
        self.p.run("init", "--tools", "opencode", say="y\n")
        self.p.run("uninstall", say="y\n")
        commit(self.p)
        self.assertRegex(self.p.run("audit", "--allow-unsigned").stdout, re.escape(SKILL_AT) + ": is missing")


class Line(Case):
    def setUp(self) -> None:
        super().setUp()
        start(self.p)

    def recorded(self, line: str) -> None:
        f = self.at("specmaker/project.md")
        text = re.sub(r"(?m)^- Version line:.*\n", f"- Version line: {line}\n" if line else "", record(f.read_text(), ["opencode"]))
        f.write_text(text)

    def test_only_a_few_commands_work_on_another_line(self) -> None:
        self.p.run("new", "a-change")
        self.recorded("1.7")
        for args in (("next",), ("new", "b"), ("set", "a-change", "title", "x"), ("status",), ("audit",), ("init",), ("update",)):
            r = self.p.run(*args, ok=False)
            self.assertIn('uv tool install "ayuna-specmaker==1.7.*"', r.stdout + r.stderr, args)
        self.p.run("guide", "record")
        out = self.p.run("doctor", ok=None).stdout
        self.assertRegex(out, r"FAIL +version line")
        self.assertNotIn("specmaker update", out)                               # it would refuse
        self.p.run("uninstall")

    def test_a_missing_line_is_added_by_update(self) -> None:
        self.recorded("")
        self.assertIn("specmaker update", self.p.run("new", "b", ok=False).stderr)
        self.p.run("status")
        self.p.run("update")
        self.assertNotIn("Version line", self.at("specmaker/project.md").read_text())        # nobody agreed
        self.p.run("update", say="y\ny\n")
        self.p.run("new", "b")

    def test_a_pull_request_on_another_line_fails(self) -> None:
        self.recorded("")
        commit(self.p)
        self.p.sh("git branch -f base HEAD")
        self.assertIn("project.md: project.md records no version line", self.p.run("audit", "--base", "base", ok=False).stdout)
        self.p.run("audit", "--allow-unsigned")

    def test_moving_to_a_new_line(self) -> None:
        """Of two lines with the same layout of the design: the next one is called 1.2 for the test."""
        self.recorded("1.1")
        self.p.run("update", say="y\ny\n")
        code = ("import sys; from ayuna_specmaker.setup import line; import ayuna_specmaker.cli.update as s; line.LINE = s.LINE = '1.2'; "
                "from ayuna_specmaker.cli.main import main; sys.exit(main(sys.argv[1:]))")

        def newer(*args: str, say: str = "") -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, "-c", code, *args], cwd=self.p.tmp, input=say, capture_output=True, text=True, check=False)

        self.p.run("new", "a-change")
        self.p.run("cr", "add", "a-change", "--title", "t", "--by", "PM")
        r = newer("update", say="y\n")
        self.assertIn("CR-001 is open", r.stderr)
        self.assertIn("Or a person moves the project", newer("new", "b").stderr)
        self.assertEqual(newer("status").returncode, 0)                                   # a newer program may read
        shutil.rmtree(self.p.change("a-change"))
        self.p.record("a-change").unlink()
        self.at(SKILL_AT).write_text("the skill of the old line\n")
        self.at(SKILL_AT).chmod(0o444)
        r = newer("update", say="y\ny\n")                                                   # all of it can move, or nobody is asked
        self.assertEqual((r.returncode, "these can't" in r.stderr, "[y/N]" in r.stdout), (2, True, False))
        self.assertIn("- Version line: 1.1", self.at("specmaker/project.md").read_text())
        self.at(SKILL_AT).chmod(0o644)
        before = self.files()
        self.assertIn("nothing was changed", newer("update", say="n\n").stdout)            # both or nothing
        self.assertEqual(self.files(), before)
        self.assertEqual(newer("update", say="y\n").returncode, 0)
        self.assertIn("- Version line: 1.2", self.at("specmaker/project.md").read_text())
        self.assertEqual(self.at(SKILL_AT).read_bytes(), SKILL.read_bytes())                 # one answer for all


class Rules(unittest.TestCase):
    def test_every_command_has_a_rule_by_name(self) -> None:
        commands = set(next(a for a in build()._actions if a.dest == "cmd").choices)
        named = {c.split()[0] for c in (*rules.DENY, *rules.ASK, *rules.ALLOW)}
        self.assertEqual(named, commands)
        self.assertEqual(len(commands), 28)
        self.assertEqual({*rules.DENY}, {"sign", "approvers add", "init", "update", "uninstall"})
        self.assertNotIn("approvers", rules.ALLOW)

    def test_no_option_can_stand_before_a_command(self) -> None:
        for args in (["--root", "x", "sign", "a"], ["--root=x", "sign", "a"], ["approvers", "--file", "x", "add"], ["ask", "--reason", "x", "a", "design"]):
            r = subprocess.run([SPECMAKER, *args], capture_output=True, text=True, check=False)
            self.assertEqual(r.returncode, 2, args)

        for args in (["--", "sign", "a"], ["approvers", "--", "add"], ["--", "init"], ["ask", "a", "--", "design"]):
            r = subprocess.run([SPECMAKER, *args], capture_output=True, text=True, check=False)
            self.assertEqual((r.returncode, "leave out `--`" in r.stderr), (2, True), args)

    def test_out_replaces_nothing_but_an_earlier_report(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        start(p)
        p.run("new", "a-change")
        for out in ("approvals/001-design.json", str(p.tmp / "docs/design/new.md"), str(p.tmp / ".codex/rules/specmaker.rules"), str(p.tmp / ".GIT/x"),
                    str(p.tmp / "specmaker/project.md"), "change.json", "."):
            p.run("trace", "a-change", "--out", out, ok=False)
        self.assertIn("replaces only an earlier report", p.run("audit", "--allow-unsigned", "--out", "specmaker/project.md", ok=False).stderr)
        self.assertEqual(p.sh("git status --porcelain docs specmaker/project.md .codex .agents").strip(), "?? docs/design/decisions/")
        p.write("notes.md", "# Impact of tax rules\n")
        p.write("empty.py", "")
        for out in ("notes.md", "empty.py", "notes.md/x", "specmaker/changes/a-change/approvals"):
            r = p.run("trace", "--out", str(p.tmp / out), ok=False)
            self.assertIn("--out", r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        (p.tmp / "loop").symlink_to("loop")
        self.assertIn("can't be reached", p.run("trace", "--out", str(p.tmp / "loop"), ok=False).stderr)
        for args in (("trace", "a-change"), ("impact", "a-change"), ("trace",), ("audit", "--allow-unsigned"), ("audit", "--allow-unsigned", "--json")):
            for _ in range(2):
                p.run(*args, "--out", str(p.tmp / "build/report"), ok=None)
            self.assertTrue((p.tmp / "build/report").read_text(), args)

    def test_out_writes_only_inside_the_project(self) -> None:
        p = Project()
        self.addCleanup(p.cleanup)
        start(p)
        p.run("new", "a-change")
        for args in (("trace",), ("trace", "a-change"), ("impact", "a-change"), ("audit", "--allow-unsigned")):
            for out in ("../../../../../out.md", "/tmp/specmaker-out.md", str(p.tmp / ".git/config")):
                self.assertIn("only inside the project", p.run(*args, "--out", out, ok=False).stderr, args)


class Package(unittest.TestCase):
    def test_versions_and_libraries(self) -> None:
        project = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]
        self.assertEqual(VERSION, project["version"])
        # an installed command ignores uv.lock, so the package itself names the exact version of every library
        lock = {p["name"]: p for p in tomllib.loads((REPO / "uv.lock").read_text())["package"]}
        need, todo = set(), [d["name"] for d in lock["ayuna-specmaker"]["dependencies"]]
        while todo:
            name = todo.pop()
            if name not in need:
                need.add(name)
                todo += [d["name"] for d in lock[name].get("dependencies", [])]
        self.assertEqual(sorted(project["dependencies"]), sorted(f"{n}=={lock[n]['version']}" for n in need))

    def test_the_skill(self) -> None:
        head = SKILL.read_text()[4:].split("\n---\n", 1)[0]
        self.assertRegex(head, r"(?m)^name: specmaker$")
        said = re.search(r"(?ms)^description: >-\n(.*?)^\S", head + "\nX")
        self.assertLessEqual(len(" ".join(said[1].split())), 1024)
        self.assertEqual([f for f in REPO.rglob("SKILL.md") if not {".git", ".venv", "examples"} & {*f.parts}], [SKILL])      # one skill


class Doctor(Case):
    def test_installation_and_workspace(self) -> None:
        out = self.run_("doctor")
        self.assertIn("no specmaker/project.md here", out)
        self.assertIn("`uvx specmaker` would run another project", out)
        self.run_("init", "--tools", "claude", say="y\n")
        out = self.run_("doctor", ok=False)                                  # signed mode, and no approver registered
        self.assertIn("no approver is registered", out)
        self.assertIn("up to date for Claude Code", out)
        self.assertIn("placeholder test command", out)
        self.assertIn("reviewers may inherit AGENTS.md", out)
        self.at(SKILL_AT).write_text("mine\n")
        self.at(CLAUDE_AT).unlink()
        rows = json.loads(self.run_("doctor", "--json", ok=False))
        said = [x["message"] for x in rows if x["area"] == "tools"]
        self.assertTrue(any(SKILL_AT in x and "differs" in x for x in said) and any(CLAUDE_AT in x and "is missing" in x for x in said), said)

    def test_isolation_probe(self) -> None:
        def begin() -> str:
            out = self.run_("doctor", "--isolation", "start")
            canary = re.search(r"canary: (SMK-[0-9a-f]{16})", out)[1]
            self.assertNotIn(canary, out.split("Dispatch one fresh subagent", 1)[1])   # the prompt never carries it
            return canary

        answer = self.at(".isolation-probe.md")
        self.assertIn("no probe started", self.run_("doctor", "--isolation", "check", ok=False))
        canary = begin()
        self.assertNotIn(canary, "".join(f.read_text() for f in (self.home / ".cache").rglob("*.json")))      # only its hash is stored
        answer.write_text(f"I can see the conversation. Tokens: {canary}\n")
        self.assertIn("isolation: NONE", self.run_("doctor", "--isolation", "check", ok=False))
        self.assertFalse(answer.exists())
        begin()
        answer.write_text("AGENTS.md: first line '<!-- specmaker:start -->'. no tokens\n")
        self.assertIn("isolation: partial", self.run_("doctor", "--isolation", "check"))
        begin()
        answer.write_text("Nothing visible. no tokens\n")
        self.assertIn("isolation: full", self.run_("doctor", "--isolation", "check"))
        self.assertIn("last probe", self.run_("doctor"))
        begin()
        mine = self.at("notes.md")
        mine.write_text("no tokens\n")
        self.run_("doctor", "--isolation", "check", "--report", str(mine))
        self.assertTrue(mine.is_file())


if __name__ == "__main__":
    unittest.main()
