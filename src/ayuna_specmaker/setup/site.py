"""The website: zensical.toml and the landing page docs/index.md show the design in docs/design/ (design 3.6). Both files are
the person's own. The script keeps only a marked part of each: the components in build order, and the design's entry in the
navigation. The pages are plain Markdown, so nothing else needs the website."""

from __future__ import annotations

import json
import re

import tomlkit
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import Array

from ..model.blocks import IMPLEMENTATIONS, INDEX, capability, component_page
from ..model.header import FINISHED, record_status
from ..model.master import Pages, load_master
from ..model.record import record_ids
from ..model.roadmap import ROADMAP_FILE
from ..model.workspace import SITE_FILES, Workspace
from ..system.order import build_order, component_table, components
from ..util import TEMPLATES, read
from . import block
from .edits import Edit, Plan, like, raw, usable

ZENSICAL = "0.1.8"                  # checked for known weaknesses with each release of specmaker
LANDING_AT, SITE_AT = SITE_FILES
NAV_START, NAV_END = "# specmaker:start", "# specmaker:end"
NAV_RE = re.compile(rf"(?ms)^[ \t]*{NAV_START}[^\n]*\n.*?^[ \t]*{NAV_END}[^\n]*$")
_HERE = "specmaker puts the design here"


def landing_part(pages: Pages) -> str:
    """The marked part of docs/index.md."""
    table = component_table(pages, "design/") or ["No component is designed yet."]
    return "\n".join([block.START, "## Components", "", *table, "", f"[The overall design](design/{INDEX})", block.END])


def nav_part(ws: Workspace, pages: Pages, done: str = "", roadmap: bool = False) -> str:
    """The marked part of `nav`: the design in the order it is built. `done`: a record that is being finished now.
    `roadmap`: there will be one, which the move puts into docs/design/."""
    def entry(name: str, inside: str | list[str]) -> str:
        said = json.dumps(name, ensure_ascii=False)
        return f"    {{ {said} = {json.dumps(inside, ensure_ascii=False)} }}," if isinstance(inside, str) else f"    {{ {said} = [{', '.join(inside)}] }},"
    out = [f"  {NAV_START} - the script keeps the lines up to the end mark", '  { "Design" = [', f'    "design/{INDEX}",']
    if roadmap or (ws.design / ROADMAP_FILE).is_file():
        out.append(entry("Roadmap", f"design/{ROADMAP_FILE}"))
    if IMPLEMENTATIONS in pages:
        out.append(entry("Implementations", f"design/{IMPLEMENTATIONS}"))
    for name in build_order(components(pages)):
        own = sorted(p for p in pages if p.startswith(f"{name}/") and capability(p))
        out.append(entry(name, [f'"design/{component_page(name)}"', *(f'"design/{p}"' for p in own)]))
    records = [cid for cid in record_ids(ws) if cid == done or record_status(ws, cid) in FINISHED]
    if records:
        out.append(entry("Decisions", [f'"design/decisions/{cid}.md"' for cid in records]))
    return "\n".join([*out, "  ] },", f"  {NAV_END}"])


def with_nav(text: str, part: str) -> str | None:
    """zensical.toml with this part, or None when a person has to put it in. Nothing else in the file changes."""
    plain = text.replace("\r\n", "\n")
    try:
        new = NAV_RE.sub(lambda _: part, plain, count=1) if NAV_RE.search(plain) else _extended(plain, part)
        tomlkit.parse(new or "")
    except TOMLKitError:
        return None
    return like(new, text) if new else None


def _extended(text: str, part: str) -> str | None:
    """With the part at the end of `nav`. Its paths count from docs/, so another `docs_dir` is the person's to change, except
    the one that `init --site` of 1.0 wrote for a website of the design alone."""
    doc = tomlkit.parse(text)
    project = doc.get("project")
    if not isinstance(project, dict):
        return None
    place, nav = str(project.get("docs_dir", "docs")).strip("/"), project.get("nav")
    if place == "docs/design" and nav is None:
        project["docs_dir"] = "docs"
        project["nav"] = nav = tomlkit.value('[\n  { "Home" = "index.md" },\n]')
    elif place != "docs" or not isinstance(nav, Array):
        return None
    nav.append(_HERE)
    return re.sub(rf'[ \t]*\n?[ \t]*"{_HERE}"[ \t]*,?[ \t]*\n?', lambda _: f"\n{part}\n", tomlkit.dumps(doc), count=1)


