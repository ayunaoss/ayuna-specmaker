"""Where the other repositories of a system are (design 4.10): `## Projects` in project.md holds their URLs. People and CI fetch from there; specmaker
itself never does. Every project names its own repository, whichever way design and code are spread. A URL is about the repository and not the design, so a move to another host needs no new signature."""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlsplit

from ..markdown import scan, sections
from ..model.completions import completion_folders
from ..model.workspace import DESIGN_REPOSITORY, REPOSITORY, Workspace, git, project_rules
from ..util import Report, find_section

NOT_YET = "none yet"
FORMS = "https://<host>/<path>, ssh://<user>@<host>/<path> or <user>@<host>:<path>"
SCP_RE = re.compile(r"[A-Za-z0-9_][\w.-]*@[A-Za-z0-9][\w.-]*:[^\s:][^\s]*")
# a user name is short, and it isn't what a Git host hands out as an access token
TOKEN_RE = re.compile(r"(?i)^(?:gh[pousr]_|github_pat_|gl[a-z]*-|x-token|oauth|atat|atct|bbp_|pat-)|^[^@/:]{33,}")
SECRET = "the URL holds a user name or a secret, and project.md is committed: leave it out, and give Git the access in the settings of the machine"
ENTRY_RE = re.compile(r"[`*]*([^:`*]+?)[`*]*\s*:\s*`?([^`]*?)`?")


def url_problem(url: str) -> str:
    """Git runs programs for some forms of a URL, and this one is committed: only plain https and ssh, and no secret in it."""
    if "<" in url or ">" in url:
        return f"'{url}' is the example: write the URL itself"
    if "?" in url or "#" in url:
        return "the URL holds more than the address (from '?' or '#' on), which can be a secret, and project.md is committed: leave that out"
    if TOKEN_RE.search(url.split("@")[0].split("://")[-1]) and "@" in url:
        return SECRET
    if SCP_RE.fullmatch(url):
        return ""
    try:
        x = urlsplit(url)
        host = x.hostname
    except ValueError:
        return f"{_quoted(url)} is no URL; write {FORMS}"
    if x.password or x.username and x.scheme != "ssh":
        return SECRET
    if x.scheme not in ("https", "ssh") or not host or host.startswith("-") or not x.path.strip("/") or re.search(r"\s", url):
        return f"{_quoted(url)} is no URL of a repository; write {FORMS}"
    return ""


def _quoted(url: str) -> str:
    return "what stands there" if "@" in url else f"'{url}'"        # it could hold a secret, and CI logs are kept


def _same(url: str) -> str:
    """Two ways to write the same repository."""
    return re.sub(r"^(?:\w+://)?(?:[^@/]*@)?", "", url).replace(":", "/", 1).removesuffix("/").removesuffix(".git").lower()


def repositories(text: str) -> dict[str, str]:
    """Name -> what stands behind it under `## Projects` of a project.md without comments."""
    lines = scan(find_section(sections(text, 2), "projects") or "")
    return {m[1].strip().lower(): m[2].strip() for x in lines if not x.kind and (m := ENTRY_RE.fullmatch(x.shape.entry or ""))}


def design_repository(text: str) -> str:
    return repositories(text).get(DESIGN_REPOSITORY.lower(), "")


def own_repository(ws: Workspace) -> str:
    return repositories(project_rules(ws)).get(REPOSITORY.lower(), "") if (ws.root / "project.md").is_file() else ""


def known_to_git(ws: Workspace) -> str:
    """The URL that Git fetches from, if it can stand in project.md."""
    url = git(ws, "remote", "get-url", "origin") or ""
    return "" if url_problem(url) else url


def own_problem(ws: Workspace) -> str:
    """What is wrong with the URL of this project's own repository, or ""."""
    if not (url := own_repository(ws)):
        return (f"project.md doesn't say where this project's repository is: add `- {REPOSITORY}: <URL>` under `## Projects`, or a person runs `specmaker update`, which "
                f"asks for it. The user knows the URL: {FORMS}, or `{NOT_YET}` while the project is on this machine only")
    if url == NOT_YET and git(ws, "remote", "get-url", "origin"):
        return f"project.md, {REPOSITORY}: says `{NOT_YET}`, and Git fetches this project from somewhere: write that URL (`git remote get-url origin` prints it)"
    return f"project.md, {REPOSITORY}: {why}" if url != NOT_YET and (why := url_problem(url)) else ""


def not_shared(ws: Workspace) -> str:
    """A reminder while nobody else can get at the project, or ""."""
    return f"repository: `{NOT_YET}` (project.md), so neither CI nor other people can check this project" if own_repository(ws) == NOT_YET else ""


def check_repositories(ws: Workspace, projects: Iterable[str]) -> Report:
    """In the project of the design: each other project that builds something has its URL."""
    rep = Report()
    if ws.linked or not (names := sorted({*projects} - {ws.name})):
        return rep
    known = repositories(project_rules(ws))
    at, reported = {_same(u): REPOSITORY for u in [known.get(REPOSITORY.lower(), "")] if u and u != NOT_YET}, {d.parent.name for d in completion_folders(ws)}
    for name in names:
        url = known.get(name, "")
        if not url:
            rep.err("project.md", f"the repository of '{name}' is missing: ask the user for its URL, and add `- {name}: <URL>` under `## Projects`, "
                    f"or `- {name}: {NOT_YET}` if nobody has created it")
        elif url != NOT_YET and (why := url_problem(url)):
            rep.err("project.md", f"the repository of '{name}': {why}")
        elif url == NOT_YET and name in reported:
            rep.err("project.md", f"the repository of '{name}' is `{NOT_YET}`, and that project has reported what it built: write its URL")
        elif url != NOT_YET and (twice := at.setdefault(_same(url), name)) != name:
            rep.err("project.md", f"the repository of '{name}' is also that of '{twice}': each project has its own")
    return rep
