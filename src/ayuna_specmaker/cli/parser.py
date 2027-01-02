"""Every command with its options. Options come only after the command and are never shortened, so a command rule of a
tool that matches `specmaker sign` can't be passed by (design 11.4)."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import get_args

from ..model.ledger import KINDS as LEDGER_KINDS
from ..model.state import Kind
from ..requests import OUTCOMES
from ..setup.line import TOOLS
from ..util import DEFAULT_ROOT, PHASES, TRACKS, VERSION
from .approvers import cmd_approvers
from .archive import cmd_archive
from .ask import cmd_ask
from .attempt import cmd_attempt
from .audit import cmd_audit
from .changes import cmd_amend, cmd_cr, cmd_impact
from .check import cmd_check
from .complete import cmd_complete
from .design import cmd_design
from .doctor import cmd_doctor
from .gates import cmd_gates
from .lifecycle import cmd_new
from .next import cmd_guide, cmd_next
from .phase import cmd_phase
from .records import cmd_export, cmd_ledger, cmd_roadmap, cmd_trace
from .settings import cmd_set
from .setup import cmd_init
from .sign import cmd_sign
from .sprint import cmd_sprint_start
from .status import cmd_status
from .update import cmd_uninstall, cmd_update

Commands = argparse._SubParsersAction
Run = Callable[[argparse.Namespace], int]


def build() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="specmaker", description="specmaker: the checks and records of a spec-driven workflow", allow_abbrev=False)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    for group in (_setup, _approvers, _reading, _change, _ask, _sign, _requests, _sprint, _records, _design):
        group(sub)
    return p


def _command(sub: Commands, name: str, fn: Run, text: str, *ids: str) -> argparse.ArgumentParser:
    s = sub.add_parser(name, help=text, description=text, allow_abbrev=False)
    s.add_argument("--root", metavar="FOLDER", help=f"the workspace (default: the nearest ./{DEFAULT_ROOT}, or $SPECMAKER_ROOT)")
    for x in ids:
        s.add_argument(x)
    s.set_defaults(fn=fn)
    return s


def _group(sub: Commands, name: str, text: str, dest: str, *ids: str) -> Commands:
    """A command with commands of its own."""
    s = sub.add_parser(name, help=text, description=text, allow_abbrev=False)
    for x in ids:
        s.add_argument(x)
    return s.add_subparsers(dest=dest, required=True)


def _accept(s: argparse.ArgumentParser, what: str) -> None:
    s.add_argument("--accept", nargs=2, action="append", metavar=("TYPE:NAME", "REASON"), help=f"the user accepts it: {what}")


def _json(s: argparse.ArgumentParser) -> None:
    s.add_argument("--json", action="store_true")


def _setup(sub: Commands) -> None:
    s = _command(sub, "init", cmd_init, "a PERSON creates the workspace, the website and the files of the tools: skill, AGENTS.md block, command rules (idempotent)")
    s.add_argument("--tools", metavar="LIST", help=f"what the team uses: {','.join(TOOLS)} (default: those that project.md records)")
    s.add_argument("--design-project", metavar="NAME", help="the design is in another repository: the name of that project")
    s.add_argument("--repository", metavar="URL", help="where this project's repository is, or 'none yet' (default: what Git has as origin; asked for when it is missing)")
    s.add_argument("--design-repository", metavar="URL", help="with --design-project: where people and CI fetch it from; asked for when it is missing")
    s.add_argument("--project", metavar="NAME", help="with --design-project: this project's name, as `Project` in implementations.md there has it")
    s = _command(sub, "update", cmd_update, "a PERSON brings the skill, the blocks and the command rules to the installed version; shows each change and asks")
    s.add_argument("--repository", metavar="URL", help="where this project's repository is, or 'none yet' (default: what Git has as origin; asked for when it is missing)")
    _command(sub, "uninstall", cmd_uninstall, "a PERSON takes the skill, the blocks and the command rules out of the project; the record stays")
    s = _command(sub, "doctor", cmd_doctor, "check the installation, workspace setup and reviewer isolation")
    _json(s)
    s.add_argument("--isolation", choices=["start", "check"], help="start: print a canary and the probe prompt; check: read the probe's answer")
    s.add_argument("--report", help="the probe's answer file (default: <workspace>/.isolation-probe.md)")


def _approvers(sub: Commands) -> None:
    kinds = _group(sub, "approvers", "manage and check the allowed signers for signed decisions", "approvers_action")
    s = _command(kinds, "add", cmd_approvers, "a PERSON registers their SSH key, or makes one; asks for what the options don't say")
    s.add_argument("--principal", help="who signs, e.g. alex@example.com")
    s.add_argument("--name", help="the name that the design shows, e.g. \"Alex Doe\"")
    s.add_argument("--key", help="public key file (*.pub); without it you choose the key you have, or a new one is made")
    s.add_argument("--file", help="allowed signers file to write (default: the one in use, else ~/.config/specmaker/)")
    s = _command(kinds, "end", cmd_approvers, "a lost key, or a person who left: it signs nothing any more, and old decisions still verify")
    s.add_argument("--principal", required=True)
    s.add_argument("--date", help="the first day without it, YYYY-MM-DD (default: today)")
    s.add_argument("--file", help="allowed signers file to change")
    for name, text in (("list", "show approvers and their key types"),
                       ("check", "show OpenSSH version, the signers file in use and whether it is protected")):
        s = _command(kinds, name, cmd_approvers, text)
        s.add_argument("--file", help="allowed signers file to inspect")


def _reading(sub: Commands) -> None:
    s = _command(sub, "next", cmd_next, "what to do now, with the rules, the guide and, in a sprint, the work packet for it; without an ID the active "
                                        "changes and what is free to start")
    s.add_argument("id", nargs="?")
    s.add_argument("--brief", action="store_true", help="without the guide")
    s.add_argument("--done", nargs="+", metavar="TASK", help="these tasks of the current story are finished and passing: tick and log them")
    s = _command(sub, "guide", cmd_guide, "print the guide of a phase or topic, or an empty form; without a name, list them")
    s.add_argument("topic", nargs="?")
    s = _command(sub, "status", cmd_status, "phase, artifacts, lock and next step of a change; without an ID, of all")
    s.add_argument("id", nargs="?")
    _json(s)
    s = _command(sub, "audit", cmd_audit, "check all decisions, and the code they cover; exit 1 on any problem")
    s.add_argument("id", nargs="?", help="only this change")
    s.add_argument("--with", dest="others", action="append", metavar="CHECKOUT", help="several repositories: compare with this checkout too; repeat it for each")
    s.add_argument("--base", metavar="REF", help="check a pull request that goes to this branch, e.g. origin/main (CI)")
    s.add_argument("--allowed-signers", metavar="FILE", help="the list of approvers to trust (CI, auditors: one that the agent can't change)")
    s.add_argument("--allow-unsigned", action="store_true", help="for trials: list unsigned decisions instead of failing")
    s.add_argument("--require-hardware", action="store_true", help="every signer must use a hardware-backed (sk-*) key")
    _json(s)
    s.add_argument("--out", metavar="FILE", help="write the report to a file")


def _change(sub: Commands) -> None:
    s = _command(sub, "new", cmd_new, "start a change", "id")
    s.add_argument("--title")
    s.add_argument("--track", choices=TRACKS, help="default: full; a spike is always lite, and a roadmap full")
    s.add_argument("--kind", choices=get_args(Kind),
                   help="default: code, or what --again or a row 'Spike: ...' says; docs: a design of code that exists; roadmap: ordered "
                        "features for one idea; spike: an answer to one question")
    s.add_argument("--appetite", type=int, metavar="SPRINTS",
                   help="the most sprints this change is worth (default: what its row of the roadmap says, else 3 on the full track and 1 on lite)")
    s.add_argument("--again", action="store_true", help="start a dropped feature again, as <id>-2, with the kind it had")
    s = _command(sub, "check", cmd_check, "check a change: record system design backlog sprint:N all", "id")
    s.add_argument("what", nargs="*")
    s.add_argument("--prepare-review", action="store_true", help="keep this version of the design, list what changed, and write the instructions of the "
                                                                 "reviewers; when their reports are there, say what is still open")
    s.add_argument("--lenses", metavar="A,B", help="with --prepare-review, in ideate: more reviewers for a risky idea, such as cost-scale,ux")
    s.add_argument("--wording-only", action="store_true", help="with --prepare-review: the edit since the last review, or since the approval, is about the wording alone")
    s.add_argument("--one-more", metavar="WORDS", help="with --prepare-review, after three rounds: the user wants one more round, in these words")
    _json(s)
    s = _command(sub, "complete", cmd_complete, "in the project of the design: record what another project has built and signed")
    s.add_argument("--from", dest="source", required=True, metavar="CHECKOUT", help="a checkout of the project that built it")
    _command(sub, "set", cmd_set, "set title | track | kind | preset | appetite (sprints) | skip_specs | mode", "id", "key", "value")
    s = _command(sub, "phase", cmd_phase, "advance to the next phase if its entry gate passes", "id")
    s.add_argument("target", choices=PHASES)
    s.add_argument("--agreed", metavar="WORDS", help="lite, to sprint: the user agreed to the design and the plan in chat, in these words")
    s.add_argument("--back", metavar="WORDS", help="to propose or ideate, before the approval: the user sends the design back, in these words, and the rounds of review count anew")
    _accept(s, "early-code:all, and with --agreed also weaker:<item>")
    s = _command(sub, "archive", cmd_archive, "update the master design with the change and archive it, or drop it", "id")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--dropped", metavar="REASON",
                   help="delete a draft that nobody signed or agreed (else: `ask <id> drop`), or mark an old record as dropped")
    _accept(s, "early-code:all")


def _ask(sub: Commands) -> None:
    kinds = _group(sub, "ask", "check something and leave it for a person to sign", "action", "id")

    def kind(name: str, text: str, accepts: str = "") -> argparse.ArgumentParser:
        s = _command(kinds, name, cmd_ask, text)
        s.add_argument("--reason")
        if accepts:
            _accept(s, accepts)
        return s
    s = kind("design", "the design, the plan and the appetite", "weaker:<item>")
    s.add_argument("--wording-only", action="store_true", help="a wording fix of an approved design: no signed sprint runs again")
    s = kind("sprint", "a finished sprint", "gap:<scenario or test>, finding:<G1>, unchanged:<story>, security:no-gate, security:<file>: <line>, "
                                            "and for a spike weaker:<item>")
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


def _sign(sub: Commands) -> None:
    s = _command(sub, "sign", cmd_sign, "a PERSON approves or rejects what was asked", "id")
    s.add_argument("--by", help="signed: which approver, when a key has several names; unsigned: the user's name")
    x = s.add_mutually_exclusive_group()
    x.add_argument("--approve", action="store_true", help="unsigned mode only, after the user answered in chat")
    x.add_argument("--reject", metavar="REASON", help="unsigned mode only, after the user answered in chat")
    s.add_argument("--wrong", choices=["design", "plan", "code"], help="with --reject: what is wrong")
    s.add_argument("--code-read", action="store_true", help="with --approve: the user read the code of the M and L stories")


def _requests(sub: Commands) -> None:
    kinds = _group(sub, "cr", "change requests: add | list", "cr_action")
    s = _command(kinds, "add", cmd_cr, "record a request (it is parked until triage)", "id")
    s.add_argument("--title", required=True)
    s.add_argument("--by", required=True, help="who asked")
    s.add_argument("--reason", help="why they need it")
    s.add_argument("--blocker", action="store_true", help="continuing would build something known to be wrong")
    s = _command(kinds, "list", cmd_cr, "list requests and their status", "id")
    _json(s)
    s = _command(sub, "impact", cmd_impact, "changed requirements -> scenarios, stories, files, tests, sprints", "id")
    s.add_argument("--reqs", help="requirement IDs to analyse (default: changes since the last approval)")
    s.add_argument("--out", help="write markdown here (relative to the change dir)")
    s.add_argument("--confirm", metavar="WORDS", help="the user confirmed section 2 (Impact) of the record, in these words; nothing else is designed before")
    s = _command(sub, "amend", cmd_amend, "reopen an approved design, for an accepted request or after a rejection", "id")
    s.add_argument("--reason", required=True)
    s.add_argument("--cr", help="change request(s) decided as 'amend' that this amendment applies, comma-separated")
    s.add_argument("--to", choices=["propose", "ideate"], default="propose",
                   help="phase to return to: ideate when goals, scope or approach change, else propose")


def _sprint(sub: Commands) -> None:
    s = _command(sub, "sprint-start", cmd_sprint_start, "activate sprint N", "id")
    s.add_argument("n", type=int, metavar="N")
    _accept(s, "early-code:all")
    s = _command(sub, "gates", cmd_gates, "run the gates that apply to sprint N (project.md Quality Gates, or the own gates of the components it touches) "
                                          "and record evidence", "id")
    s.add_argument("n", type=int, metavar="N")
    s.add_argument("--timeout", type=int, default=1800)
    s = _command(sub, "attempt", cmd_attempt, "count failed attempts and hours on a story; says STOP after 3 failed attempts or 6 hours", "id")
    s.add_argument("target", help="story of the active sprint (S3), or gates, or verifier")
    x = s.add_mutually_exclusive_group()
    x.add_argument("--failed", metavar="WHAT", help="record a failed attempt: what was tried and what still fails")
    x.add_argument("--wait", metavar="WHAT", help="you must wait for a person: stops the story's clock until the next `attempt`")
    x.add_argument("--resume", metavar="DECISION", help="after a STOP: what the USER decided; the counts start again")


def _records(sub: Commands) -> None:
    s = _command(sub, "ledger", cmd_ledger, "append to (or print) the change's decision ledger", "id")
    s.add_argument("text", nargs="*")
    s.add_argument("--kind", choices=LEDGER_KINDS, default="decision")
    s.add_argument("--ref", help="finding, requirement or story this entry is about")
    s = _command(sub, "export", cmd_export, "export backlog as csv or json", "id")
    s.add_argument("--format", choices=["csv", "json"], default="csv")
    s = _command(sub, "trace", cmd_trace, "scenario -> story -> test matrix of a change; without an ID, scenario -> test of the master design")
    s.add_argument("id", nargs="?")
    s.add_argument("--capability", metavar="PATH", help="without an ID: only this capability and those below it")
    s.add_argument("--out", metavar="FILE", help="write markdown to a file in the project (with an ID: relative to the change folder)")
    s.add_argument("--strict", action="store_true", help="exit 1 when any scenario has no test")


def _design(sub: Commands) -> None:
    s = _command(sub, "design", cmd_design, "list the requirements of the master design, print one block, check it, or show its components")
    s.add_argument("block", nargs="?", help="a requirement's ID, a component's name or a heading; <page>#<block> when several pages have it")
    s.add_argument("--lint", action="store_true", help="check docs/design/, the system map and the website's lists; exit 1 on errors")
    s.add_argument("--map", action="store_true", help="show the components")
    s.add_argument("--from", dest="source", metavar="CHECKOUT", help="in a project whose design is in another repository: take in the signed design from a checkout of it")
    s.add_argument("--repository", nargs="?", const="HEAD", metavar="COMMIT", help="print the URL of the repository with the design, as project.md of this commit has it; nothing when the design is here")
    s.add_argument("--projects", action="store_true", help="show where the code of the other projects is checked out here ($SPECMAKER_PROJECTS)")
    s.add_argument("--owner", nargs="+", metavar="PATH", help="print the component that owns each path")
    s.add_argument("--change", metavar="ID", help="with --map or --owner: as it will be after this change")
    _json(s)
    s = _command(sub, "roadmap", cmd_roadmap, "show progress toward the milestones in roadmap.md, or lint it (--lint)")
    _json(s)
    s.add_argument("--lint", action="store_true", help="lint roadmap.md; exit 1 on errors")
