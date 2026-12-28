"""Installing: the installer, skill files, plugin manifests, harness packaging and doctor.

Run: uv run pytest   (or: uv run pytest tests/<module>.py)
"""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # `support` imports under any runner
from support import (
    REPO,
    SPECMAKER,
)

from ayuna_specmaker.util import VERSION


class Installer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-install-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sh(self, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
        r = subprocess.run(["bash", str(REPO / "install.sh"), *args], cwd=self.tmp, capture_output=True, text=True, check=False)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r

    def test_install_variants(self) -> None:
        self.sh("--agent", "opencode")
        names = sorted(p.name for p in (self.tmp / ".opencode/skills").iterdir())
        self.assertEqual(len(names), 7)
        self.sh("--agent", "opencode", ok=False)  # exists, no --force
        self.sh("--agent", "opencode", "--force", "--explicit-only")
        md = (self.tmp / ".opencode/skills/specmaker-sprint/SKILL.md").read_text()
        self.assertIn("disable-model-invocation: true", md)
        self.assertIn("opencode/autoinvoke: false", md)
        self.assertTrue(md.startswith("---\nname: specmaker-sprint\n"))
        self.sh("--agent", "claude", "--link")
        self.assertTrue((self.tmp / ".claude/skills/specmaker").is_symlink())
        self.sh("--link", "--explicit-only", ok=False)
        self.sh("--agent", "claude", "--uninstall")
        self.assertFalse((self.tmp / ".claude/skills/specmaker").exists())
        # an uninstall removes only the seven specmaker folders, never another skill that shares the folder
        self.sh("--agent", "claude")
        other = self.tmp / ".claude/skills/other-skill"
        other.mkdir()
        (other / "SKILL.md").write_text("---\nname: other-skill\n---\n")
        self.sh("--agent", "claude", "--uninstall")
        self.assertTrue((other / "SKILL.md").is_file())
        self.assertFalse((self.tmp / ".claude/skills/specmaker").exists())
        # a --link install keeps working across a pull that removes a skill: the stale link is cleaned up
        self.sh("--agent", "claude", "--link")
        gone = self.tmp / ".claude/skills/gone-skill"
        gone.symlink_to(REPO / "skills/gone-skill")                          # points into the repo, target is gone
        elsewhere = self.tmp / ".claude/skills/mine"
        elsewhere.symlink_to(self.tmp / "nowhere")                           # dangling, but not ours
        self.sh("--agent", "claude", "--uninstall")
        self.assertFalse(gone.is_symlink())
        self.assertTrue(elsewhere.is_symlink())


class SkillFiles(unittest.TestCase):
    """Frontmatter and cross-references of every SKILL.md."""

    def test_frontmatter_and_links(self) -> None:
        import re
        for d in sorted((REPO / "skills").iterdir()):
            md = (d / "SKILL.md").read_text()
            self.assertTrue(md.startswith("---\n"), d.name)
            head = md[4:].split("\n---\n", 1)[0]
            self.assertRegex(head, rf"(?m)^name: {re.escape(d.name)}$")
            self.assertRegex(d.name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
            desc = re.search(r"(?ms)^description: >-\n(.*?)^\S", head + "\nX")
            self.assertTrue(desc and 50 < len(" ".join(desc.group(1).split())) <= 1024, d.name)
            self.assertLess(len(md.encode()), 16_000, f"{d.name} SKILL.md too long")
            for link in re.findall(r"\]\(((?:references|assets)/[^)#]+)", md):
                self.assertTrue((d / link).exists(), f"{d.name}: broken link {link}")
            for rel in re.findall(r"`(assets/templates/[\w.-]+)`", md):
                self.assertTrue((d / rel).exists(), f"{d.name}: missing {rel}")


class Packaging(unittest.TestCase):
    """Claude Code plugin/marketplace manifests and skills-CLI discovery rules."""

    def test_manifests(self) -> None:
        plugin = json.loads((REPO / ".claude-plugin/plugin.json").read_text())
        market = json.loads((REPO / ".claude-plugin/marketplace.json").read_text())
        self.assertEqual(plugin["name"], "specmaker")
        self.assertEqual(plugin["license"], "MIT")
        self.assertTrue(market["owner"]["name"])
        entry = market["plugins"][0]
        self.assertEqual((entry["name"], entry["source"]), ("specmaker", "./"))
        versions = {plugin["version"]}
        for d in (REPO / "skills").iterdir():
            head = (d / "SKILL.md").read_text().split("\n---\n", 1)[0]
            m = __import__("re").search(r'version: "([^"]+)"', head)
            versions.add(m.group(1))
        self.assertEqual(len(versions), 1, f"versions differ: {versions}")

    def test_python_package(self) -> None:
        import tomllib
        project = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]
        plugin = json.loads((REPO / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(VERSION, plugin["version"])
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

    def test_skills_cli_layout(self) -> None:
        # the skills CLI names installed folders after frontmatter `name`; they must equal the source folders
        import re
        names = []
        for d in sorted((REPO / "skills").iterdir()):
            head = (d / "SKILL.md").read_text().split("\n---\n", 1)[0]
            names.append(re.search(r"(?m)^name: (.+)$", head).group(1).strip())
            self.assertEqual(names[-1], d.name)
        self.assertIn("specmaker", names)
        self.assertEqual(len(names), 7)
        # no other SKILL.md in the repo that the CLI could pick up by accident
        stray = [p for p in REPO.rglob("SKILL.md") if "skills" not in p.relative_to(REPO).parts[:1]
                 and ".git" not in p.parts]
        self.assertEqual(stray, [])


class HarnessPackaging(unittest.TestCase):
    """Codex and Antigravity plugin manifests, plugin-install discovery and the Antigravity install target."""

    def test_codex_manifest_and_marketplace(self) -> None:
        plugin = json.loads((REPO / ".codex-plugin/plugin.json").read_text())
        claude = json.loads((REPO / ".claude-plugin/plugin.json").read_text())
        for key in ("name", "version", "description", "license", "homepage", "repository"):
            self.assertEqual(plugin[key], claude[key], key)
        self.assertTrue(plugin["author"]["name"])
        self.assertTrue((REPO / plugin["skills"] / "specmaker/SKILL.md").is_file())
        ui = plugin["interface"]
        for key, limit in (("displayName", 30), ("shortDescription", 30), ("developerName", 80),
                           ("longDescription", 4000)):
            self.assertTrue(0 < len(ui[key]) <= limit, key)
        self.assertTrue(ui["category"] and ui["capabilities"])
        self.assertLessEqual(len(ui["defaultPrompt"]), 3)
        self.assertTrue(all(len(x) <= 128 for x in ui["defaultPrompt"]))
        self.assertRegex(ui["brandColor"], r"^#[0-9A-Fa-f]{6}$")
        for key in ("composerIcon", "logo"):
            self.assertTrue(ui[key].startswith("./") and (REPO / ui[key]).is_file(), key)
        market = json.loads((REPO / ".agents/plugins/marketplace.json").read_text())
        entry = market["plugins"][0]
        self.assertEqual((entry["name"], entry["source"]["source"]), ("specmaker", "local"))
        self.assertTrue((REPO / entry["source"]["path"] / ".codex-plugin/plugin.json").is_file())
        self.assertTrue(entry["category"] and entry["policy"]["installation"])

    def test_antigravity_manifest(self) -> None:
        plugin = json.loads((REPO / ".antigravity-plugin/plugin.json").read_text())
        claude = json.loads((REPO / ".claude-plugin/plugin.json").read_text())
        allowed = {"$schema", "name", "displayName", "description", "version", "logo", "suggestedPrompts", "skills",
                   "disabled", "author", "homepage", "repository", "license", "keywords", "extensions"}
        self.assertEqual(set(plugin) - allowed, set())          # the published schema allows no other keys
        self.assertRegex(plugin["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertEqual((plugin["name"], plugin["version"]), (claude["name"], claude["version"]))
        self.assertLessEqual(len(plugin["suggestedPrompts"]), 3)
        logo = REPO / plugin["logo"]
        self.assertTrue(plugin["logo"].startswith("./") and logo.is_file())
        w, h = struct.unpack(">II", logo.read_bytes()[16:24])      # PNG IHDR: Antigravity wants >= 128x128
        self.assertTrue(w == h >= 128, (w, h))
        for d in (REPO / "skills").iterdir():                     # plugin skill rules: name = folder, description <= 1024
            head = (d / "SKILL.md").read_text().split("\n---\n", 1)[0]
            self.assertEqual(re.search(r"(?m)^name: (.+)$", head).group(1).strip(), d.name)
            desc = re.search(r"(?ms)^description: >-\n(.*?)^\w", head + "\nx").group(1)
            self.assertLessEqual(len(" ".join(desc.split())), 1024, d.name)

    def test_locate_finds_plugin_installs(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="specmaker-plugins-"))
        try:
            proj, home = tmp / "proj", tmp / "home"
            proj.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
            snip = re.search(r"```bash\n(R=\$\(git rev-parse[^\n]+)\n```",
                             (REPO / "skills/specmaker-sprint/SKILL.md").read_text()).group(1)
            env = {k: v for k, v in os.environ.items() if k not in ("SPECMAKER_HOME", "CLAUDE_SKILL_DIR",
                                                                     "CLAUDE_CODE_PLUGIN_CACHE_DIR")}
            env["HOME"] = str(home)
            for layout in (".gemini/config/plugins/specmaker/skills", ".codex/plugins/cache/ayuna/specmaker/0.5.0/skills",
                           ".gemini/config/skills"):
                shutil.rmtree(home, ignore_errors=True)
                shutil.copytree(REPO / "skills", home / layout)
                out = subprocess.run(["bash", "-c", snip], cwd=proj, capture_output=True, text=True, env=env, check=False).stdout
                self.assertEqual(out.strip(), str(home / layout / "specmaker"), layout)
            shutil.rmtree(home)
            shutil.copytree(REPO / "skills", proj / ".agents/plugins/specmaker/skills")   # Antigravity workspace plugin
            out = subprocess.run(["bash", "-c", snip], cwd=proj, capture_output=True, text=True, env=env, check=False).stdout
            self.assertEqual(out.strip(), ".agents/plugins/specmaker/skills/specmaker")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_install_antigravity_global(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="specmaker-agy-"))
        try:
            env = dict(os.environ, HOME=str(tmp))
            subprocess.run(["bash", str(REPO / "install.sh"), "--agent", "antigravity", "--global"], cwd=tmp,
                           check=True, capture_output=True, env=env)
            self.assertTrue((tmp / ".gemini/config/skills/specmaker/SKILL.md").is_file())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Doctor(unittest.TestCase):
    """`doctor`: installation, workspace setup and the reviewer isolation probe."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="specmaker-doctor-"))
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.proj, check=True)
        self.env = {k: v for k, v in os.environ.items() if k not in ("SPECMAKER_HOME", "SPECMAKER_ROOT")}
        self.env.update(HOME=str(self.tmp / "home"), XDG_CACHE_HOME=str(self.tmp / "cache"),
                        XDG_CONFIG_HOME=str(self.tmp / "config"),
                        SPECMAKER_ALLOWED_SIGNERS=str(self.tmp / "config/allowed_signers"))
        subprocess.run(["bash", str(REPO / "install.sh")], cwd=self.proj, check=True, capture_output=True, env=self.env)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def doctor(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([SPECMAKER, "doctor", *args], cwd=self.proj,
                              capture_output=True, text=True, env=self.env, check=False)

    def test_installation_and_workspace(self) -> None:
        r = self.doctor()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("no specmaker/project.md here", r.stdout)
        subprocess.run([SPECMAKER, "init"], cwd=self.proj, check=True, capture_output=True,
                       env=self.env)
        r = self.doctor()
        self.assertEqual(r.returncode, 1)                                   # signed mode, no approver registered
        self.assertIn("no approver is registered", r.stdout)
        self.assertIn("AGENTS.md has the current specmaker block", r.stdout)
        self.assertIn("placeholder test command", r.stdout)
        self.assertIn("reviewers may inherit AGENTS.md", r.stdout)
        sk = self.proj / ".agents/skills/specmaker-scrum/SKILL.md"
        sk.write_text(sk.read_text().replace('version: "0.5.0"', 'version: "0.0.9"'))
        self.assertIn("a mixed install", self.doctor().stdout)
        stale = self.tmp / "home/.claude/skills"
        shutil.copytree(REPO / "skills", stale)
        (stale / "specmaker/SKILL.md").write_text((stale / "specmaker/SKILL.md").read_text()
                                                  .replace('version: "0.5.0"', 'version: "0.0.1"'))
        self.assertIn("an agent may load it instead", self.doctor().stdout)
        rows = json.loads(self.doctor("--json").stdout)
        self.assertTrue(any(x["status"] == "FAIL" and x["area"] == "skills" for x in rows))

    def test_old_copies_and_missing_skills(self) -> None:
        """An install from before the command existed is skipped, by doctor and by the skills' locate command."""
        agents = self.proj / ".agents/skills"
        first = self.proj / ".opencode/skills"                              # looked at before .agents/skills
        shutil.copytree(REPO / "skills", first)
        (first / "specmaker/scripts").mkdir()
        out = self.doctor().stdout
        self.assertIn(f"in {agents}", out)
        self.assertIn(f"{first}/specmaker is an old install with its own script", out)
        snip = re.search(r"```bash\n(R=\$\(git rev-parse[^\n]+)\n```", (agents / "specmaker/SKILL.md").read_text()).group(1)
        env = {k: v for k, v in self.env.items() if k != "CLAUDE_SKILL_DIR"}
        found = subprocess.run(["bash", "-c", snip], cwd=self.proj, capture_output=True, text=True, env=env, check=False).stdout
        self.assertEqual(found.strip(), ".agents/skills/specmaker")
        # of several plugin copies both take the newest usable one, also when an old one is named last
        cache = Path(self.env["HOME"]) / ".claude/plugins/cache/ayuna/specmaker"
        for version in ("0.4.9", "0.4.10"):
            shutil.copytree(agents, cache / version / "skills")
        shutil.copytree(first, Path(self.env["HOME"]) / ".gemini/config/plugins/ayuna/skills")
        shutil.rmtree(agents)
        env["SPECMAKER_HOME"] = "/nowhere/specmaker"
        found = subprocess.run(["bash", "-c", snip], cwd=self.proj, capture_output=True, text=True, env=env, check=False).stdout
        self.assertEqual(found.strip(), str(cache / "0.4.10/skills/specmaker"))
        out = self.doctor().stdout
        self.assertIn(f"in {cache}/0.4.10/skills", out)
        self.assertNotIn("FAIL  skills", out)
        with unittest.mock.patch.dict(self.env, SPECMAKER_HOME="/nowhere/specmaker"):
            out = self.doctor().stdout
        self.assertIn("SPECMAKER_HOME is /nowhere/specmaker, which holds no specmaker skill", out)
        self.assertIn(f"in {cache}/0.4.10/skills", out)
        shutil.rmtree(cache)
        self.assertIn("none found in the folders agents read", self.doctor().stdout)

    def test_upgrade_from_0_2_keeps_the_workspace_clean(self) -> None:
        """A project set up by 0.2.0 needs no `init` re-run: its instruction block still counts as current, and
        a cold-read prompt that names the renamed reviewer-rules file is pointed out before it is run."""
        subprocess.run([SPECMAKER, "init"], cwd=self.proj, check=True, capture_output=True,
                       env=self.env)
        agents = self.proj / "AGENTS.md"
        old = agents.read_text().replace(" reviewer with a list of\n", ' reviewer ("goldfish") with a list of\n')
        self.assertIn('("goldfish")', old)
        agents.write_text(old)
        out = self.doctor().stdout
        self.assertIn("AGENTS.md has the current specmaker block", out)
        self.assertNotIn("pending reviewer prompt", out)
        pending = self.proj / "specmaker/changes/x/reviews/pending"
        pending.mkdir(parents=True)
        (pending / "accredit-r1-critic.prompt.md").write_text(
            "Reviewer rules: /home/a/.agents/skills/specmaker/references/goldfish.md, section \"Reviewer rules\" only.\n")
        self.assertIn("1 pending reviewer prompt(s) name references/goldfish.md", self.doctor().stdout)
        # `init` still rewrites the block to the current wording, idempotently
        subprocess.run([SPECMAKER, "init"], cwd=self.proj, check=True, capture_output=True,
                       env=self.env)
        self.assertNotIn("goldfish", agents.read_text())

    def test_isolation_probe(self) -> None:
        def start() -> str:
            out = self.doctor("--isolation", "start").stdout
            canary = re.search(r"canary: (SMK-[0-9a-f]{16})", out).group(1)
            self.assertNotIn(canary, out.split("Dispatch one fresh subagent", 1)[1])   # the prompt never carries it
            return canary

        answer = self.proj / ".isolation-probe.md"
        self.assertIn("no probe started", self.doctor("--isolation", "check").stderr)
        canary = start()
        cache = "".join(p.read_text() for p in (self.tmp / "cache").rglob("*.json"))
        self.assertNotIn(canary, cache)                                      # only its hash is stored
        answer.write_text(f"I can see the conversation. Tokens: {canary}\n")
        r = self.doctor("--isolation", "check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isolation: NONE", r.stdout)
        self.assertFalse(answer.exists())
        start()
        answer.write_text("AGENTS.md: first line '<!-- specmaker:start -->'. no tokens\n")
        self.assertIn("isolation: partial", self.doctor("--isolation", "check").stdout)
        start()
        answer.write_text("Nothing visible. no tokens\n")
        self.assertIn("isolation: full", self.doctor("--isolation", "check").stdout)
        self.assertIn("last probe", self.doctor().stdout)


if __name__ == "__main__":
    unittest.main()
