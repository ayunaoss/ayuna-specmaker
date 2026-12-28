"""Merging delta specs into living specs, base hashes and the all-or-nothing archive write."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from .markdown import OPEN_BLOCK, scan, strip_comments, unclosed
from .specs import (
    REQ_LOOSE_RE,
    SECTION_END_RE,
    Requirement,
    capability_of,
    delta_req_ids,
    lint_living,
    living_spec_path,
    living_texts,
    load_living,
    parse_requirements,
)
from .system.map import living_system, parse_components
from .util import STATE_FILE, die, read, today
from .workspace import Change


def base_hashes(change: Change) -> dict[str, str]:
    """Hash of the living text of every requirement this change modifies or removes."""
    living = load_living(change.ws)
    out = {}
    for rid, sec in delta_req_ids(change).items():
        if sec in ("MODIFIED", "REMOVED") and rid in living:
            out[rid] = hashlib.sha256(living[rid][1].text.encode()).hexdigest()
    living_m = living_system(change.ws)[0]
    if living_m and change.p("system.md").is_file():
        for c in parse_components(read(change.p("system.md")), delta=True)[0]:
            old = living_m.comps.get(c.name)
            if c.section in ("MODIFIED", "REMOVED") and old:
                out[f"component:{c.name}"] = hashlib.sha256(old.text.encode()).hexdigest()
    return out


def split_living(text: str) -> tuple[str, list[Requirement], str]:
    """(preamble incl. '## Requirements' and any intro text, requirement blocks, trailer after the section).

    Headings inside code fences and HTML comments are ignored."""
    lines = text.splitlines()
    start = end = first_req = None
    for i, (_, _, kind, _, ln) in enumerate(scan(text)):
        if kind:
            continue
        if start is None:
            if re.match(r"^##\s+Requirements\s*$", ln, re.IGNORECASE):
                start = i
            continue
        if first_req is None and REQ_LOOSE_RE.match(ln):
            first_req = i
        if SECTION_END_RE.match(ln):
            end = i
            break
    if start is None:
        return text.rstrip() + "\n\n## Requirements\n", [], ""
    end = len(lines) if end is None else end
    first_req = end if first_req is None or first_req > end else first_req
    pre = "\n".join(lines[:first_req]).rstrip() + "\n"
    reqs, _, _ = parse_requirements("\n".join(lines[start:end]), delta=False)
    return pre, reqs, "\n".join(lines[end:])


def render_living(pre: str, reqs: list[Requirement], trailer: str) -> str:
    out = pre.rstrip() + "\n\n" + "\n".join(r.text.rstrip() + "\n" for r in reqs)
    if trailer.strip():
        out = out.rstrip() + "\n\n" + trailer.strip() + "\n"
    return out.rstrip() + "\n"


def merge_change(change: Change, plan: dict[Path, str]) -> list[str]:
    """Render delta specs onto living specs and verify the result in memory. Nothing is written
    here: the verified texts are added to `plan`, which the caller applies all-or-nothing."""
    log = []
    expect_present: dict[str, tuple[str, int]] = {}
    expect_absent: dict[str, str] = {}
    before = load_living(change.ws)
    outputs: dict[Path, str] = {}
    for f in change.delta_specs():
        cap = capability_of(change, f)
        text = read(f)
        reqs, _, h2 = parse_requirements(text, delta=True)
        target = living_spec_path(change.ws, cap)
        if target.is_file():
            if never := unclosed(read(target)):
                die(f"specs/{cap}/spec.md line {never}: {OPEN_BLOCK}; repair the living spec first")
            pre, living, trailer = split_living(read(target))
        else:
            purpose = strip_comments(h2.get("purpose", "")).strip() or "TBD - add purpose."
            pre = f"# {cap}\n\n## Purpose\n\n{purpose}\n\n## Requirements\n"
            living, trailer = [], ""
            log.append(f"create  specs/{cap}/spec.md")
        index = {r.id: k for k, r in enumerate(living)}
        for r in reqs:
            if r.section in ("ADDED", "MODIFIED"):
                expect_present[r.id] = (cap, len(r.scenarios))
            elif r.section == "REMOVED":
                expect_absent[r.id] = cap
            if r.section == "ADDED":
                living.append(r)
                index[r.id] = len(living) - 1
                log.append(f"add     [{r.id}] -> {cap}")
            elif r.section == "MODIFIED":
                k = index.get(r.id)
                if k is None:
                    die(f"cannot modify [{r.id}]: not in specs/{cap}/spec.md")
                living[k] = r
                log.append(f"modify  [{r.id}] in {cap}")
            elif r.section == "REMOVED":
                k = index.get(r.id)
                if k is None:
                    die(f"cannot remove [{r.id}]: not in specs/{cap}/spec.md")
                living[k] = None  # type: ignore[call-overload]
                log.append(f"remove  [{r.id}] from {cap}")
        living = [r for r in living if r is not None]
        for r in living:
            r.section = "LIVING"
        outputs[target] = render_living(pre, living, trailer)
    # independent verification: re-parse the rendered text, as if it had been written
    after: dict[str, tuple[str, Requirement]] = {
        rid: hit for rid, hit in before.items() if living_spec_path(change.ws, hit[0]) not in outputs}
    for target, text in outputs.items():
        cap = target.parent.relative_to(change.ws.specs).as_posix()
        for r in parse_requirements(text, delta=False)[0]:
            after[r.id] = (cap, r)
    problems = []
    for rid, (cap, n_scn) in expect_present.items():
        hit = after.get(rid)
        if not hit or hit[0] != cap:
            problems.append(f"[{rid}] missing from specs/{cap} after merge")
        elif len(hit[1].scenarios) != n_scn:
            problems.append(f"[{rid}] has {len(hit[1].scenarios)} scenario(s), delta had {n_scn}")
    for rid in expect_absent:
        if rid in after:
            problems.append(f"[{rid}] still present after REMOVED")
    for rid, (cap, r) in before.items():
        if rid not in expect_present and rid not in expect_absent:
            hit = after.get(rid)
            if not hit or hit[1].text != r.text:
                problems.append(f"[{rid}] was not part of this change but changed during merge")
    for target, text in outputs.items():
        old = target.read_text(encoding="utf-8") if target.is_file() else ""
        old_extra = re.sub(r"(?ms)^###\s+Requirement:.*?(?=^#{1,2}\s|\Z)", "", strip_comments(old))
        new_extra = re.sub(r"(?ms)^###\s+Requirement:.*?(?=^#{1,2}\s|\Z)", "", strip_comments(text))
        if old and old_extra.split() != new_extra.split():
            problems.append(f"text outside requirement blocks changed in {target.relative_to(change.ws.project)}")
    # lint the result as it would be on disk: touched files fully, duplicate IDs across all files
    touched = {t.relative_to(change.ws.project).as_posix(): x for t, x in outputs.items()}
    merged = living_texts(change.ws)
    merged.update(touched)
    problems += [e for e in lint_living(merged).errors
                 if e.split(": ", 1)[0] in touched or "defined more than once" in e]
    if problems:
        die("merge verification failed; nothing was written:\n  " + "\n  ".join(problems))
    plan.update(outputs)
    added = sum(1 for k in expect_present if k not in before)
    untouched = sum(1 for k in before if k not in expect_present and k not in expect_absent)
    log.append(f"verified: {added} added, {len(expect_present) - added} modified, "
               f"{len(expect_absent)} removed, {untouched} untouched")
    return log


def promote_adrs(change: Change, plan: dict[Path, str]) -> list[str]:
    """Plan copies of the change's ADRs into the project-wide decision log with global numbers."""
    dest = change.ws.root / "adrs"
    existing = [int(m.group(1)) for f in (dest.glob("*.md") if dest.is_dir() else [])
                if (m := re.match(r"^(\d{4})-", f.name))]
    nxt = max(existing or [0]) + 1
    log = []
    for f in change.adrs():
        slug = re.sub(r"^\d{4}-", "", f.name)
        name = f"{nxt:04d}-{slug}"
        text = read(f)
        text = re.sub(r"^(#\s*ADR)[- ]?\d{1,4}", lambda m, no=nxt: f"{m.group(1)}-{no:04d}", text, count=1, flags=re.MULTILINE)
        text = text.rstrip() + f"\n\n<!-- promoted from change {change.id} ({f.name}) on {today()} -->\n"
        plan[dest / name] = text
        log.append(f"adr     {change.rel(f)} -> adrs/{name}")
        nxt += 1
    return log


