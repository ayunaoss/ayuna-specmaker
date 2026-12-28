"""Human gates: SSH-signed statements, terminal and chat modes, and verifying decisions."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from .files import guarded
from .gates import gates_file
from .markdown import unclosed
from .sizing import sized
from .util import DEFAULT_ROOT, VERSION, Report, canonical, die, digest, now, read, sha256
from .workspace import Change, Workspace, git, project_rules


def covered_req_digest(c: Change, reqs: list[str], hashes: dict[str, str] | None = None) -> str:
    """Digest of the approved text of the requirements a sprint covers."""
    if hashes is None:
        hashes = (c.state.get("accreditation") or {}).get("req_hashes") or {}
    return digest({rid: hashes.get(rid) for rid in reqs})


def objects(v) -> list:
    """The records in a state list, skipping anything that is not one (a hand edit; check_approvals reports it)."""
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def decision_records(c: Change) -> list[tuple[str, str, dict, dict]]:
    """(label, action, record, facts) for every human decision on a change, current and historical.

    `facts` holds what the signed payload must match exactly. Fields under `_` are checked separately."""
    out: list[tuple[str, str, dict, dict]] = []
    st = c.state

    def acc_facts(acc: dict) -> dict:
        facts = {"verdict": acc.get("verdict"), "conditions": acc.get("conditions") or [],
                 "lock_digest": digest(acc["lock"]) if acc.get("lock") else None, "round": acc.get("round"),
                 "head": acc.get("head"), "appetite": acc.get("appetite")}
        if acc.get("lock"):   # what archive's drift check and sign-off validity rely on
            facts["_bind"] = {"base_digest": digest(acc.get("base") or {}),
                              "req_digest": digest(acc.get("req_hashes") or {})}
        return facts
    acc = st.get("accreditation")
    if acc and acc.get("verdict"):
        out.append(("accreditation", "accredit", acc, {**acc_facts(acc), "_current": True}))
    for i, old in enumerate(objects(st.get("superseded_accreditations"))):
        if old.get("verdict"):
            out.append((f"superseded accreditation #{i + 1}", "accredit", old, acc_facts(old)))
    sprints = st.get("sprints") if isinstance(st.get("sprints"), dict) else {}
    for n, s in sorted(((k, v) for k, v in sprints.items() if isinstance(v, dict) and str(k).isdigit()),
                       key=lambda kv: int(kv[0])):
        entries = [(f"sprint {n} sign-off", s, True)] + \
                  [(f"sprint {n} sign-off (history #{k + 1})", h, False) for k, h in enumerate(objects(s.get("history")))]
        for label, rec, current in entries:
            if rec.get("status") != "signed-off" and not (rec.get("context") or {}).get("approval"):
                continue
            if current and rec.get("status") != "signed-off":
                out.append((label + " (stale)", "signoff", rec, {"_stale": True}))
                continue
            out.append((label, "signoff", rec, {"sprint": int(n), "run": rec.get("run"), "base_sha": rec.get("base_sha"),
                                                "_current": current, "_n": int(n)}))
    requests = st.get("requests") if isinstance(st.get("requests"), dict) else {}
    for cid, r in sorted(requests.items()):
        d = r.get("decision") if isinstance(r, dict) else None
        if isinstance(d, dict):
            out.append((f"{cid} decision", "cr-decide", d, {"outcome": d.get("outcome"), "reason": d.get("reason"),
                                                         "class": d.get("class"), "pre_lock": d.get("pre_lock"),
                                                         "_cid": cid}))
    for i, rw in enumerate(objects(st.get("rewinds"))):
        out.append((f"rewind #{i + 1} to {rw.get('to')}", "rewind", rw,
                    {"to": rw.get("to"), "sprint": rw.get("sprint"), "base": rw.get("base")}))
    for i, am in enumerate(objects(st.get("amendments"))):
        gated = am.get("wording_only") or am.get("over_budget")
        if am.get("approved") or gated:
            out.append((f"amendment #{i + 1} approval", "amend", am.get("approved") or {},
                        {"index": i, "reason": am.get("reason"), "crs": am.get("crs") or [],
                         "wording_only": bool(am.get("wording_only")), "over_budget": am.get("over_budget"),
                         "req_digest": digest(am.get("req_hashes_before") or {}), "_required": True}))
    for i, pa in enumerate(objects(st.get("plan_approvals"))):
        # a plan approved with the design verdict is bound by that verdict's statement
        out.append((f"plan approval #{i + 1}", "accredit" if pa.get("with_accreditation") else "plan", pa,
                    {"backlog_digest": pa.get("backlog_digest"), "sprints": pa.get("sprints")}))
    for i, ap in enumerate(objects(st.get("accepted_prior"))):
        out.append((f"accepted prior changes #{i + 1}", "accept-prior", ap,
                    {"sprint": ap.get("sprint"), "files": ap.get("files"), "reason": ap.get("reason"),
                     "checkpoint": ap.get("checkpoint")}))
    for i, g in enumerate(objects(st.get("gate_changes"))):
        out.append((f"human_gates change #{i + 1}", "set-human-gates", g, {"from": g.get("from"), "value": g.get("value")}))
    for i, g in enumerate(objects(st.get("appetite_changes"))):
        out.append((f"appetite change #{i + 1}", "set-appetite", g,
                    {"from": g.get("from"), "value": g.get("value"), "round": g.get("round")}))
    dropped = st.get("dropped")
    if isinstance(dropped, dict):
        out.append(("drop", "drop", dropped, {"reason": dropped.get("reason"), "accepted": dropped.get("accepted")}))
    return out


def verify_chain(c: Change, signers: Path | None) -> tuple[Report, dict[int, dict]]:
    """Verify approvals/NNN-*.json as one chain: gap-free, linked by hash, bound to this change and repository,
    each signed by the principal named inside it."""
    rep = Report()
    out: dict[int, dict] = {}
    files, stray = statement_files(c)
    for f in stray:
        rep.err("approvals", f"unexpected file {c.rel(f)} in approvals/")
    if files and signers is None:
        rep.err("approvals", "cannot verify signed decisions: no allowed signers file (see `approvers check`)")
        return rep, out
    prev = None
    repo = repo_identity(c.ws)
    for k, (seq, f) in enumerate(files, 1):
        where = c.rel(f)
        if seq != k:
            rep.err("approvals", f"{where}: statement numbers must run 001, 002, ... without gaps (expected {k:03d})")
        try:
            body = json.loads(read(f))
            if not isinstance(body, dict):
                raise TypeError("not an object")
        except (TypeError, ValueError, OSError) as e:
            rep.err("approvals", f"{where}: unreadable statement ({e})")
            prev = sha256(f)
            continue
        problems = []
        if body.get("seq") != seq:
            problems.append("sequence number")
        if body.get("prev") != prev:
            problems.append("link to the previous statement")
        if body.get("change") != c.id or body.get("change_uid") != c.state.get("change_uid"):
            problems.append("change identity")
        if repo and body.get("repo") and body.get("repo") != repo:
            problems.append("repository identity")
        ok, msg = verify_signature(f, str(body.get("by", "")), signers) if signers else (False, "no signers file")
        if not ok:
            problems.append(f"signature ({msg})")
        m = re.search(r"with (\S+) key", msg or "")
        for p in problems:
            rep.err("approvals", f"{where}: {p} does not verify")
        out[seq] = {"body": body, "file": f, "ok": not problems, "keytype": (m.group(1) if m else ""), "sha": sha256(f)}
        prev = sha256(f)
    return rep, out


def check_approvals(c: Change, require_signed: bool = False, require_hardware: bool = False) -> Report:
    """Verify recorded human decisions against the signed statement chain.

    Signed records must match their statement exactly; every statement must belong to a record; decisions must
    still mean what was signed (design lock, sprint evidence, request status). Unsigned decisions are errors
    when signatures are required: by the caller (CI: `verify --require-signed`) or by the change's own mode.

    The change's own mode is the one recorded when it was created, so a project that moves to signed mode later
    does not fail the decisions it recorded legitimately before. If that record is missing or invalid, an active
    change falls back to the project's mode (fail closed); an archived change, whose history is closed (and may
    predate the record), requires nothing. Editing the record to a weaker mode is for CI's --require-signed."""
    snap = c.state.get("human_gates")
    if snap in GATE_MODES:
        mode = snap
    else:
        mode = None if c.dir.parent == c.ws.archive else project_gate_mode(c.ws)
    must_sign = require_signed or mode == "signed"
    signers = signers_file()
    rep, chain = verify_chain(c, signers)
    for key in ("superseded_accreditations", "rewinds", "amendments", "plan_approvals", "accepted_prior",
                "gate_changes", "appetite_changes"):
        v = c.state.get(key)
        if v is not None and (not isinstance(v, list) or any(not isinstance(x, dict) for x in v)):
            rep.err("change.json", f"'{key}' must be a list of records; it was edited by hand")
    used: dict[int, str] = {}
    sig_of: dict[int, int] = {}          # id(record) -> statement seq, for later semantic checks
    for label, action, rec, facts in decision_records(c):
        if facts.get("_stale"):
            rep.err("approvals", f"{label}: a sprint that is not signed off still carries a signature")
            continue
        appr = (rec.get("context") or {}).get("approval") if isinstance(rec, dict) else None
        if not appr:
            if must_sign:
                rep.err("approvals", f"{label}{' by ' + str(rec.get('by')) if rec.get('by') else ''} is not signed"
                        + (f" (recorded via {rec.get('via')})" if rec.get("via") else ""))
            elif facts.get("_required") and not rec.get("by"):
                rep.err("approvals", f"{label}: this amendment needs a recorded human approval, and has none")
            continue
        if not isinstance(appr, dict):
            rep.err("approvals", f"{label}: malformed approval reference")
            continue
        m = re.fullmatch(r"approvals/(\d{3,})-([a-z][a-z-]*)\.json", str(appr.get("file", "")))
        if not m or m.group(2) != action:
            rep.err("approvals", f"{label}: approval must reference approvals/NNN-{action}.json in this change")
            continue
        seq = int(m.group(1))
        entry = chain.get(seq)
        if entry is None or entry["file"].name != Path(appr["file"]).name:
            rep.err("approvals", f"{label}: statement {appr['file']} is not in the verified chain")
            continue
        used[seq] = label
        sig_of[id(rec)] = seq
        body = entry["body"]
        if not entry["ok"]:
            rep.err("approvals", f"{label}: its statement does not verify")
            continue
        if not (body.get("by") == rec.get("by") == appr.get("principal")):
            rep.err("approvals", f"{label}: recorded approver '{rec.get('by')}' differs from the signer '{body.get('by')}'")
        if appr.get("sha256") and appr["sha256"] != entry["sha"]:
            rep.err("approvals", f"{label}: statement content changed after it was recorded")
        if body.get("action") != action:
            rep.err("approvals", f"{label}: statement is a '{body.get('action')}', not a '{action}'")
        pay = body.get("payload") or {}
        bad = [k for k, v in facts.items() if not k.startswith("_") and pay.get(k) != v]
        if action == "cr-decide" and facts.get("_cid") not in (pay.get("requests") or []):
            bad.append("requests")
        if action in ("accredit", "signoff") and pay.get("plan_guard") != (True if guarded(c) else None):
            bad.append("plan_guard")
        if action == "accredit" and (pay.get("appetite") is not None) != sized(c):
            bad.append("sizing")
        if action == "signoff":   # present only when the person accepted, or confirmed, some
            bad += [k for k in ("deviations", "accepted_findings", "code_read") if pay.get(k) != rec.get(k)]
        for k, v in (facts.get("_bind") or {}).items():
            if k not in pay:
                if c.dir.parent != c.ws.archive:   # an archived change cannot be signed again: nothing to act on
                    rep.warn("approvals", f"{label}: signed before specmaker bound '{k}'; it is not covered by the signature")
            elif pay[k] != v:
                bad.append(k)
        if bad:
            rep.err("approvals", f"{label}: the record differs from what was signed ({', '.join(bad)}); "
                    f"change.json may have been edited")
            continue
        if require_hardware and not entry["keytype"].upper().endswith("-SK"):
            rep.err("approvals", f"{label}: signed with a {entry['keytype'] or 'unknown'} key, not a hardware-backed (sk) key")
        if action == "signoff" and facts.get("_current"):
            rep.extend(check_signoff_still_valid(c, label, facts["_n"], pay, seq, chain))
    # plan and appetite records follow the order they were signed in, one per statement: a copy of an older
    # approval appended later cannot pass for the current one
    for key, name in (("plan_approvals", "plan approval"), ("appetite_changes", "appetite change")):
        last = 0
        for i, pa in enumerate(objects(c.state.get(key))):
            seq = sig_of.get(id(pa))
            if seq is None:
                continue
            if seq <= last:
                rep.err("approvals", f"{name} #{i + 1} reuses or precedes an earlier {name}'s statement; "
                        f"change.json may have been edited")
            last = seq
    for seq in sorted(set(chain) - set(used)):
        rep.err("approvals", f"{c.rel(chain[seq]['file'])} is not referenced by any decision record "
                f"(was a record deleted from change.json?)")
    rep.extend(check_request_status(c))
    rep.extend(check_appetite(c))
    return rep


