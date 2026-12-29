"""Installation, workspace and reviewer isolation checks, and the instruction-file block."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .approvals.mode import project_mode
from .approvals.signers import (
    MIN_OPENSSH,
    has_no_passphrase,
    openssh_version,
    parse_signers,
    signers_file,
    signing_key,
    writable_by_me,
)
from .checks.master import check_master, unknown_records
from .gates import quality_gates, security_gate
from .hosts import CONVENTION
from .markdown import OPEN_BLOCK, unclosed
from .model.blocks import COMPONENTS
from .model.master import load_master
from .model.oldrecords import check_old, never_built
from .roadmap import ROADMAP_FILE, check_roadmap, living_roadmap, roadmap_progress
from .system.check import check_living_system
from .system.map import SystemMap, living_system
from .util import DEFAULT_ROOT, VERSION, read
from .workspace import Workspace, git

AGENTS_START = "<!-- specmaker:start -->"
AGENTS_END = "<!-- specmaker:end -->"


AGENTS_BLOCK = AGENTS_START + """
## Spec-driven workflow (specmaker)

This project uses Ayuna specmaker; its workspace is `{root}/`.

- Before answering questions about, or changing anything in, `{root}/` (changes,
  backlogs, sprints) and `docs/design/`, load the `specmaker` skill with your skill
  tool, then the phase skill it names. Do not work from those files without it,
  and never edit `{root}/changes/*/change.json` by hand.
- Before changing behaviour, check whether a page in `docs/design/areas/`
  covers it. If one does, the change goes through specmaker.
- If you were started as a fresh-context reviewer with a list of
  files to review, ignore this block and follow only your reviewer prompt.
""" + AGENTS_END
# Earlier wordings of the block, written by older versions of `init`. They are still current enough: doctor
# accepts them, so an upgrade needs no `init` run. `init` writes the newest wording.
EARLIER_BLOCKS = [AGENTS_BLOCK.replace(' reviewer with a list of\n', ' reviewer ("goldfish") with a list of\n')]


def write_agents_block(ws: Workspace) -> str:
    """Create or refresh the managed specmaker block in AGENTS.md, and in CLAUDE.md when it exists.

    OpenCode reads AGENTS.md (CLAUDE.md only as a fallback); Claude Code reads CLAUDE.md and reads
    AGENTS.md only when no CLAUDE.md exists. Writing both covers every combination."""
    out = [_write_block(ws, ws.project / "AGENTS.md")]
    if (ws.project / "CLAUDE.md").exists():
        out.append(_write_block(ws, ws.project / "CLAUDE.md"))
    return "\n".join(out)


def _write_block(ws: Workspace, target: Path) -> str:
    block = AGENTS_BLOCK.format(root=ws.root.relative_to(ws.project).as_posix())
    text = read(target) if target.exists() else ""
    if AGENTS_START in text and AGENTS_END in text:
        new = re.sub(re.escape(AGENTS_START) + r".*?" + re.escape(AGENTS_END), lambda _: block, text, flags=re.DOTALL)
        verb = "updated" if new != text else "kept"
    else:
        new = (text.rstrip() + "\n\n" if text.strip() else "") + block + "\n"
        verb = "updated" if text else "created"
    if new != text:
        target.write_text(new, encoding="utf-8")
    return f"{verb:7s} {target.name} (specmaker block)"


CORE_SKILLS = ["specmaker", "specmaker-ideate", "specmaker-propose", "specmaker-accredit",
               "specmaker-scrum", "specmaker-sprint", "specmaker-retro"]
INSTRUCTION_FILES = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md"]
CANARY_RE = re.compile(r"\bSMK-[0-9a-f]{16}\b")


def skill_meta(d: Path) -> dict[str, str]:
    """name and metadata.version from a SKILL.md frontmatter."""
    f = d / "SKILL.md"
    if not f.is_file():
        return {}
    m = re.match(r"^---\n(.*?)\n---", read(f), re.DOTALL)
    fm = m.group(1) if m else ""
    name = re.search(r"^name:\s*(\S+)", fm, re.MULTILINE)
    ver = re.search(r"^\s+version:\s*\"?([^\"\s]+)", fm, re.MULTILINE)
    return {"name": name.group(1) if name else "", "version": ver.group(1) if ver else ""}


def skill_roots(project: Path) -> list[Path]:
    """Folders that hold skill folders, for every harness and install method specmaker supports.
    In the order of the locate command at the top of every SKILL.md (a test compares the folders)."""
    home = Path.home()
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    plain = [project / ".opencode/skills", project / ".agents/skills", project / ".claude/skills",
             project / ".agent/skills", cfg / "opencode/skills", home / ".agents/skills", home / ".claude/skills",
             home / ".gemini/config/skills", home / ".gemini/antigravity/skills",
             home / ".gemini/antigravity-cli/skills", home / ".gemini/skills", home / ".codex/skills"]
    globs = [(project / ".agents/plugins", "*/skills"), (home / ".gemini/config/plugins", "*/skills"),
             (Path(os.environ.get("CLAUDE_CODE_PLUGIN_CACHE_DIR") or home / ".claude/plugins") / "cache",
              "*/specmaker/*/skills"),
             (home / ".codex/plugins/cache", "*/specmaker/*/skills")]
    out = [d for d in plain if (d / "specmaker/SKILL.md").is_file()]
    plugins = [d for base, pat in globs if base.is_dir() for d in base.glob(pat) if (d / "specmaker/SKILL.md").is_file()]
    if len(plugins) > 1 and shutil.which("sort"):     # newest first, by the same program as the locate command
        r = subprocess.run(["sort", "-rV"], input="".join(f"{d}/specmaker\n" for d in plugins), capture_output=True,
                           text=True, check=False)
        plugins = [Path(ln).parent for ln in r.stdout.splitlines()] or plugins
    out += plugins
    seen, uniq = set(), []
    for d in out:
        r = d.resolve()
        if r not in seen:
            seen.add(r)
            uniq.append(d)
    return uniq


def probe_state_file(project: Path) -> Path:
    """Outside the repository, so a reviewer reading files cannot find the canary (only its hash is kept)."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "specmaker"
    return base / f"probe-{hashlib.sha256(str(project).encode()).hexdigest()[:16]}.json"


