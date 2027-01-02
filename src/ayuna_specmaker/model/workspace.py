"""The workspace and change folders, their state file and git access."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from ..util import DEFAULT_ROOT, STATE_FILE, die, now, read, today, write_text
from .state import check_state, complete

# the design: pages, signed contract files, records and the roadmap, also where 1.0 had them. Any other file in docs/design/ is the project's own
MASTER_PAGE_RE = re.compile(r"docs/design/(?:(?:index|roadmap|implementations|README|components)\.md|decisions/[^/]+\.md|(?!decisions/)[a-z0-9-]+/(?:.+\.md|contracts/.+))")
# the website: a person edits these files at any time, and the script keeps a marked part of each up to date
SITE_FILES = ("docs/index.md", "zensical.toml")

# a project that builds designs of another repository names both of them in its project.md, and holds a copy of what it needs of the design
HERE = "here"                                                   # the project of the design itself, in `Project` of an implementation
THIS_PROJECT, DESIGN_PROJECT, DESIGN_REPOSITORY, REPOSITORY = "This project", "Design project", "Design repository", "Repository"

KEPT = {"approvals", ".agents", ".claude", ".codex"}            # `--out` never writes there
REPORT_RE = re.compile(rb"# (?:specmaker audit:|Traceability:|Tests of the master design|Impact: )|\{\s*\"verdict\"")


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.project = root.parent
        self.copy = root / "design"                      # only in a linked project: what it took in, written by the script alone
        self.link(*_projects(root / "project.md"))
        self.changes = root / "changes"
        self.archive = root / "archive"
        self.folder = root.relative_to(self.project).as_posix()     # as Git names it

    def link(self, design_project: str, name: str) -> None:
        self.design_project, self.name = design_project, name
        self.design = self.copy / "pages" if self.linked else self.project / "docs" / "design"      # the master design and the records

    @property
    def linked(self) -> bool:
        """Is the design in another repository?"""
        return bool(self.design_project)

    def no_code(self, path: str) -> bool:
        """Files outside the workspace that no signature covers as code: the design and the website that shows it."""
        return not self.linked and (path in SITE_FILES or bool(MASTER_PAGE_RE.fullmatch(path)))

    @classmethod
    def locate(cls, arg: str | None, must_exist: bool = True) -> Workspace:
        if arg:
            return cls(Path(arg).resolve())
        env = os.environ.get("SPECMAKER_ROOT")
        if env:
            return cls(Path(env).resolve())
        cur = Path.cwd().resolve()
        for d in [cur, *cur.parents]:
            cand = d / DEFAULT_ROOT
            if (cand / "project.md").is_file():
                return cls(cand)
            if (d / ".git").exists():
                break
        ws = cls(Path.cwd().resolve() / DEFAULT_ROOT)
        if must_exist and not ws.root.is_dir():
            die(f"no workspace found (looked for {DEFAULT_ROOT}/project.md upward from {cur}). "
                f"Run `specmaker init` first.")
        return ws

    def output(self, arg: str, base: Path | None = None) -> Path:
        """Where --out writes: only inside the project, and never into Git's own folder."""
        f, top = ((base or Path.cwd()) / arg).resolve(), self.project.resolve()
        parts = [x.lower() for x in f.relative_to(top).parts] if f.is_relative_to(top) else [".git"]
        if ".git" in parts:
            die("--out writes only inside the project")
        if KEPT & set(parts) or f.is_relative_to(self.design.resolve()):
            die(f"--out doesn't write where approvals, the design or the rules of a tool are kept: {arg}")
        if f.exists() and not (f.is_file() and REPORT_RE.match(f.read_bytes())):
            die(f"--out replaces only an earlier report, and {arg} is something else")
        if not next(d for d in f.parents if d.exists()).is_dir():
            die(f"--out can't write {arg}: a part of its path is a file")
        f.parent.mkdir(parents=True, exist_ok=True)
        return f

    def change(self, cid: str) -> Change:
        d = self.changes / cid
        if not (d / STATE_FILE).is_file():
            known = ", ".join(self.change_ids()) or "none"
            die(f"unknown change '{cid}'. Active changes: {known}")
        return Change(self, d)

    def change_ids(self) -> list[str]:
        if not self.changes.is_dir():
            return []
        return sorted(p.name for p in self.changes.iterdir() if (p / STATE_FILE).is_file())


def read_state(d: Path) -> tuple[dict, str]:
    """(the state of a change, what is wrong with its file)."""
    where = f"{d.name}/{STATE_FILE}"
    try:
        state = json.loads(read(d / STATE_FILE))
    except ValueError as e:
        return {}, f"{where} is not valid JSON ({e}); restore it from git"
    if problem := check_state(state):
        return {}, f"{where}: {problem}" + ("" if "0.x" in problem else "; it was edited by hand, restore it from git")
    return complete(state), ""