def check_appetite(c: Change) -> Report:
    """The appetite in force is the one approved with the design, or a person's later change to it."""
    rep = Report()
    acc = c.state.get("accreditation") or {}
    if sized(c) and acc.get("lock"):
        later = [g for g in objects(c.state.get("appetite_changes")) if g.get("round") == acc.get("round")
                 and str(g.get("at", "")) >= str(acc.get("at", ""))]
        agreed = later[-1].get("value") if later else acc.get("appetite")
        if c.state.get("appetite") != agreed:
            rep.err("change.json", f"appetite is {c.state.get('appetite')}, but {agreed} was approved: "
                    f"a person changes it with `set {c.id} appetite <sprints>`")
    return rep


def check_signoff_still_valid(c: Change, label: str, n: int, pay: dict, seq: int, chain: dict[int, dict]) -> Report:
    """A current sign-off must still describe the sprint: same evidence, same approved requirements, not rewound."""
    rep = Report()
    gf, vf = gates_file(c, n), c.verification_file(n)
    if pay.get("gates_digest") != (sha256(gf) if gf.is_file() else None):
        rep.err("approvals", f"{label}: the gate record changed after sign-off")
    if pay.get("verification") != (vf.name if vf.is_file() else None) or \
            pay.get("verification_digest") != (sha256(vf) if vf.is_file() else None):
        rep.err("approvals", f"{label}: the verifier report changed after sign-off")
    reqs = pay.get("covered_reqs") or []
    if pay.get("req_digest") != covered_req_digest(c, reqs):
        # allowed only when every change since then came through signed wording-only amendments
        trailing = []
        for am in reversed(objects(c.state.get("amendments"))):
            if not am.get("wording_only"):
                break
            trailing.append(am)
        if not any(pay.get("req_digest") == covered_req_digest(c, reqs, am.get("req_hashes_before") or {})
                   for am in trailing):
            rep.err("approvals", f"{label}: requirements it covered ({', '.join(reqs)}) changed after sign-off; "
                    f"the sprint must be re-run and signed off again")
    for later in range(seq + 1, max(chain or [0]) + 1):
        b = (chain.get(later) or {}).get("body") or {}
        if b.get("action") == "rewind":
            target = (b.get("payload") or {}).get("sprint")
            if target is not None and target <= n:
                rep.err("approvals", f"{label}: sprint {target} was rewound after this sign-off "
                        f"({c.rel(chain[later]['file'])})")
    return rep