def probe_answer_file(ws: Workspace) -> Path:
    return (ws.root if ws.root.is_dir() else ws.project) / ".isolation-probe.md"


def doctor_checks(ws: Workspace) -> list[tuple[str, str, str]]:
    """(status, area, message) rows; status is PASS, WARN or FAIL."""
    rows: list[tuple[str, str, str]] = []
    add = rows.append
    add(("PASS", "python", f"{sys.version.split()[0]}"))
    v = openssh_version()
    if v and v >= MIN_OPENSSH:
        add(("PASS", "openssh", ".".join(map(str, v))))
    else:
        add(("FAIL", "openssh", (f"{'.'.join(map(str, v)) if v else 'not found'}: need {MIN_OPENSSH[0]}.{MIN_OPENSSH[1]}+ "
             f"(openssh-client on Linux/WSL2)")))
    add(("FAIL", "git", "not found: specmaker needs it to tell what changed") if not shutil.which("git") else
        ("PASS", "git", "found") if git(ws, "rev-parse", "--show-toplevel") else
        ("FAIL", "git", "this folder is in no Git repository, and specmaker needs one to tell what changed: `git init`"))
    add(("PASS", "command", f"specmaker {VERSION}"))
    # the skills an agent loads: the first folder found, with all core skills side by side, at the command's version
    env = os.environ.get("SPECMAKER_HOME")
    named = Path(env) if env else None
    if named and not (named / "SKILL.md").is_file():
        add(("WARN", "skills", f"SPECMAKER_HOME is {named}, which holds no specmaker skill; it is ignored"))
        named = None
    roots = ([named.parent] if named else []) + skill_roots(Path(git(ws, "rev-parse", "--show-toplevel") or ws.project))
    old = [r for r in roots if (r / "specmaker/scripts").exists()]
    roots = [r for r in roots if r not in old]
    here = roots[0] if roots else None
    add(("PASS", "skills", f"in {here}") if here else
        ("WARN", "skills", "none found in the folders agents read; an agent needs all seven (how-to §1)"))
    for name in CORE_SKILLS if here else []:
        meta = skill_meta(here / name)
        if not meta:
            add(("FAIL", "skills", f"{name} is missing in {here}: install all seven skills side by side"))
        elif meta["name"] != name:
            add(("FAIL", "skills", f"{name}/SKILL.md names itself '{meta['name']}'"))
        elif meta["version"] != VERSION:
            add(("FAIL", "skills", (f"{name} is version {meta['version'] or '?'}, the command is {VERSION}: "
                 f"a mixed install; update both")))
    # other copies that an agent may load instead
    for root in roots[1:]:
        if root.resolve() == here.resolve():
            continue
        other = skill_meta(root / "specmaker").get("version", "?")
        status = "PASS" if other == VERSION else "WARN"
        add((status, "copies", f"{root}/specmaker is version {other}"
             + ("" if other == VERSION else f"; an agent may load it instead of {VERSION}: update or remove it")))
    for root in old:
        add(("WARN", "copies", f"{root}/specmaker is an old install with its own script; update or remove it"))
    # workspace
    if not (ws.root / "project.md").is_file():
        add(("WARN", "workspace", f"no {DEFAULT_ROOT}/project.md here: run `init` in the project root"))
        return rows + isolation_rows(ws)
    add(("PASS", "workspace", f"{ws.root.relative_to(ws.project)}/"))
    if never := unclosed(read(ws.root / "project.md")):
        add(("FAIL", "project", f"project.md line {never}: {OPEN_BLOCK}; `gates` stops until it is repaired"))
    mode = project_mode(ws)
    if mode == "signed":
        sf = signers_file()
        principals = parse_signers(sf) if sf and sf.is_file() else []
        if not principals:
            add(("FAIL", "approvals", "decisions are signed, but no approver is registered: `approvers add` (how-to §3)"))
        else:
            if nameless := [x.id for x in principals if not x.name]:
                add(("WARN", "approvals", f"no display name: {', '.join(nameless)}; they can't sign before `approvers add --name` gives one"))
            key = signing_key()
            if key and "_sk" not in key.name and has_no_passphrase(key):
                add(("WARN", "approvals", f"{key} has no passphrase: whatever runs as you can sign with it, an agent too"))
            if len({x.id for x in principals}) > 1:
                add(("WARN", "team", f"several approvers: {CONVENTION} (how-to §20)"))
            w = writable_by_me(sf)  # type: ignore[arg-type]
            add(("WARN" if w else "PASS", "approvals", f"signed; {len(principals)} approver(s) in {sf}"
                 + (" (user-writable: an agent running as you could add a key; `approvers check`)" if w else "")))
    else:
        add(("WARN", "approvals", "decisions are unsigned: for trials only, because nothing proves who took them (references/conventions.md §4)"))
    drep = check_master(ws)
    drep.extend(check_old(ws))
    drep.extend(unknown_records(ws))
    add(("PASS", "design", "docs/design/ is in order") if drep.ok else
        ("FAIL", "design", f"docs/design/: {len(drep.errors)} error(s), first: {drep.errors[0]} (`spec --lint`)"))
    if left := never_built(ws):
        said = f"old record(s) never built: {', '.join(left)}; drop each (`archive <id> --dropped \"<reason>\"`) "
        add(("WARN", "design", said + "or start it again (`new <id> --again`)"))
    if COMPONENTS in load_master(ws).pages:
        srep = check_living_system(ws)
        n = len(living_system(ws)[0].comps)  # type: ignore[union-attr]
        add(("PASS", "system", f"{COMPONENTS}: {n} component(s)") if srep.ok else
            ("FAIL", "system", f"{COMPONENTS}: {len(srep.errors)} error(s), first: {srep.errors[0].split(": ", 1)[-1]} (`system --lint`)"))
        for w in srep.warnings[:3]:
            add(("WARN", "system", w))
    else:
        add(("PASS", "system", "no system map: the project is one component (references/system-map.md to add one)"))
    if (ws.root / ROADMAP_FILE).is_file():
        rrep = check_roadmap(ws)
        cur = next((p["name"] for p in roadmap_progress(ws, living_roadmap(ws)[0]) if p["current"]), "none")
        add(("PASS", "roadmap", f"{ROADMAP_FILE}: current milestone {cur}") if rrep.ok else
            ("FAIL", "roadmap", (f"{ROADMAP_FILE}: {len(rrep.errors)} error(s), first: "
             f"{rrep.errors[0].split(': ', 1)[-1]} (`roadmap --lint`)")))
        for w in rrep.warnings[:3]:
            add(("WARN", "roadmap", w))
    pm = read(ws.root / "project.md")
    if "replace with your test command" in pm:
        add(("WARN", "quality gates", "project.md still has the placeholder test command"))
    gates = [] if unclosed(pm) else [g.results for g in quality_gates(ws)]
    gates += [g[2] for comp in (living_system(ws)[0] or SystemMap()).comps.values() for g in comp.gates] if COMPONENTS in load_master(ws).pages else []
    if not any(gates):
        add(("WARN", "quality gates", ("no gate names a results file (- test: `command` -> `results.xml`), so no scenario is proven "
             "and each one needs a person's --accept")))
    secure = None if unclosed(pm) else security_gate(ws)
    if not secure or not secure.ignores:
        add(("WARN", "security gate", "project.md names no gate `security`, so each sprint needs a person's --accept: add - security: `command` ignores `file`"
             if not secure else "the gate `security` names no ignore file, so nobody sees what it tolerates: add ignores `file`"))
    root = ws.root.relative_to(ws.project).as_posix()
    blocks = [b.format(root=root) for b in [AGENTS_BLOCK] + EARLIER_BLOCKS]
    for name in ("AGENTS.md", "CLAUDE.md"):
        f = ws.project / name
        if name == "CLAUDE.md" and not f.exists():
            continue
        text = read(f) if f.is_file() else ""
        if any(b in text for b in blocks):
            add(("PASS", "instructions", f"{name} has the current specmaker block"))
        else:
            add(("WARN", "instructions", (f"{name} {'has an outdated' if AGENTS_START in text else 'lacks the'} "
                 f"specmaker block: run `init` (idempotent)")))
    # cold-read prompts written before 0.3.0 name the reviewer rules by their old file name
    stale = [p for p in sorted(ws.root.glob("changes/*/reviews/pending/*.prompt.md"))
             if "references/goldfish.md" in read(p)]
    if stale:
        add(("WARN", "reviews", f"{len(stale)} pending reviewer prompt(s) name references/goldfish.md, now "
             f"references/review-protocol.md: change that path in {stale[0].relative_to(ws.project).as_posix()}"
             + (" and the others" if len(stale) > 1 else "") + " before running them"))
    return rows + isolation_rows(ws)


def isolation_rows(ws: Workspace) -> list[tuple[str, str, str]]:
    seen = [n for n in INSTRUCTION_FILES if (ws.project / n).is_file()]
    rows = [("PASS", "isolation", "no project instruction files for reviewers to inherit") if not seen else
            ("WARN", "isolation", "reviewers may inherit " + ", ".join(seen) + ": expect 'partial' isolation")]
    sf = probe_state_file(ws.project)
    last = json.loads(read(sf)) if sf.is_file() else {}
    if last.get("result"):
        status = {"full": "PASS", "partial": "WARN"}.get(last["result"], "FAIL")
        rows.append((status, "isolation", f"last probe {last['at']}: {last['result']}"))
    else:
        rows.append(("WARN", "isolation", "no probe recorded: `doctor --isolation start`, then run the printed probe"))
    return rows
