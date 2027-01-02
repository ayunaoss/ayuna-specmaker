"""A project that builds the design of another repository (design 4.10): `init --design-project ... --project ...` writes both names into project.md, with the
URL of that repository, which CI and people fetch from."""

from __future__ import annotations

import re
from collections.abc import Callable

from ..model.archived import archived_changes
from ..model.blocks import NAME
from ..model.master import has_master
from ..model.workspace import DESIGN_PROJECT, DESIGN_REPOSITORY, HERE, REPOSITORY, THIS_PROJECT, Workspace, project_rules
from ..system.repositories import FORMS, NOT_YET, design_repository, known_to_git, own_problem, own_repository, url_problem
from ..util import TEMPLATES, die, read
from .edits import put


def asked_link(ws: Workspace, design: str | None, name: str | None, url: str | None) -> bool:
    """Take what a person gave, or stop. True: project.md has to get it."""
    if not design and not name and not url:
        return False
    if not (design and name):
        die("--design-project and --project go together: the name of the project with the design, and the one that implementations.md there gives to this project")
    for option, said in (("--design-project", design), ("--project", name)):
        if not re.fullmatch(NAME, said) or said == HERE:
            die(f"{option}: '{said}' must be a kebab-case name, and not `{HERE}`, which is the project of the design")
    if design == name:
        die("--design-project and --project are two projects, so they have two names")
    if url and (why := url_problem(url)):
        die(f"--design-repository: {why}")
    if ws.linked:
        if (ws.design_project, ws.name) != (design, name):
            die(f"project.md says that this is '{ws.name}' of the design '{ws.design_project}'. Signed statements hold that name, so it doesn't change")
        if url and (known := design_repository(project_rules(ws))) and known != url:
            die(f"project.md says that the design is in {known}. If it moved, a person changes the line `- {DESIGN_REPOSITORY}:` there")
        return False
    if has_master(ws) or ws.change_ids() or archived_changes(ws):
        die("this project holds a design of its own, so it can't take one from another repository; nothing was created")
    if not url:
        die(f"--design-repository is missing: the URL of the repository with the design, {FORMS}. CI fetches the design from there. Nothing was created")
    ws.link(design, name)
    return True


def charter(ws: Workspace, there: str | None, design_url: str, url: str) -> str:
    """project.md (`there`, or a new one) with the URL of this repository, and for a new link both names and where the design is."""
    text = there if there is not None else read(TEMPLATES / "project.md")
    said = {REPOSITORY: url, **({DESIGN_PROJECT: ws.design_project, DESIGN_REPOSITORY: design_url, THIS_PROJECT: ws.name} if design_url else {})}
    for label, value in said.items():
        text = put(text, "Projects", label, value)
    return text


def asked_repository(ws: Workspace, said: str | None, ask: Callable[[str], str] | None) -> str:
    """The URL of this project's repository: what project.md has, the option, what Git knows, or a person's answer (`ask`)."""
    there = own_repository(ws)
    if there and not own_problem(ws):
        if said and said != there:
            die(f"project.md says that this repository is {there}. If it moved, a person changes the line `- {REPOSITORY}:` there")
        return there
    if not said and ask:
        known = known_to_git(ws)
        while bad_repository(said := ask("URL of this project's repository, or 'none yet'" + (f" [{known}]" if known else "") + ": ").strip() or known):
            print(bad_repository(said))
    said = said or known_to_git(ws)
    if why := bad_repository(said):
        die(f"--repository: {why}" if said else f"the URL of this project's repository is missing: give it with --repository, {FORMS}, or '{NOT_YET}' while the project is on this "
            "machine only. Nothing was changed")
    return said


def bad_repository(url: str) -> str:
    return "" if url == NOT_YET else url_problem(url)


def link_problem(ws: Workspace) -> str:
    """What is wrong with the names and the URL in project.md, or ""."""
    if not ws.linked:
        return ""
    if (not re.fullmatch(NAME, ws.name) or ws.name == HERE):
        return (f"project.md names the design project '{ws.design_project}' and not this one: add `- {THIS_PROJECT}: <name>` below it, with the kebab-case name that "
                "implementations.md there gives to this project")
    if not (url := design_repository(project_rules(ws))):
        return (f"project.md names the design project '{ws.design_project}' and not where its repository is: add `- {DESIGN_REPOSITORY}: <URL>` below it, "
                f"under `## Projects`. The user knows the URL: {FORMS}")
    return f"project.md, {DESIGN_REPOSITORY}: {why}" if (why := url_problem(url)) else ""