def check_request_status(c: Change) -> Report:
    """A request's status must follow from its recorded decision."""
    rep = Report()
    st = c.state
    acc = st.get("accreditation") or {}
    amends = objects(st.get("amendments"))
    for cid, r in sorted((st.get("requests") or {}).items()):
        if not isinstance(r, dict) or not isinstance(r.get("decision") or {}, dict):
            rep.err("requests", f"{cid} is not a request record; change.json was edited by hand")
            continue
        status, d = r.get("status"), r.get("decision")
        if status == "parked":
            if d:
                rep.err("requests", f"{cid} is parked but has a decision")
            continue
        if not d:
            rep.err("requests", f"{cid} is '{status}' without a recorded decision")
            continue
        outcome = d.get("outcome")
        if status in ("rejected", "deferred", "backlog", "amend"):
            ok = CR_OUTCOME_STATUS.get(outcome) == status
        elif status == "applying":
            ok = outcome == "amend" and any(cid in (am.get("crs") or []) for am in amends)
        elif status == "applied":
            idx = [i for i, am in enumerate(amends) if cid in (am.get("crs") or [])]
            ok = outcome == "amend" and (bool(d.get("pre_lock")) or
                                         (bool(idx) and acc.get("lock") and (acc.get("round") or 0) > idx[-1]))
        else:
            ok = False
        if not ok:
            rep.err("requests", f"{cid} is '{status}', which does not follow from its decision '{outcome}'")
    return rep


