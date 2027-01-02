"""What must hold before a change is built on others: its row of the roadmap, the features it needs, and the text of
the master that its design was written against (design 4.1, 4.4)."""

from __future__ import annotations

from .git.states import Repo
from .model.attempts import attempts, newest
from .model.building import base_hashes
from .model.design_files import lock_drift
from .model.design_files import unapproved as unapproved_files
from .model.roadmap import ROADMAP_FILE, check_roadmap, feature_order, living_roadmap
from .model.state import CODE, DESIGNS
from .model.workspace import Change, Workspace
from .reopening import moved_items
from .rows import own_edits, own_row, plan_now
from .spikes import is_spike
from .util import STATE_FILE, Report


def check_row(c: Change) -> Report:
    """The roadmap can be read, and has a row for this feature when it must."""
    rep = Report()
    if not (c.ws.design / ROADMAP_FILE).is_file():
        return rep
    for e in check_roadmap(c.ws).errors:
        rep.err(ROADMAP_FILE, e.removeprefix(f"{ROADMAP_FILE} ").removeprefix(f"{ROADMAP_FILE}: "))
    if not own_row(c) and living_roadmap(c.ws)[0] and (c.kind == "spike" or (c.kind in DESIGNS and c.track == "full")):
        rep.err(ROADMAP_FILE, f"has no row for '{c.feature}': add it, agree with the user about its priority, needs, risk and sprints, and the "
                "signature of this change covers it")
    return rep


def unmet_needs(c: Change, repo: Repo, signed_ok: bool = False) -> list[str]:
    """Why a feature that this one needs isn't there yet."""
    row = own_row(c)
    return unmet(c.ws, tuple(row.needs) if row else (), repo, signed_ok)


def unmet(ws: Workspace, needs: tuple[str, ...], repo: Repo, signed_ok: bool = False) -> list[str]:
    """Why these features aren't there yet. Each must be archived on main, and not dropped. `signed_ok`: a design is asked for, and it
    can rely on a signed one that isn't built yet. A spike has to be answered."""
    found, out = attempts(ws), []
    for name in needs:
        a = newest(found, name)
        if a is None:
            what = " (`--kind spike`)" if is_spike(ws, name, plan_now(ws).rows) else ""
            out.append(f"'{name}' was never started{what}: it is built first, or the row is wrong and `Needs` is corrected")
        elif a.state == "active" and signed_ok and not is_spike(ws, name, plan_now(ws).rows) and (ws.change(a.id).state["approval"] or {}).get("status") == "approved":
            continue
        elif a.state == "active":
            out.append(f"'{a.id}' isn't archived yet, and its real result replaces a guess: finish it first")
        elif a.state == "designed" and signed_ok:
            continue
        elif a.state == "designed":
            out.append(f"'{a.id}' is designed, and nothing has built it yet: a change of kind `build` comes first")
        elif a.state != "archived":
            out.append(f"'{a.id}' was {'dropped' if a.state == 'dropped' else 'never built'}: start it again (`new {name} --again`), or correct `Needs`")
        elif a.folder and (ws.archive / a.folder / STATE_FILE).relative_to(ws.project).as_posix() not in _main(repo):
            out.append(f"'{a.id}' is archived here, and not on main yet: merge it first")
    return out


def free_features(ws: Workspace, repo: Repo) -> list[str]:
    """`new ...` for each feature of the roadmap that can be started now, in the order to build them."""
    rows, found, out = plan_now(ws).rows, attempts(ws), []
    for x in feature_order(living_roadmap(ws)[0]):
        a = newest(found, x)
        if (a and a.state in ("active", "archived", "designed")) or unmet(ws, tuple(rows[x].needs), repo):
            continue
        out.append(f"new {x}" + (" --again" if a else " --kind spike" if is_spike(ws, x, rows) else "") + f"   {rows[x].gives} ({rows[x].priority}, "
                   f"{rows[x].sprints} sprint(s))")
    return out


def _main(repo: Repo) -> set[str]:
    return set(repo.files("HEAD" if repo.on_main() else repo.main()))


def check_needs(c: Change, repo: Repo, signed_ok: bool = False) -> Report:
    rep = Report()
    for why in unmet_needs(c, repo, signed_ok):
        rep.err("needs", why)
    return rep


def row_changed(c: Change) -> bool:
    a, now = c.state["approval"], own_row(c)
    return bool(a) and a["row"] != (now.model_dump() if now else None)


def _signed_rows(c: Change) -> bool:
    return bool(c.state["approval"]) and (c.kind == "roadmap" or (c.kind == "spike" and c.state["sprints"].get("1", {}).get("status") == "signed-off"))


def _may_edit(c: Change) -> bool:
    """An open change whose signature will cover edits of any row."""
    return c.kind in ("roadmap", "spike") and not _signed_rows(c)


def edited_after(c: Change) -> str:
    """What to do about rows that a finished `roadmap` change or spike signed, and that differ now; "" when none does."""
    if not _signed_rows(c) or any(_may_edit(c.ws.change(x)) for x in c.ws.change_ids() if x != c.id) or not (edits := own_edits(c)):
        return ""
    return f"changed after '{c.id}' was signed ({', '.join(edits)}): put it back, and sign it with a new change of kind `roadmap`"


def unapproved(c: Change) -> Report:
    """What nobody approved or agreed to: the design, the plan, the appetite or its row of the roadmap."""
    rep = unapproved_files(c)
    if c.phase == "archived":           # its row can go on: a new attempt or a `roadmap` change signs it again
        return rep
    if why := edited_after(c):
        rep.err(ROADMAP_FILE, why)
    # the rows that the answer of a spike changes are signed with it, its own among them
    if c.kind != "spike" and row_changed(c):
        rep.err(ROADMAP_FILE, f"the row of '{c.feature}' changed after it was {c.state['approval']['status']}: put it back, or `ask {c.id} design`, "
                f"then a person runs `sign {c.id}`")
    return rep


def check_drift(c: Change) -> Report:
    """Blocks of the master that changed since the design was approved."""
    rep = Report()
    base, now = (c.state["approval"] or {}).get("base", {}), base_hashes(c)
    for name, old in base.items() if c.kind != "build" else ():        # its table says which designs it builds, and is checked
        if now.get(name) != old:
            page, _, block = name.partition("#")
            rep.err("base drift", f"'{block}' on {page} changed since the design was approved (another change archived?); take it in as a request "
                    f"(`cr add`, `ask {c.id} request ... --outcome amend`), `amend`, and update section 8 against the current text")
    for name in moved_items(c) if c.kind in CODE and rep.ok and not lock_drift(c) else ():
        rep.err("base drift", f"'{name}', which a story names, changed in the master since the design was approved: take it in as a request "
                f"(`cr add`, `ask {c.id} request ... --outcome amend`), `amend`, and check the plan against the current text")
    return rep
