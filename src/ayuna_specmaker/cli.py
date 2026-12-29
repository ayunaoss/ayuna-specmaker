"""specmaker - deterministic helper for the Ayuna specmaker skills.

The command line: argparse setup and dispatch to the cmd_* functions."""

from __future__ import annotations

import argparse
import sys
from typing import get_args

from .commands.approvers import cmd_approvers
from .commands.archive import cmd_archive
from .commands.ask import cmd_ask
from .commands.attempt import cmd_attempt
from .commands.audit import cmd_audit
from .commands.changes import cmd_amend, cmd_cr, cmd_impact
from .commands.lifecycle import cmd_list, cmd_new, cmd_phase, cmd_set
from .commands.records import cmd_coverage, cmd_export, cmd_ledger, cmd_roadmap, cmd_spec, cmd_system, cmd_trace
from .commands.setup import cmd_doctor, cmd_init
from .commands.sign import cmd_sign
from .commands.sprint import cmd_gates, cmd_sprint_start
from .commands.status import cmd_check, cmd_status
from .model.ledger import KINDS as LEDGER_KINDS
from .model.state import Kind
from .requests import OUTCOMES
from .util import DEFAULT_ROOT, PHASES, TRACKS, VERSION


def _accept(s: argparse.ArgumentParser, what: str) -> None:
    s.add_argument("--accept", nargs=2, action="append", metavar=("TYPE:NAME", "REASON"), help=f"the user accepts it: {what}")


def _ask_parsers(sub: argparse._SubParsersAction) -> None:
    ask = sub.add_parser("ask", help="check something and leave it for a person to sign")
    ask.add_argument("id")
    kinds = ask.add_subparsers(dest="action", required=True)

    def kind(name: str, text: str, accepts: str = "") -> argparse.ArgumentParser:
        s = kinds.add_parser(name, help=text)
        s.add_argument("--reason")
        if accepts:
            _accept(s, accepts)
        s.set_defaults(fn=cmd_ask)
        return s
    s = kind("design", "the design, the plan and the appetite", "weaker:<item>")
    s.add_argument("--wording-only", action="store_true", help="a wording fix of an approved design: no signed sprint runs again")
    s = kind("sprint", "a finished sprint", "gap:<scenario or test>, finding:<G1>, unchanged:<story>, security:no-gate, security:<file>: <line>, and for a spike weaker:<item>")
    s.add_argument("sprint", type=int, metavar="N")
    s = kind("request", "a decision on change requests")
    s.add_argument("requests", nargs="+", metavar="CR-NNN")
    s.add_argument("--outcome", required=True, choices=OUTCOMES)
    s.add_argument("--class", dest="cls", type=int, choices=[0, 1, 2, 3])
    s = kind("rewind", "take back code, after a backup")
    s.add_argument("--to", required=True, metavar="head|sprint:N|change")
    s.add_argument("--cr", dest="requests", nargs=1, metavar="CR-NNN", help="the change request it serves")
    s = kind("amend", "one more amendment than the limit allows")
    s.add_argument("--over-budget", action="store_true", required=True)
    s = kind("mode", "loosen the mode")
    s.add_argument("to", choices=["unsigned"])
    kind("baseline", "a new starting point, when the old one is gone from Git")
    kind("drop", "end a change that was signed or agreed", "unchanged:<file>")


