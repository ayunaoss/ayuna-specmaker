"""The workspace and change folders, their state file and git access."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .util import DEFAULT_ROOT, STATE_FILE, die, now, read, sha256, today


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.project = root.parent
        self.specs = root / "specs"
        self.changes = root / "changes"
        self.archive = root / "archive"
        self.system = root / "system.md"   # optional system map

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


class Change:
    def __init__(self, ws: Workspace, d: Path) -> None:
        self.ws = ws
        self.dir = d
        where = f"{d.name}/{STATE_FILE}"
        try:
            self.state = json.loads(read(d / STATE_FILE))
        except ValueError as e:
            die(f"{where} is not valid JSON ({e}); restore it from git")
        if not isinstance(self.state, dict):
            die(f"{where} must hold one JSON object; restore it from git")
        sprints = self.state.get("sprints", {})
        if not isinstance(sprints, dict) or any(not str(k).isdigit() or not isinstance(v, dict)
                                                for k, v in sprints.items()):
            die(f"{where}: 'sprints' must map sprint numbers to records; it was edited by hand, restore it from git")
        self.id = self.state.get("id", d.name)  # archived folders are named YYYY-MM-DD-<id>

    def save(self) -> None:
        (self.dir / STATE_FILE).write_text(json.dumps(self.state, indent=2) + "\n", encoding="utf-8")

    def log(self, event: str, detail: str = "") -> None:
        self.state.setdefault("history", []).append({"at": now(), "event": event, "detail": detail})

    @property
    def phase(self) -> str:
        return self.state["phase"]

    @property
    def track(self) -> str:
        return self.state.get("track", "full")

    def p(self, rel: str) -> Path:
        return self.dir / rel

    def delta_specs(self) -> list[Path]:
        d = self.p("specs")
        return sorted(d.rglob("spec.md")) if d.is_dir() else []

    def adrs(self) -> list[Path]:
        d = self.p("adrs")
        return sorted(d.glob("*.md")) if d.is_dir() else []

    def design_files(self) -> list[Path]:
        """Files frozen by accreditation."""
        files = [self.p(n) for n in ("hld.md", "lld.md") if self.p(n).is_file()]
        files += self.adrs()
        if self.p("system.md").is_file():
            files.append(self.p("system.md"))
        if self.p("probes").is_dir():   # probe notes: the answers the reviewers relied on (not the probe code)
            files += sorted(self.p("probes").glob("*.md"))
        for sub in ("specs", "contracts"):   # every file, not only spec.md: nothing in the design escapes the lock
            d = self.p(sub)
            if d.is_dir():
                files += sorted(f for f in d.rglob("*") if f.is_file())
        return files

    def rel(self, p: Path) -> str:
        return p.relative_to(self.dir).as_posix()

    def lock_drift(self) -> list[str]:
        acc = self.state.get("accreditation") or {}
        lock = acc.get("lock") or {}
        if not lock:
            return ["lock missing from an approved design"] if acc.get("verdict") in ("approved", "conditional") else []
        drift = []
        current = {self.rel(f): f for f in self.design_files()}
        for rel, digest in lock.items():
            f = current.get(rel)
            if f is None:
                drift.append(f"{rel} (deleted)")
            elif sha256(f) != digest:
                drift.append(f"{rel} (modified)")
        for rel in current:
            if rel not in lock:
                drift.append(f"{rel} (added)")
        return drift

    def sprint_file(self, n: int) -> Path:
        return self.p(f"sprints/sprint-{n:02d}.md")

    def verification_file(self, n: int) -> Path:
        """Latest verification round: sprint-NN-verification.md, then -r2, -r3 ..."""
        best, best_round = self.p(f"reviews/sprint-{n:02d}-verification.md"), 1
        d = self.p("reviews")
        if d.is_dir():
            for f in d.glob(f"sprint-{n:02d}-verification-r*.md"):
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
    """project.md without anything between '<!--' and '-->', also where a browser would show it: a rule that
    someone meant to comment out must never count."""
    return re.sub(r"<!--.*?-->", "", read(ws.root / "project.md"), flags=re.DOTALL)


def project_setting(ws: Workspace, label: str) -> str | None:
    """Value of a '- <label>: value' line in project.md (comments ignored), or None."""
    pm = ws.root / "project.md"
    if not pm.is_file():
        return None
    m = re.search(r"^\s*[-*]\s*" + re.escape(label) + r"\s*:\s*\**([^\n*]+?)\**\s*$",
                  project_rules(ws), re.MULTILINE | re.IGNORECASE)
    return m.group(1).strip() if m and m.group(1).strip() else None


def append_ledger(c: Change, kind: str, text: str, ref: str | None = None) -> str:
    f = c.p("ledger.md")
    if not f.is_file():
        f.write_text(f"# Ledger: {c.id}\n\nAppend-only. Written by `specmaker ledger`. Do not edit entries; add a new one to supersede.\n\n", encoding="utf-8")
    n = len(re.findall(r"^- \*\*L-\d+\*\*", read(f), re.MULTILINE)) + 1
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"- **L-{n:03d}** `{kind.upper()}` {today()} [{c.phase}]" + (f" (re: {ref})" if ref else "") + f": {text}\n")
    return f"L-{n:03d}"


def active_sprint(c: Change) -> str | None:
    return next((n for n, s in c.state.get("sprints", {}).items() if s.get("status") == "active"), None)


def freeze_on(ws: Workspace) -> bool:
    return (project_setting(ws, "Sprint freeze") or "on").lower() not in ("off", "no", "false")
