"""`init --site`: a file for Zensical, which shows the design as a website (design 3.6). No project needs it."""

from __future__ import annotations

import json
import os
import re

from ..model.workspace import Workspace
from ..util import TEMPLATES, read
from .edits import Edit, Plan, usable

ZENSICAL = "0.1.8"                  # checked for known weaknesses with each release of specmaker
SITE_AT = "zensical.toml"


def plan_site(ws: Workspace) -> Plan:
    """The file, unless there is one: that is the person's own."""
    plan, f = Plan([], [], []), ws.project / SITE_AT
    if os.path.lexists(f):
        plan.notes.append(f"kept    {SITE_AT} (already exists)")
    elif usable(plan, ws, f):
        text = read(TEMPLATES / SITE_AT)
        values = {"version": ZENSICAL, "name": json.dumps(f"{ws.project.name}: design", ensure_ascii=False),
                  "design": json.dumps(ws.design.relative_to(ws.project).as_posix())}
        text = re.sub(r"\{(version|name|design)\}", lambda m: values[m[1]], text)
        plan.edits.append(Edit(f, text, "the design as a website"))
    if plan.edits or f.is_file():
        plan.notes.append(f"the website: `uvx zensical@{ZENSICAL} serve`. It writes site/ and .cache/, which belong into .gitignore. "
                          "It is a beta, and diagrams load a script from unpkg.com in the browser")
    return plan