def flagged_decisions(c: Change) -> list[str]:
    """Human decisions recorded 'via terminal' from inside an AI agent's process tree."""
    out = []
    def chk(label: str, rec: dict | None) -> None:
        if not isinstance(rec, dict):
            return
        ctx = rec.get("context") or {}
        if not isinstance(ctx, dict):
            return
        if ctx.get("suspect"):
            out.append(f"{label} by {rec.get('by')} was recorded from inside an agent process "
                       f"({', '.join(ctx.get('agent_processes', []) + ctx.get('agent_env', []))}); confirm it was a person")
    chk("accreditation", c.state.get("accreditation"))
    for n, s in sorted((c.state.get("sprints") or {}).items()):
        if isinstance(s, dict) and s.get("status") == "signed-off":
            chk(f"sprint {n} sign-off", s)
    for cid, r in sorted((c.state.get("requests") or {}).items()):
        chk(f"{cid} decision", r.get("decision") if isinstance(r, dict) else None)
    for rw in objects(c.state.get("rewinds")):
        chk(f"rewind to {rw.get('to')}", rw)
    chk("drop", c.state.get("dropped"))
    return out


GATE_MODES = ["chat", "terminal", "signed"]  # weakest -> strongest


def project_gate_mode(ws: Workspace) -> str:
    """Mode from project.md. Fails closed: missing or unreadable -> 'signed'."""
    pm = ws.root / "project.md"
    if not pm.is_file():
        return "signed"
    if unclosed(read(pm)):
        return "signed"
    lines = [ln for ln in project_rules(ws).splitlines() if re.search(r"human\W*gates", ln, re.IGNORECASE)]
    for ln in lines:
        m = re.match(r"^\s*[-*]\s*[*_`]*\s*Human gates\s*[*_`]*\s*:\s*[*_`]*\s*(signed|terminal|chat)\s*[*_`]*\s*$",
                     ln, re.IGNORECASE)
        if m:
            return m.group(1).lower()
    return "signed"


