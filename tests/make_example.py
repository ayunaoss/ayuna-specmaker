"""Writes examples/acme-notes by running its two changes through the real commands, with a fixed clock.

    uv run python tests/make_example.py [<folder>]      (default: examples/acme-notes itself)

The texts (records, reports, sprint files, code) come from the example as it is. What the script of specmaker writes is
made again: state, ledger, statements, gate records, lists for reviewers, traces and the master design. Run it after a
change of a format, and read the diff. tests/test_lifecycle.py checks that the example still matches."""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

CONFIRMED = {"baseline-session": "Right, nothing but the description changes.",
             "idle-session-timeout": "Yes. Support knows that everyone signs in again after the release."}
NO_SCANNER = ("--accept", "security:no-gate", "the package has no dependency to scan; the platform team adds the scanner in December")
EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "acme-notes"
BASE, IDLE = "baseline-session", "idle-session-timeout"
BY = ("--by", "Alex Chen")
clock = dt.datetime(2026, 10, 2, 10, 0)


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return clock.astimezone(tz) if tz else clock


class Day(dt.date):
    @classmethod
    def today(cls):
        return clock.date()


OLD_SESSION = '''"""Session store for Acme Notes.

Implements notes-api/identity/session: SESS-01 (creation), SESS-02 (validity).
"""

import secrets


class SessionExpired(Exception):
    """Raised when a token is no longer valid. `reason` is the API error code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, str] = {}

    def create(self, user_id: str) -> str:
        """SESS-01: a successful sign-in returns a new opaque token."""
        token = secrets.token_urlsafe(32)
        self._sessions[token] = user_id
        return token

    def validate(self, token: str) -> str:
        if token not in self._sessions:
            raise SessionExpired("session_invalid")
        return self._sessions[token]

    def sign_out(self, token: str) -> None:
        self._sessions.pop(token, None)
'''


def cut(text: str, start: str, end: str) -> str:
    a = text.index(start)
    return text[:a] + text[text.index(end, a):]


class Story:
    """The project while its story is told, and the texts of the finished example."""

    def __init__(self, work: Path) -> None:
        self.w, self.src = work, EXAMPLE

    def text(self, rel: str) -> str:
        return (self.src / rel).read_text()

    def write(self, rel: str, text: str) -> None:
        f = self.w / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def at(self, day: int, hour: int, minute: int = 0, month: int = 11) -> None:
        global clock
        clock = dt.datetime(2026, month, day, hour, minute)
        os.environ["GIT_AUTHOR_DATE"] = os.environ["GIT_COMMITTER_DATE"] = clock.astimezone().isoformat()

    def sh(self, *cmd: str) -> None:
        subprocess.run(cmd, cwd=self.w, check=True, capture_output=True)

    def commit(self, message: str) -> None:
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-qm", message)

    def run(self, *args: str, say: str = "") -> str:
        """One command, in this process: that way the clock can be set."""
        import contextlib
        import io

        from ayuna_specmaker.cli.main import main
        out = io.StringIO()
        stdin, sys.stdin = sys.stdin, io.StringIO(say)
        try:
            with contextlib.chdir(self.w), contextlib.redirect_stdout(out):
                code = main(list(args))
        finally:
            sys.stdin = stdin
        if code:
            raise SystemExit(f"specmaker {' '.join(args)}\n{out.getvalue()}")
        return out.getvalue()

    def archived(self, cid: str) -> str:
        return next(f"specmaker/archive/{f.name}" for f in (self.src / "specmaker/archive").iterdir() if f.name.endswith(cid))

    def setup(self) -> str:
        """The part of project.md that records the version line and the tools."""
        return re.search(r"(?s)## Specmaker\n.*?(?=\n## |\Z)", (self.w / "specmaker/project.md").read_text())[0].strip()

    def file(self, cid: str, name: str, change=lambda text: text) -> None:
        self.write(f"specmaker/changes/{cid}/{name}", change(self.text(f"{self.archived(cid)}/{name}")))

    def record(self, cid: str, until: int = 8) -> None:
        """The text of the finished record below the header that the script wrote; the first sections in ideate."""
        rel = f"docs/design/decisions/{cid}.md"
        head = (self.w / rel).read_text().split("\n## ")[0]
        body = self.text(rel).split("\n## ", 1)[1]
        problem = re.search(r"(?s)\n### Problem\n.*?(?=\n### )", body)
        self.write(rel, f"{head}\n## 1. Why\n{problem[0]}\n## 2. {body.split('\n## 2. ')[1].split('\n## 3. ')[0]}")
        if not self.confirmed(cid):
            self.run("impact", cid, "--confirm", CONFIRMED[cid])
        if until < 8:
            names = ("6. Decisions", "7. Build", "8. Changes to the design")
            body = body[:body.index("\n## 6.")] + "".join(f"\n## {x}\n" for x in names)
        self.write(rel, f"{head}\n## {body}")

    def confirmed(self, cid: str) -> bool:
        f = self.w / f"specmaker/changes/{cid}/ledger.md"
        return f.is_file() and "CONFIRMED" in f.read_text()

    def review(self, cid: str, *extra: str) -> None:
        out = self.run("check", cid, "design", "--prepare-review")
        version = re.search(r"^- Version: (\w+)|version (\w+)", out, re.MULTILINE)
        for name in [*re.findall(r"-> reviews/(\S+)", out), *extra]:
            self.file(cid, f"reviews/{name}", lambda t: re.sub(r"(?m)^- Version: \w+$", f"- Version: {version[1] or version[2]}", t))

    def decide(self, cid: str, *ask: str, read: bool = False) -> None:
        self.run("ask", cid, *ask)
        self.commit(f"{cid}: ready to decide")
        self.run("sign", cid, "--approve", *BY, *(["--code-read"] if read else []))
        self.commit(f"{cid}: {ask[0]} approved")


