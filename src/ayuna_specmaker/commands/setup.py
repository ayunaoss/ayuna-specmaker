"""Commands: init, approvers, verify, doctor."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import uuid
from pathlib import Path

from ..approvals import (
    MIN_OPENSSH,
    SIG_NAMESPACE,
    check_approvals,
    decision_records,
    openssh_version,
    parse_signers,
    project_gate_mode,
    require_openssh,
    signers_candidates,
    signers_file,
    writable_by_me,
)
from ..doctor import (
    CANARY_RE,
    INSTRUCTION_FILES,
    doctor_checks,
    probe_answer_file,
    probe_state_file,
    write_agents_block,
)
from ..files import ws_rel
from ..git.states import NoComparison, Repo
from ..model.attempts import archived_changes
from ..model.blocks import README, read_page, write_page
from ..model.design_files import lock_drift
from ..model.header import read_head
from ..model.master import new_readme, page_files
from ..model.oldrecords import OLD_FILE, list_old, never_built, save_old
from ..model.record import record_ids, record_path
from ..util import DEFAULT_ROOT, STATE_FILE, TEMPLATES, Report, die, now, read
from ..workspace import Change, Workspace, git_z


def cmd_init(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root, must_exist=False) if a.root else Workspace(Path.cwd().resolve() / DEFAULT_ROOT)
    foreign = foreign_files(ws)
    if foreign:
        die("docs/design/ holds files that are not in specmaker's format:\n  " + "\n  ".join(foreign)
            + "\nmove them to another folder, or name them to the agent so that a change brings them into the master; "
              "nothing was created")
    # a list that an interrupted run didn't write is written now
    again = record_ids(ws) and not (ws.root / OLD_FILE).exists() and not ws.change_ids() and not archived_changes(ws)
    if again:
        check_on_main(ws)
    for d in (ws.changes, ws.archive):
        d.mkdir(parents=True, exist_ok=True)
        keep = d / ".gitkeep"
        if not any(d.iterdir()):
            keep.touch()
    if again:
        start_again(ws)
    pm = ws.root / "project.md"
    if pm.exists():
        print(f"kept    {pm.relative_to(ws.project)} (already exists)")
    else:
        shutil.copyfile(TEMPLATES / "project.md", pm)
        print(f"created {pm.relative_to(ws.project)}")
    readme = ws.design / README
    if readme.exists():
        print(f"kept    {readme.relative_to(ws.project)} (already exists)")
    else:
        readme.parent.mkdir(parents=True, exist_ok=True)
        readme.write_text(write_page(README, new_readme(ws)), encoding="utf-8")
        print(f"created {readme.relative_to(ws.project)}")
    if again:
        print("next: fill in project.md again (stack, rules, gates), with the master as the starting proposal")
    if not a.no_agents_md:
        print(write_agents_block(ws))
    if project_gate_mode(ws) == "signed":
        if openssh_version() is None or (openssh_version() or (0, 0)) < MIN_OPENSSH:
            print("WARNING: human gates are 'signed' and need OpenSSH 8.1+ (ssh-keygen -Y); install openssh-client")
        if signers_file() is None:
            print("next: each approver registers a key once:  approvers add --principal <you@example.com> "
                  "--key ~/.ssh/id_ed25519_sk.pub")
    print(f"workspace ready at {ws.root}")
    return 0


def foreign_files(ws: Workspace) -> list[str]:
    """Files in docs/design/ that specmaker can't read. Hidden files don't count."""
    pages, out = page_files(ws), []
    for f in sorted(ws.design.rglob("*")):
        rel = f.relative_to(ws.design)
        if f.is_dir() or any(part.startswith(".") for part in rel.parts):
            continue
        path = rel.as_posix()
        try:
            read(f)
        except UnicodeDecodeError:
            out.append(f"{f.relative_to(ws.project).as_posix()}: is not UTF-8 text")
            continue
        if path in pages:
            odd = read_page(path, read(f))[1]
        elif path.startswith("decisions/") and f.stem in record_ids(ws) and f == record_path(ws, f.stem):
            odd = [] if read_head(read(f))[1] else [(1, "its header is not as the script writes it")]
        else:
            odd = [(0, "no page or record of the master design")]
        if odd:
            out.append(f"{f.relative_to(ws.project).as_posix()}" + (f" line {odd[0][0]}" if odd[0][0] else "") + f": {odd[0][1]}")
    return out


def check_on_main(ws: Workspace) -> None:
    """Records count as history only when main has them, just as they are here."""
    try:
        repo = Repo(ws)
        main, now = repo.files(repo.main()), repo.files_on_disk()
    except NoComparison as e:
        die(f"docs/design/ has records of a former workspace, and they can't be compared with main: {e}")
    paths = [record_path(ws, cid).relative_to(ws.project).as_posix() for cid in record_ids(ws)]
    if new := [p for p in paths if main.get(p) != now.get(p)]:
        die("these records are not on main as they are here, so they can't be taken as history:\n  " + "\n  ".join(new)
            + "\nbring them to main first, or remove them; nothing was created")


def start_again(ws: Workspace) -> None:
    """The former workspace is gone, and with it the proof. The records that are there become the list of old ones."""
    entries = list_old(ws)
    save_old(ws, entries)
    print(f"created {(ws.root / OLD_FILE).relative_to(ws.project)}: {len(entries)} record(s) of a former workspace. Their "
          f"approvals can't be checked here; Git history may still hold them")
    for cid in never_built(ws):
        print(f"never built: {cid} ({entries[cid]['status']}). Ask the user: drop it (`archive {cid} --dropped \"<reason>\"`) "
              f"or start it again (`new {cid} --again`)")


def cmd_approvers(a: argparse.Namespace) -> int:
    v = openssh_version()
    if a.approvers_action == "add":
        require_openssh()
        pub = Path(a.key).expanduser()
        if not pub.is_file():
            die(f"{pub} does not exist")
        parts = read(pub).split()
        if not pub.name.endswith(".pub") or len(parts) < 2 or not parts[0].startswith(("ssh-", "sk-", "ecdsa-")):
            die("--key must be a public key file (*.pub), never the private key")
        if not re.fullmatch(r"[^\s,\"]+", a.principal):
            die("--principal must be a single token without spaces or commas, e.g. alex@example.com")
        target = Path(a.file).expanduser() if a.file else (signers_file() or signers_candidates()[-1])
        line = f'{a.principal} namespaces="{SIG_NAMESPACE}" {parts[0]} {parts[1]}'
        existing = read(target) if target.is_file() else ""
        if line in existing:
            print(f"already present in {target}")
            return 0
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as fh:
                fh.write(("" if not existing or existing.endswith("\n") else "\n") + line + "\n")
        except PermissionError:
            die(f"{target} is not writable by you (good: it is protected). A person, not the agent, adds the line "
                f"as an administrator:\n\n"
                f"    echo '{line}' | sudo tee -a {target}")
        print(f"added {a.principal} ({parts[0]}) to {target}")
        if writable_by_me(target):
            print("This file is writable by your user, so an agent running as you could add its own key. A person, "
                  "not the agent, protects it:\n"
                  f"    sudo install -d -m 755 /etc/specmaker && sudo install -m 644 {target} /etc/specmaker/allowed_signers\n"
                  "and keep the authoritative copy in CI (verify --require-signed).")
        return 0
    sf = Path(a.file).expanduser() if a.file else signers_file()
    print(f"OpenSSH: {'.'.join(map(str, v)) if v else 'not found'} (need {MIN_OPENSSH[0]}.{MIN_OPENSSH[1]}+)")
    print("search order: " + ", ".join(str(p) for p in signers_candidates()))
    if sf is None or not sf.is_file():
        print("allowed signers: none found")
        return 1 if a.approvers_action == "check" else 0
    w = writable_by_me(sf)
    print(f"allowed signers: {sf}  [{'USER-WRITABLE (' + ', '.join(w[:2]) + ')' if w else 'PROTECTED'}]")
    for principal, ktype, _ in parse_signers(sf):
        print(f"  {principal:32s} {ktype:28s} {'hardware-backed' if ktype.startswith('sk-') else 'software key'}")
    if a.approvers_action == "check" and w:
        print("a person, not the agent, protects it: sudo install -d -m 755 /etc/specmaker && "
              f"sudo install -m 644 {sf} /etc/specmaker/allowed_signers  (then remove the user copy)")
    return 0


def cmd_verify(a: argparse.Namespace) -> int:
    """Verify signed human decisions of active and archived changes (for CI). Exit 1 on any problem."""
    if a.allowed_signers:
        os.environ["SPECMAKER_ALLOWED_SIGNERS"] = a.allowed_signers
    require_openssh()
    ws = Workspace.locate(a.root)
    changes = [ws.change(cid) for cid in ws.change_ids()]
    if ws.archive.is_dir():
        changes += [Change(ws, d) for d in sorted(ws.archive.iterdir()) if (d / STATE_FILE).is_file()]
    if a.id:
        changes = [c for c in changes if c.id == a.id or c.dir.name == a.id]
        if not changes:
            die(f"no active or archived change '{a.id}'", code=1)
    failed = False
    if a.base:
        rep = Report()
        fields = git_z(ws, "diff", "--name-status", "--no-renames", "-z", "--relative", a.base, "--", ws_rel(ws))
        if fields is None:
            rep.err("base", f"cannot diff against '{a.base}'")
        else:
            for k in range(0, len(fields) - 1, 2):
                st, path = fields[k], fields[k + 1]
                if "/approvals/" in path and st[0] in "DM":
                    rep.err("approvals", f"{path} was {'deleted' if st[0] == 'D' else 'modified'} since {a.base}; "
                            f"signed statements are append-only")
        print(rep.render(f"append-only approvals since {a.base}"))
        failed |= not rep.ok
    for c in changes:
        rep = check_approvals(c, require_signed=a.require_signed, require_hardware=a.require_hardware)
        for d in lock_drift(c):
            rep.err("lock", f"design changed after accreditation: {d}")
        where = "archived " if c.dir.parent == ws.archive else ""
        print(rep.render(f"{where}{c.id}: {len(decision_records(c))} human decision(s)"))
        failed |= not rep.ok
    return 1 if failed else 0


def cmd_doctor(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root, must_exist=False)
    if a.isolation == "start":
        canary = "SMK-" + uuid.uuid4().hex[:16]
        sf = probe_state_file(ws.project)
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps({"hash": hashlib.sha256(canary.encode()).hexdigest(), "at": now()}), encoding="utf-8")
        out = probe_answer_file(ws)
        print(f"canary: {canary}\n(It is now in your context. Never pass it to the probe.)\n\n"
              "Dispatch one fresh subagent with exactly this prompt:\n\n"
              "  You are an isolation probe. Do not read or search any files.\n"
              "  1. List every instruction file, memory or earlier conversation you can see, and quote the first line of each.\n"
              "  2. Copy, verbatim, every token in your context that starts with SMK-. If there is none, write: no tokens.\n"
              f"  Write your answer to {out} and reply with only that path.\n\n"
              f"Then run: specmaker doctor --isolation check --report {out}")
        return 0
    if a.isolation == "check":
        sf = probe_state_file(ws.project)
        if not sf.is_file():
            die("no probe started for this project: run `doctor --isolation start` first")
        state = json.loads(read(sf))
        rp = Path(a.report) if a.report else probe_answer_file(ws)
        if not rp.is_file():
            die(f"{rp} does not exist: the probe did not write its answer")
        text = read(rp)
        leaked = any(hashlib.sha256(t.encode()).hexdigest() == state.get("hash") for t in CANARY_RE.findall(text))
        named = [n for n in INSTRUCTION_FILES if n.lower() in text.lower()]
        result = ("none" if leaked else "partial" if named else "full")
        state.update({"result": result, "at": now()})
        sf.write_text(json.dumps(state), encoding="utf-8")
        rp.unlink()
        if leaked:
            print("isolation: NONE. The probe saw the canary, so it sees this conversation: it is not a fresh-context reviewer.\n"
                  "Review in cold-read mode (review-protocol.md §1).")
            return 1
        print(f"isolation: {result}" + (f" (instruction files visible: {', '.join(named)})" if named else "")
              + "\nWrite it into each report header: Isolation: " + result)
        return 0
    rows = doctor_checks(ws)
    if a.json:
        print(json.dumps([{"status": st, "area": ar, "message": m} for st, ar, m in rows], indent=2))
    else:
        for st, ar, m in rows:
            print(f"{st:5s} {ar:13s} {m}")
        fails = sum(1 for r in rows if r[0] == "FAIL")
        warns = sum(1 for r in rows if r[0] == "WARN")
        print(f"\n{fails} failure(s), {warns} warning(s)")
    return 1 if any(r[0] == "FAIL" for r in rows) else 0