def apply_archive(c: Change, plan: dict[Path, str], dest: Path, n_ops: int) -> None:
    """Write the planned files and move the change folder as one unit: on any failure every
    written file is restored (or removed if new) and the change folder stays where it was."""
    old: dict[Path, bytes | None] = {t: (t.read_bytes() if t.is_file() else None) for t in plan}
    state_before = (c.dir / STATE_FILE).read_bytes()
    written: list[Path] = []
    try:
        for target, text in plan.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".specmaker-tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, target)
            written.append(target)
        c.state["phase"] = "archived"
        c.log("archive", f"{n_ops} spec operation(s)")
        c.save()
        c.ws.archive.mkdir(parents=True, exist_ok=True)
        os.rename(c.dir, dest)
    except BaseException as e:  # noqa: BLE001 - whatever stops it, even Ctrl-C, the files are put back
        for target in written:
            if old[target] is None:
                target.unlink()
            else:
                target.write_bytes(old[target])  # type: ignore[arg-type]
        for target in plan:
            try:
                target.with_name(target.name + ".specmaker-tmp").unlink()
            except OSError:
                pass  # no temp file was written there
        if c.dir.is_dir():
            (c.dir / STATE_FILE).write_bytes(state_before)
        die(f"archive failed and was rolled back ({type(e).__name__}: {e}); nothing changed")