def main(argv: list[str] | None = None) -> int:
    for out in (sys.stdout, sys.stderr):        # Git allows file names that aren't UTF-8
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="backslashreplace")
    p = argparse.ArgumentParser(prog="specmaker", description=__doc__.split("\n\n")[0])
    p.add_argument("--root", help=f"workspace directory (default: nearest ./{DEFAULT_ROOT} or $SPECMAKER_ROOT)")
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create the workspace and the AGENTS.md pointer (idempotent)")
    s.add_argument("--no-agents-md", action="store_true",
                   help="do not create or update the specmaker block in AGENTS.md / CLAUDE.md")
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("new", help="start a change")
    s.add_argument("id")
    s.add_argument("--title")
    s.add_argument("--track", choices=TRACKS, help="default: full; a spike is always lite, and a roadmap full")
    s.add_argument("--kind", choices=get_args(Kind),
                   help="default: code, or what --again or a row 'Spike: ...' says; docs: a design of code that exists; roadmap: ordered features for one idea; spike: an answer to one question")
    s.add_argument("--appetite", type=int, metavar="SPRINTS",
                   help="the most sprints this change is worth (default: what its row of the roadmap says, else 3 on the full track and 1 on lite)")
    s.add_argument("--again", action="store_true", help="start a dropped feature again, as <id>-2, with the kind it had")
    s.set_defaults(fn=cmd_new)
    s = sub.add_parser("list", help="list changes")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_list)
    s = sub.add_parser("status", help="phase, artifacts, lock and next step")
    s.add_argument("id", nargs="?")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("check", help="check a change: record system design backlog sprint:N all")
    s.add_argument("id")
    s.add_argument("what", nargs="*")
    s.add_argument("--prepare-review", action="store_true", help="with `design`: keep this version, list what changed, and name the reviewers")
    s.add_argument("--wording-only", action="store_true", help="with --prepare-review: a wording fix of an approved design")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("set", help="set title | track | kind | preset | appetite (sprints) | skip_specs | mode")
    s.add_argument("id")
    s.add_argument("key")
    s.add_argument("value")
    s.set_defaults(fn=cmd_set)
    s = sub.add_parser("phase", help="advance to the next phase if its entry gate passes")
    s.add_argument("id")
    s.add_argument("target", choices=PHASES)
    s.add_argument("--agreed", metavar="WORDS", help="lite, to sprint: the user agreed to the design and the plan in chat, in these words")
    _accept(s, "early-code:all, and with --agreed also weaker:<item>")
    s.set_defaults(fn=cmd_phase)
    s = sub.add_parser("amend", help="reopen an approved design, for an accepted request or after a rejection")
    s.add_argument("id")
    s.add_argument("--reason", required=True)
    s.add_argument("--cr", help="change request(s) decided as 'amend' that this amendment applies, comma-separated")
    s.add_argument("--to", choices=["propose", "ideate"], default="propose",
                   help="phase to return to: ideate when goals, scope or approach change, else propose")
    s.set_defaults(fn=cmd_amend)
    _ask_parsers(sub)
    s = sub.add_parser("sign", help="a PERSON approves or rejects what was asked")
    s.add_argument("id")
    s.add_argument("--by", help="signed: which approver, when a key has several names; unsigned: the user's name")
    x = s.add_mutually_exclusive_group()
    x.add_argument("--approve", action="store_true", help="unsigned mode only, after the user answered in chat")
    x.add_argument("--reject", metavar="REASON", help="unsigned mode only, after the user answered in chat")
    s.add_argument("--wrong", choices=["design", "plan", "code"], help="with --reject: what is wrong")
    s.add_argument("--code-read", action="store_true", help="with --approve: the user read the code of the M and L stories")
    s.set_defaults(fn=cmd_sign)
    s = sub.add_parser("cr", help="change requests: add | list")
    crsub = s.add_subparsers(dest="cr_action", required=True)
    x = crsub.add_parser("add", help="record a request (it is parked until triage)")
    x.add_argument("id")
    x.add_argument("--title", required=True)
    x.add_argument("--by", required=True, help="who asked")
    x.add_argument("--reason", help="why they need it")
    x.add_argument("--blocker", action="store_true", help="continuing would build something known to be wrong")
    x.set_defaults(fn=cmd_cr)
    x = crsub.add_parser("list", help="list requests and their status")
    x.add_argument("id")
    x.add_argument("--json", action="store_true")
    x.set_defaults(fn=cmd_cr)
    s = sub.add_parser("impact", help="changed requirements -> scenarios, stories, files, tests, sprints")
    s.add_argument("id")
    s.add_argument("--reqs", help="requirement IDs to analyse (default: changes since the last approval)")
    s.add_argument("--out", help="write markdown here (relative to the change dir)")
    s.add_argument("--confirm", metavar="WORDS", help="the user confirmed section 2 (Impact) of the record, in these words; nothing else is designed before")
    s.set_defaults(fn=cmd_impact)
    s = sub.add_parser("sprint-start", help="activate sprint N")
    s.add_argument("id")
    s.add_argument("n", type=int)
    _accept(s, "early-code:all")
    s.set_defaults(fn=cmd_sprint_start)
    s = sub.add_parser("gates", help="run the gates that apply to sprint N (project.md Quality Gates, or per component with a system map) and record evidence")
    s.add_argument("id")
    s.add_argument("n", type=int)
    s.add_argument("--timeout", type=int, default=1800)
    s.set_defaults(fn=cmd_gates)
    s = sub.add_parser("attempt", help="count failed attempts and hours on a story; says STOP at the limit (project.md)")
    s.add_argument("id")
    s.add_argument("target", help="story of the active sprint (S3), or gates, or verifier")
    x = s.add_mutually_exclusive_group()
    x.add_argument("--failed", metavar="WHAT", help="record a failed attempt: what was tried and what still fails")
    x.add_argument("--wait", metavar="WHAT", help="you must wait for a person: stops the story's clock until the next `attempt`")
    x.add_argument("--resume", metavar="DECISION", help="after a STOP: what the USER decided; the counts start again")
    s.set_defaults(fn=cmd_attempt)
    s = sub.add_parser("ledger", help="append to (or print) the change's decision ledger")
    s.add_argument("id")
    s.add_argument("text", nargs="*")
    s.add_argument("--kind", choices=LEDGER_KINDS, default="decision")
    s.add_argument("--ref", help="finding, requirement or story this entry is about")
    s.set_defaults(fn=cmd_ledger)
    s = sub.add_parser("export", help="export backlog as csv or json")
    s.add_argument("id")
    s.add_argument("--format", choices=["csv", "json"], default="csv")
    s.set_defaults(fn=cmd_export)
    s = sub.add_parser("trace", help="scenario -> story -> test matrix")
    s.add_argument("id")
    s.add_argument("--out", help="write markdown here (relative to the change dir)")
    s.add_argument("--strict", action="store_true", help="exit 1 when any scenario has no test")
    s.set_defaults(fn=cmd_trace)
    s = sub.add_parser("archive", help="update the master design with the change and archive it, or drop it")
    s.add_argument("id")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--dropped", metavar="REASON",
                   help="delete a draft that nobody signed or agreed (else: `ask <id> drop`), or mark an old record as dropped")
    _accept(s, "early-code:all")
    s.set_defaults(fn=cmd_archive)
    s = sub.add_parser("coverage", help="scenario -> test coverage across the master design")
    s.add_argument("--capability", help="limit to one capability path (and its children)")
    s.add_argument("--out", help="write markdown to this path")
    s.add_argument("--strict", action="store_true", help="exit 1 when any scenario has no test")
    s.set_defaults(fn=cmd_coverage)
    s = sub.add_parser("approvers", help="manage and check the allowed signers for signed decisions")
    asub = s.add_subparsers(dest="approvers_action", required=True)
    x = asub.add_parser("add", help="register an approver's SSH public key")
    x.add_argument("--principal", required=True, help="who signs, e.g. alex@example.com")
    x.add_argument("--name", required=True, help="the name that the design shows, e.g. \"Alex Doe\"")
    x.add_argument("--key", required=True, help="public key file (*.pub); hardware-backed sk keys recommended")
    x.add_argument("--file", help="allowed signers file to write (default: the one in use, else ~/.config/specmaker/)")
    x.set_defaults(fn=cmd_approvers)
    x = asub.add_parser("end", help="a lost key, or a person who left: it signs nothing any more, and old decisions still verify")
    x.add_argument("--principal", required=True)
    x.add_argument("--date", help="the first day without it, YYYY-MM-DD (default: today)")
    x.add_argument("--file", help="allowed signers file to change")
    x.set_defaults(fn=cmd_approvers)
    for name, hlp in (("list", "show approvers and their key types"),
                      ("check", "show OpenSSH version, the signers file in use and whether it is protected")):
        x = asub.add_parser(name, help=hlp)
        x.add_argument("--file", help="allowed signers file to inspect")
        x.set_defaults(fn=cmd_approvers)
    s = sub.add_parser("audit", help="check all decisions, and the code they cover; exit 1 on any problem")
    s.add_argument("id", nargs="?", help="only this change")
    s.add_argument("--base", metavar="REF", help="check a pull request that goes to this branch, e.g. origin/main (CI)")
    s.add_argument("--allowed-signers", metavar="FILE", help="the list of approvers to trust (CI, auditors: one that the agent can't change)")
    s.add_argument("--allow-unsigned", action="store_true", help="for trials: list unsigned decisions instead of failing")
    s.add_argument("--require-hardware", action="store_true", help="every signer must use a hardware-backed (sk-*) key")
    s.add_argument("--json", action="store_true")
    s.add_argument("--out", metavar="FILE", help="write the report to a file")
    s.set_defaults(fn=cmd_audit)
    s = sub.add_parser("spec", help="list the requirements of the master design, print one by ID, or lint the master (--lint)")
    s.add_argument("req", nargs="?")
    s.add_argument("--json", action="store_true")
    s.add_argument("--lint", action="store_true", help="lint docs/design/; exit 1 on errors")
    s.set_defaults(fn=cmd_spec)
    s = sub.add_parser("system", help="show the system map, lint it (--lint), or name the owner of paths (--owner)")
    s.add_argument("--change", help="show the map as it will be after this change")
    s.add_argument("--owner", nargs="+", metavar="PATH", help="print the component that owns each path")
    s.add_argument("--json", action="store_true")
    s.add_argument("--lint", action="store_true", help="lint the map against the area pages and files; exit 1 on errors")
    s.set_defaults(fn=cmd_system)
    s = sub.add_parser("roadmap", help="show progress toward the milestones in roadmap.md, or lint it (--lint)")
    s.add_argument("--json", action="store_true")
    s.add_argument("--lint", action="store_true", help="lint roadmap.md; exit 1 on errors")
    s.set_defaults(fn=cmd_roadmap)
    s = sub.add_parser("doctor", help="check the installation, workspace setup and reviewer isolation")
    s.add_argument("--json", action="store_true")
    s.add_argument("--isolation", choices=["start", "check"],
                   help="start: print a canary and the probe prompt; check: read the probe's answer")
    s.add_argument("--report", help="the probe's answer file (default: <workspace>/.isolation-probe.md)")
    s.set_defaults(fn=cmd_doctor)

    a = p.parse_args(argv)
    return a.fn(a)