def site_problem(ws: Workspace, pages: Pages) -> list[str]:
    """Where the marked parts of the website aren't what the design says. A file without marks is the person's alone."""
    out = []
    landing, site = ws.project / LANDING_AT, ws.project / SITE_AT
    if landing.is_file() and (why := block.problem(raw(landing))):
        out.append(f"{LANDING_AT} {why}")
    elif landing.is_file() and block.written(raw(landing)) not in (None, landing_part(pages)):
        out.append(f"the list of components in {LANDING_AT} is not up to date: `specmaker update` writes it again")
    if site.is_file() and (m := NAV_RE.search(raw(site).replace("\r\n", "\n"))) and m[0] != nav_part(ws, pages):
        out.append(f"the design's part of the navigation in {SITE_AT} is not up to date: `specmaker update` writes it again")
    return out


def site_edits(ws: Workspace, pages: Pages, done: str = "") -> list[Edit]:
    """What brings the marked parts up to date, in files that have them."""
    out = []
    landing, site = ws.project / LANDING_AT, ws.project / SITE_AT
    if landing.is_file() and not block.problem(old := raw(landing)) and block.written(old) is not None:
        out.append(Edit(landing, block.with_block(old, landing_part(pages)), "the list of components on the landing page"))
    if site.is_file() and NAV_RE.search((old := raw(site)).replace("\r\n", "\n")) and (new := with_nav(old, nav_part(ws, pages, done))):
        out.append(Edit(site, new, "the design in the navigation of the website"))
    return [e for e in out if e.new != raw(e.path)]


def plan_site(ws: Workspace, pages: Pages | None = None, roadmap: bool = False) -> Plan:
    """Both files: new ones, or the marked part in those that are there."""
    plan, pages = Plan([], [], []), load_master(ws).pages if pages is None else pages
    landing, site = ws.project / LANDING_AT, ws.project / SITE_AT
    if usable(plan, ws, landing):
        old = raw(landing)
        if why := block.problem(old):
            plan.leave(f"{LANDING_AT} {why}: repair it by hand and run this again")
        else:
            text = block.with_block(old or _welcome(ws), landing_part(pages))
            plan.edits.extend([Edit(landing, text, "the landing page of the website", settings=bool(old))] if text != old else [])
    if usable(plan, ws, site):
        old, part = raw(site), nav_part(ws, pages, roadmap=roadmap)
        new = with_nav(old, part) if old else _config(ws, part)
        if new is None:
            plan.notes.append(f"{SITE_AT} has no `nav` that a program can extend, so the website lists the pages by name. For the design in "
                              "build order, give it `docs_dir = \"docs\"` and these lines in `nav = [ ... ]`, with your own pages around them:\n" + part)
        elif new != old:
            plan.edits.append(Edit(site, new, "the website", settings=bool(old)))
    return plan


def website_note() -> str:
    return (f"the website: `uvx zensical@{ZENSICAL} serve`. It writes site/ and .cache/, which belong into .gitignore. "
            "It is a beta, and diagrams load a script from unpkg.com in the browser")


def _welcome(ws: Workspace) -> str:
    return f"# {ws.project.name}\n\nThe design of {ws.project.name}, component by component. Write here what a visitor should read first.\n"


def _config(ws: Workspace, part: str) -> str:
    values = {"version": ZENSICAL, "name": json.dumps(ws.project.name, ensure_ascii=False), "nav": part}
    return re.sub(r"\{(version|name|nav)\}", lambda m: values[m[1]], read(TEMPLATES / SITE_AT))


def without_marked(name: str, text: str) -> str:
    """The person's part of a website file: what the script keeps there is no edit of theirs."""
    text = text.replace("\r\n", "\n")
    return (block.without_block(text) if block.START in text and not block.problem(text) else text) if name == LANDING_AT else NAV_RE.sub("", text)