def _projects(charter: Path) -> tuple[str, str]:
    """(the design project that project.md names, or "", this project's name in the design). A file that is no text is named by other checks."""
    text = without_comments(charter.read_bytes().decode("utf-8", "replace")) if charter.is_file() else ""
    design, name = (_setting(text, x) or "" for x in (DESIGN_PROJECT, THIS_PROJECT))
    return design, name if design else HERE


class Change:
    def __init__(self, ws: Workspace, d: Path) -> None:
        self.ws = ws
        self.dir = d
        self.state, problem = read_state(d)
        if problem:
            die(problem)
        self.written: list[str] = []            # files outside its folder that a signature wrote just now
        self.id: str = self.state["id"]         # archived folders are named YYYY-MM-DD-<id>

    def save(self) -> None:
        if problem := check_state(self.state):
            die(f"{self.dir.name}/{STATE_FILE} would not be valid ({problem}); nothing was saved")
        self.state = complete(self.state)
        write_text(self.dir / STATE_FILE, json.dumps(self.state, indent=2) + "\n")

    def log(self, event: str, detail: str = "") -> None:
        self.state.setdefault("history", []).append({"at": now(), "event": event, "detail": detail})

    @property
    def phase(self) -> str:
        return self.state["phase"]

    @property
    def track(self) -> str:
        return self.state["track"]

    @property
    def kind(self) -> str:
        """`code`, or `docs` for a change that builds nothing."""
        return self.state["kind"]

    def p(self, rel: str) -> Path:
        return self.dir / rel

    @property
    def feature(self) -> str:
        """The name of its roadmap row. A dropped feature that is started again gets a new ID and keeps this name."""
        return self.state.get("attempt_of") or self.id

    def rel(self, p: Path) -> str:
        return p.relative_to(self.dir).as_posix()

    def run_name(self, n: int) -> str:
        """Evidence never changes after a decision, so every run of a sprint has names of its own."""
        run = (self.state["sprints"].get(str(n)) or {"run": 1})["run"]
        return f"sprint-{n:02d}" + (f"-run{run}" if run > 1 else "")

    def sprint_file(self, n: int) -> Path:
        return self.p(f"sprints/{self.run_name(n)}.md")

    def verification_file(self, n: int) -> Path:
        """Latest verification round of the current run: sprint-NN-verification.md, then -r2, -r3 ..."""
        best, best_round = self.p(f"reviews/{self.run_name(n)}-verification.md"), 1
        d = self.p("reviews")
        if d.is_dir():
            for f in d.glob(f"{self.run_name(n)}-verification-r*.md"):
                m = re.search(r"-r(\d+)\.md$", f.name)
                if m and int(m.group(1)) > best_round:
                    best, best_round = f, int(m.group(1))
        return best


def git(ws: Workspace, *args: str, strip: bool = True) -> str | None:
    """Run git in the project directory with unquoted paths. Returns stdout, or None on failure."""
    try:
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=ws.project, capture_output=True,
                           text=True, encoding="utf-8", errors="surrogateescape", timeout=120, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.strip() if strip else r.stdout


def git_z(ws: Workspace, *args: str) -> list[str] | None:
    """Run git with -z output and return the NUL-separated fields."""
    out = git(ws, *args, strip=False)
    return None if out is None else [x for x in out.split("\0") if x]


def project_rules(ws: Workspace) -> str:
    return without_comments(read(ws.root / "project.md"))


def without_comments(text: str) -> str:
    """project.md without anything between '<!--' and '-->', also where a browser would show it: a rule that
    someone meant to comment out must never count."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def setting_line(label: str) -> str:
    """The pattern of a '- <label>: value' line, also with bold or code marks."""
    return r"(?im)^[ \t]*[-*][ \t]*[*`]*" + re.escape(label) + r"[ \t*`]*:(.*)$"


def project_setting(ws: Workspace, label: str) -> str | None:
    """Value of a '- <label>: value' line in project.md (comments ignored), or None."""
    pm = ws.root / "project.md"
    if not pm.is_file():
        return None
    return _setting(project_rules(ws), label)


def _setting(text: str, label: str) -> str | None:
    m = re.search(setting_line(label), text)
    return (m.group(1).strip(" \t\r*`") or None) if m else None


def append_ledger(c: Change, kind: str, text: str, ref: str | None = None) -> str:
    f = c.p("ledger.md")
    if not f.is_file():
        f.write_text(f"# Ledger: {c.id}\n\nAppend-only. Written by `specmaker ledger`. Do not edit entries; add a new one to supersede.\n\n", encoding="utf-8")
    n = len(re.findall(r"^- \*\*L-\d+\*\*", read(f), re.MULTILINE)) + 1
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"- **L-{n:03d}** `{kind.upper()}` {today()} [{c.phase}]" + (f" (re: {ref})" if ref else "") + f": {text}\n")
    return f"L-{n:03d}"


def decided(c: Change) -> bool:
    """A person approved or agreed its design. That stays so while an amendment waits for its approval."""
    return bool(c.state["approval"] or c.state["amendments"])


def active_sprint(c: Change) -> str | None:
    return next((n for n, s in c.state.get("sprints", {}).items() if s.get("status") == "active"), None)