def human_gate_mode(ws: Workspace, change: Change | None = None) -> str:
    """Effective mode: the stricter of project.md and the mode recorded on the change when it was created.

    Loosening a change (signed -> terminal -> chat) is itself a human gate (`set <id> human_gates ...`)."""
    mode = project_gate_mode(ws)
    snap = change.state.get("human_gates") if change is not None else None
    if snap in GATE_MODES and GATE_MODES.index(snap) > GATE_MODES.index(mode):
        return snap
    return mode


SIG_NAMESPACE = "specmaker"
MIN_OPENSSH = (8, 1)


def openssh_version() -> tuple[int, int] | None:
    try:
        r = subprocess.run(["ssh", "-V"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"OpenSSH_(\d+)\.(\d+)", r.stderr + r.stdout)
    return (int(m.group(1)), int(m.group(2))) if m else None


def require_openssh() -> None:
    v = openssh_version()
    if v is None or shutil.which("ssh-keygen") is None:
        die("OpenSSH (ssh-keygen) is required for signed approvals: install openssh-client (Linux/WSL2); macOS ships it")
    if v < MIN_OPENSSH:
        die(f"OpenSSH {v[0]}.{v[1]} is too old: signed approvals need {MIN_OPENSSH[0]}.{MIN_OPENSSH[1]}+ (ssh-keygen -Y)")


def signers_candidates() -> list[Path]:
    env = os.environ.get("SPECMAKER_ALLOWED_SIGNERS")
    if env:
        return [Path(env).expanduser()]
    xdg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return [Path("/etc/specmaker/allowed_signers"), xdg / "specmaker" / "allowed_signers"]


def signers_file() -> Path | None:
    return next((p for p in signers_candidates() if p.is_file()), None)


def writable_by_me(path: Path) -> list[str]:
    """Paths (the file and its parent folders) the current user could modify."""
    out = []
    for p in [path, *path.parents]:
        if p.exists() and os.access(p, os.W_OK):
            out.append(str(p))
        if p == Path(p.anchor):
            break
    return out


def parse_signers(path: Path) -> list[tuple[str, str, str]]:
    """(principal, key type, base64 key) for entries valid in the specmaker namespace."""
    out = []
    for ln in read(path).splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        m = re.match(r'^(\S+)\s+(?:(\S*namespaces="([^"]*)"\S*)\s+)?(\S+)\s+(\S+)', ln)
        if not m:
            continue
        spaces = m.group(3)
        if spaces is not None and SIG_NAMESPACE not in [x.strip() for x in spaces.split(",")]:
            continue
        for principal in m.group(1).split(","):
            out.append((principal.strip('"'), m.group(4), m.group(5)))
    return out


def signing_key() -> Path | None:
    env = os.environ.get("SPECMAKER_SIGNING_KEY")
    if env:
        return Path(env).expanduser()
    try:
        gk = subprocess.run(["git", "config", "--get", "user.signingkey"], capture_output=True, text=True,
                            timeout=10, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        gk = ""
    if gk and not gk.startswith("key::"):
        k = Path(gk).expanduser()
        priv = k.with_suffix("") if k.suffix == ".pub" else k
        if priv.is_file():
            return priv
    for name in ("id_ed25519_sk", "id_ecdsa_sk", "id_ed25519", "id_ecdsa", "id_rsa"):
        k = Path.home() / ".ssh" / name
        if k.is_file():
            return k
    return None


STMT_NAME_RE = re.compile(r"^(\d{3,})-([a-z][a-z-]*)\.json$")


def repo_identity(ws: Workspace) -> str | None:
    """The repository's root commit(s): binds statements to this repository."""
    roots = git(ws, "rev-list", "--max-parents=0", "HEAD")
    return min(roots.split()) if roots else None


def statement_files(c: Change) -> tuple[list[tuple[int, Path]], list[Path]]:
    """(sorted (seq, statement) pairs, unexpected files) in the change's approvals/ folder."""
    d = c.p("approvals")
    good, stray = [], []
    if d.is_dir():
        for f in sorted(d.iterdir()):
            if f.name.endswith(".json.sig") and (d / f.name[:-4]).is_file():
                continue
            m = STMT_NAME_RE.match(f.name)
            if m and f.is_file():
                good.append((int(m.group(1)), f))
            else:
                stray.append(f)
    return sorted(good), stray


def verify_signature(statement: Path, principal: str, signers: Path) -> tuple[bool, str]:
    sig = Path(str(statement) + ".sig")
    if not statement.is_file() or not sig.is_file():
        return False, "statement or signature file missing"
    try:
        with statement.open("rb") as fh:
            r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", principal, "-n", SIG_NAMESPACE,
                                "-s", str(sig)], stdin=fh, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"ssh-keygen failed: {e}"
    msg = (r.stdout + r.stderr).strip().splitlines()
    return r.returncode == 0, (msg[0] if msg else f"exit {r.returncode}")


def sign_approval(ws: Workspace, change: Change | None, what: str, by: str | None, payload: dict,
                  cmdline: str) -> tuple[str, str, dict]:
    require_openssh()
    signers = signers_file()
    if signers is None:
        die("human gates are 'signed' but no allowed signers file exists. A person adds their key first:\n\n"
            "    specmaker approvers add --principal <you@example.com> "
            "--key ~/.ssh/id_ed25519_sk.pub\n\nthen protects it (see `approvers check`).", code=3)
    if not by or not by.strip():
        die("in signed mode --by must give your signer identity (the principal in the allowed signers file), "
            "for example --by alex@example.com. A person runs this command:\n\n    " + cmdline + " --by <you@example.com>",
            code=3)
    principal = by.strip()
    known = {p for p, _, _ in parse_signers(signers)}
    if principal not in known:
        die(f"'{principal}' is not an approver in {signers} (known: {', '.join(sorted(known)) or 'none'})", code=3)
    key = signing_key()
    if key is None:
        die("no SSH signing key found: set SPECMAKER_SIGNING_KEY=<path to private key> or git config user.signingkey",
            code=3)
    if change is None:
        die("internal: signed approvals need a change")
    if not change.state.get("change_uid"):
        change.state["change_uid"] = uuid.uuid4().hex
        change.save()   # the statement names it; it must survive a command that stops after signing
    adir = change.p("approvals")
    adir.mkdir(parents=True, exist_ok=True)
    files, _ = statement_files(change)
    seq = (files[-1][0] if files else 0) + 1
    kind = payload.get("action", "decision")
    stmt = adir / f"{seq:03d}-{kind}.json"
    body = {"specmaker": VERSION, "namespace": SIG_NAMESPACE, "change": change.id,
            "change_uid": change.state["change_uid"], "repo": repo_identity(ws), "seq": seq,
            "prev": sha256(files[-1][1]) if files else None, "action": kind,
            "payload": payload, "by": principal, "at": now(), "what": what}
    try:
        fd = os.open(stmt, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        die(f"{change.rel(stmt)} already exists; nothing recorded", code=3)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(canonical(body) + "\n")
    print(f"\nHUMAN GATE (signed): {what}\nSigning {change.rel(stmt)} as {principal} with {key} "
          f"(touch your security key if it blinks)...", flush=True)
    try:
        r = subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", SIG_NAMESPACE, str(stmt)], timeout=300, check=False)
    except subprocess.TimeoutExpired:
        r = None
    if r is None or r.returncode != 0 or not Path(str(stmt) + ".sig").is_file():
        stmt.unlink(missing_ok=True)
        Path(str(stmt) + ".sig").unlink(missing_ok=True)
        die("signing failed or was cancelled; nothing recorded", code=3)
    ok, msg = verify_signature(stmt, principal, signers)
    if not ok:
        stmt.unlink(missing_ok=True)
        Path(str(stmt) + ".sig").unlink(missing_ok=True)
        die(f"the signature does not verify against {signers} for {principal}: {msg}. Is {key} the key listed "
            f"for {principal}? Nothing recorded.", code=3)
    ctx = gate_context("signed")
    ctx["approval"] = {"file": change.rel(stmt), "principal": principal, "seq": seq, "sha256": sha256(stmt),
                       "signers": str(signers), "verified": msg}
    return principal, "signed", ctx


AGENT_PROC_RE = re.compile(r"opencode|claude|codex|cursor|gemini|aider|goose|copilot|windsurf|\bamp\b", re.IGNORECASE)


def process_ancestry(limit: int = 15) -> list[str]:
    """Command names of the parent processes, nearest first (best effort; Linux /proc, else ps)."""
    names, pid = [], os.getppid()
    for _ in range(limit):
        if pid <= 1:
            break
        try:
            data = Path(f"/proc/{pid}/stat").read_text()
            comm = data[data.index("(") + 1:data.rindex(")")]
            ppid = int(data[data.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            try:
                out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True,
                                     text=True, timeout=5, check=False).stdout.strip().split(None, 1)
                ppid, comm = int(out[0]), out[1]
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                break
        names.append(os.path.basename(comm))
        pid = ppid
    return names


def gate_context(via: str) -> dict:
    """Audit facts about where a human decision was recorded. A determined agent can fake a terminal;
    this makes such a record visible afterwards (status warns), it does not prevent it."""
    ancestors = process_ancestry()
    agents = sorted({a for a in ancestors if AGENT_PROC_RE.search(a)})
    env = sorted(k for k in os.environ if k == "CLAUDECODE" or k.startswith(("OPENCODE", "CODEX_")))
    try:
        tty = os.ttyname(0) if sys.stdin.isatty() else None
    except OSError:
        tty = None
    return {"via": via, "tty": tty, "ancestors": ancestors[:8], "agent_processes": agents, "agent_env": env,
            "suspect": via in ("terminal",) and bool(agents or env)}


def confirm_human(ws: Workspace, what: str, by: str | None, cmdline: str,
                  change: Change | None = None, payload: dict | None = None) -> tuple[str, str, dict]:
    """Return (name, via, context).

    signed: an SSH signature by a listed approver over a statement binding exactly what is approved.
    terminal: a person types their name at an interactive terminal. chat: the agent records --by."""
    mode = human_gate_mode(ws, change)
    if mode == "signed":
        return sign_approval(ws, change, what, by, payload or {"action": "decision"}, cmdline)
    if mode != "terminal":
        if not by or not by.strip():
            die("--by must name the human who decided")
        return by.strip(), "chat", gate_context("chat")
    if not sys.stdin.isatty():
        die("this is a human gate, and human gates for this change are 'terminal'.\n"
            "A person must run it in their own interactive terminal:\n\n"
            f"    {cmdline}\n\n"
            "Agents: copy this command to the user character for character, say they must run it in their own\n"
            "terminal and type their name, then stop. Do not run it again, and do not offer to run it.", code=3)
    print(f"\nHUMAN GATE: {what}")
    try:
        name = input("Type your full name to confirm (empty to cancel): ").strip()
    except EOFError:
        name = ""
    if not name:
        die("cancelled; nothing recorded", code=3)
    if by and by.strip() and name != by.strip():
        die(f"typed name '{name}' does not match --by '{by.strip()}'; nothing recorded", code=3)
    ctx = gate_context("terminal")
    if ctx["suspect"]:
        print("WARNING: this terminal runs inside an AI agent's process tree "
              f"({', '.join(ctx['agent_processes'] + ctx['agent_env'])}). The record will be flagged for review.")
    return name, "terminal", ctx


def gate_cmdline(ws: Workspace, *parts: str) -> str:
    """Command for the human, with the way to the project when it is not the current folder."""
    there = Path.cwd().resolve() == ws.project.resolve()
    root = [] if ws.root.name == DEFAULT_ROOT else ["--root", ws.root.name]
    return ("" if there else shlex.join(["cd", str(ws.project)]) + " && ") + shlex.join(["specmaker", *root, *parts])


# decision: a design or process choice. contested / escalated / declined / condition: the outcome of a
# review finding (--ref <report>#G<n>). answer: an answered reviewer question. escaped: an unknown found after
# accreditation that the design's Unknowns register did not list (counted by `status` and the retro).
LEDGER_KINDS = ["decision", "contested", "escalated", "declined", "condition", "question", "answer", "deviation", "note",
                "escaped"]
FINDING_KINDS = ("contested", "escalated", "declined", "condition")
CR_STATUSES = ["parked", "rejected", "deferred", "backlog", "amend", "applying", "applied"]
CR_OUTCOMES = ["reject", "defer", "backlog", "amend"]
CR_OUTCOME_STATUS = {"reject": "rejected", "defer": "deferred", "backlog": "backlog", "amend": "amend"}
CR_DEFAULT_CLASS = {"backlog": 1, "amend": 2, "defer": 3}