def baseline(s: Story) -> None:
    s.at(2, 10, month=10)
    for f in (".gitignore", "README.md", "src/notes/__init__.py"):
        s.write(f, s.text(f))
    s.write("src/notes/session.py", OLD_SESSION)
    tests = cut(cut(s.text("tests/test_session.py"), "class FakeClock", "class SessionTests"), "    def test_absolute", "if __name__")
    tests = cut(tests, "    def test_active", "    def test_sign_out").replace("from datetime import UTC, datetime, timedelta\n", "")
    tests = tests.replace("        self.clock = FakeClock()\n        self.store = SessionStore(clock=self.clock)", "        self.store = SessionStore()")
    s.write("tests/test_session.py", tests.rstrip().replace("\nif __name__", "\n\nif __name__") + "\n")
    s.commit("Acme Notes")
    s.at(2, 11, month=10)
    s.run("init", "--tools", "opencode", "--repository", "https://git.example.com/acme/notes.git", say="y\n" * 9)
    rules = "\n".join(ln for ln in s.text("specmaker/project.md").splitlines() if "(retro idle-session-timeout)" not in ln)
    rules = re.sub(r"(?s)\n## Specmaker\n.*?(?=\n## |\Z)", "", rules)       # `init` has just written this part
    s.write("specmaker/project.md", rules.rstrip() + "\n\n" + s.setup() + "\n")
    s.write("docs/index.md", s.text("docs/index.md").split("<!-- specmaker:start -->")[0]
            + "<!-- specmaker:start -->" + (s.w / "docs/index.md").read_text().split("<!-- specmaker:start -->")[1])
    s.run("update", say="y\n" * 9)              # decisions are unsigned here, which changes one command rule
    s.commit("specmaker: workspace")
    s.sh("git", "checkout", "-qb", BASE)
    s.run("new", BASE, "--title", "Describe sessions as they are", "--track", "lite", "--kind", "docs")
    s.record(BASE)
    s.run("phase", BASE, "accredit")
    s.review(BASE)
    s.at(2, 14, month=10)
    s.decide(BASE, "design")
    s.run("phase", BASE, "retro")
    s.file(BASE, "retro.md")
    s.commit(f"{BASE}: retro")
    s.run("archive", BASE)
    s.commit(f"{BASE}: archive")
    s.sh("git", "checkout", "-q", "main")
    s.sh("git", "merge", "-q", "--no-ff", "-m", f"Merge {BASE}", BASE)


LEDGER = [
    ("decision", "", "Idle timeout is 30 minutes, matching the laptop screen-lock policy; security (Dana) confirmed. Absolute lifetime 12 hours."),
    ("decision", "", "Keep server-side session records; self-expiring signed tokens rejected (dependency rule, sign-out still needs state)."),
    ("kept", "accredit-r1-challenger#G1", "Dana: a copied token that a script keeps using is the case we worry about most, so the total limit stays."),
    ("declined", "accredit-r2-comprehension#G1", ("Precedence (lifetime before idle) stays only in the flow \"Validating a token\": both reasons "
     "trigger the same client action (sign in again). Revisit if a client ever branches on the code.")),
    ("declined", "accredit-r2-consistency#G1", "The same finding as accredit-r2-comprehension#G1, with the same reason (L-005)."),
    ("answer", "accredit-r2-comprehension#Q1", ("Yes: the HTTP layer forwards SessionExpired.reason verbatim into the 401 body "
     "(src/notes/http.py in the main product; not part of this example).")),
    ("answer", "accredit-r2-comprehension#paraphrase", "Yes, that is what I meant."),
]


def ledger(s: Story, *numbers: int) -> None:
    for kind, ref, text in (LEDGER[n - 1] for n in numbers):
        s.run("ledger", IDLE, "--kind", kind, *(["--ref", ref] if ref else []), text)


def idle(s: Story) -> None:
    s.at(3, 9, 12)
    s.sh("git", "checkout", "-qb", IDLE)
    s.run("new", IDLE, "--title", "Idle session timeout", "--track", "full")
    ledger(s, 1, 2)
    s.record(IDLE, until=5)
    s.at(3, 16, 40)
    s.review(IDLE)
    ledger(s, 3)
    s.run("phase", IDLE, "propose")
    s.record(IDLE)
    s.at(5, 17, 5)
    s.run("phase", IDLE, "accredit")
    s.review(IDLE, "accredit-r2-comprehension.md")
    s.at(6, 15, 30)
    ledger(s, 4, 5, 6, 7)
    s.run("phase", IDLE, "scrum")
    s.file(IDLE, "backlog.md", lambda t: t.replace("- [x]", "- [ ]"))
    s.at(6, 18, 20)
    s.decide(IDLE, "design")
    s.run("phase", IDLE, "sprint")
    session, tests = s.text("src/notes/session.py"), s.text("tests/test_session.py")
    first = cut(cut(session, "ABSOLUTE_LIFETIME = ", "\n\nclass SessionExpired"), "        if now - session.created_at", "        if now - session.last_seen")
    first = first.replace(", SESS-02 (idle validity),\nSESS-03 (absolute lifetime). See", ", SESS-02 (idle validity).\nSee")
    build(s, 1, 10, 17, {"src/notes/clock.py": s.text("src/notes/clock.py"), "src/notes/session.py": first,
                         "tests/test_session.py": cut(tests, "    def test_absolute", "if __name__").replace("\n\nif __name__", "\n\n\nif __name__")},
          lambda t: re.sub(r"- \[x\] (T2\.)", r"- [ ] \1", t), *NO_SCANNER)
    build(s, 2, 12, 16, {"src/notes/session.py": session, "tests/test_session.py": tests}, lambda t: t, *NO_SCANNER,
          "--accept", "finding:G1", "a follow-up test for the last step of SESS-02.3 goes to the next change that touches sessions")
    s.run("phase", IDLE, "retro")
    s.at(13, 10)
    s.file(IDLE, "retro.md", with_facts(s.w / f"specmaker/changes/{IDLE}/retro.md"))
    rules = re.sub(r"(?s)\n## Specmaker\n.*?(?=\n## |\Z)", "", s.text("specmaker/project.md"))
    s.write("specmaker/project.md", rules.rstrip() + "\n\n" + s.setup() + "\n")
    s.commit(f"{IDLE}: retro")
    s.run("archive", IDLE)
    s.commit(f"{IDLE}: archive")


def with_facts(written: Path):
    """The judgements of the finished retro, with the facts that `phase retro` wrote."""
    new = written.read_text()
    facts, changes = new[new.index("## Metrics"):new.index("- Stories sized wrong")], new[new.index("## Changes to the Master"):]
    return lambda t: t[:t.index("## Metrics")] + facts + t[t.index("- Stories sized wrong"):t.index("## Changes to the Master")] + changes


def build(s: Story, n: int, day: int, hour: int, code: dict[str, str], ticks, *accept: str) -> None:
    s.at(day, 9, 30)
    s.run("sprint-start", IDLE, str(n))
    for f, text in code.items():
        s.write(f, text)
    s.file(IDLE, f"sprints/sprint-0{n}.md")
    s.file(IDLE, "backlog.md", ticks)
    s.commit(f"{IDLE}: sprint {n}")
    s.at(day, hour, 10)
    seen = re.search(r"^Code: (\w+)", s.run("gates", IDLE, str(n)), re.MULTILINE)[1]
    s.file(IDLE, f"reviews/sprint-0{n}-verification.md", lambda t: re.sub(r"(?m)^- Code: \w+$", f"- Code: {seen}", t))
    s.at(day, hour, 45)
    s.decide(IDLE, "sprint", str(n), *accept, read=n == 1)


def make(target: Path) -> None:
    from ayuna_specmaker import sizing, util
    from ayuna_specmaker.cli import sign
    util._dt, sizing.datetime = SimpleNamespace(datetime=Clock, date=Day), Clock
    sign.agents_around = list                       # whoever runs this script isn't part of the story
    os.environ.update(TZ="Asia/Kolkata", PATH=f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}",
                      GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    time.tzset()
    with tempfile.TemporaryDirectory(prefix="specmaker-make-") as tmp:
        s = Story(Path(tmp) / "acme-notes")
        s.w.mkdir()
        s.sh("git", "init", "-qb", "main")
        s.sh("git", "config", "user.name", "Alex Chen")
        s.sh("git", "config", "user.email", "alex@example.com")
        baseline(s)
        idle(s)
        s.run("audit", "--allow-unsigned")
        files = subprocess.run(["git", "ls-files", "-z"], cwd=s.w, check=True, capture_output=True, text=True).stdout.split("\0")
        if target.exists():
            shutil.rmtree(target)
        for f in filter(None, files):
            (target / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(s.w / f, target / f)


if __name__ == "__main__":
    make(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXAMPLE)
