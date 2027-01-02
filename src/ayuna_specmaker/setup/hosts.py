"""What the Git host must enforce for a team. Without it, team mode is only a convention (design 9)."""

from __future__ import annotations

from ..model.workspace import Workspace, git
from ..util import VERSION

CONTROLS = ("no self-approval", "approval renewed after changes", "audit and project tests pass", "branch up to date", "no administrator bypass")
# checked in the hosts' documentation on 2026-12-28 and 2027-01-02, in the order of CONTROLS
HOSTS = {
    "GitHub": (
        "always so",
        "'Dismiss stale pull request approvals when new commits are pushed'",
        "'Require status checks to pass before merging', with the job of the audit",
        "'Require branches to be up to date before merging'",
        "'Do not allow bypassing the above settings', which is off by default"),
    "GitLab": (
        "'Prevent approval by merge request creator' (Premium, Ultimate)",
        "'Remove all approvals when commits are added to the source branch' (Premium, Ultimate)",
        "'Pipelines must succeed', which also blocks a merge request without a pipeline",
        "merge method 'Merge commit with semi-linear history', without automatic rebase, because that runs no new pipeline",
        "only a convention: its documentation doesn't say that administrators can be held to these rules"),
    "Bitbucket": (
        "merge check 'Minimum number of approvals': the author's own approval doesn't count",
        "'Reset approvals when the source branch is modified' (Premium)",
        "'Minimum number of successful builds for the last commit with no failed builds and no in progress builds'",
        "'Maximum number of commits behind destination branch', set to 0",
        "'Prevent a merge with unresolved merge checks' (Premium): without it the merge checks only warn"),
    "Azure DevOps": (
        "leave 'Allow requestors to approve their own changes' off",
        "'Reset all code reviewer votes' when there are new changes",
        "a required build validation policy",
        "build expiration 'Immediately when <branch> is updated'",
        "give nobody 'Bypass policies when completing pull requests' or '... when pushing'; no group has them by default"),
}
CHECK = f"uvx ayuna-specmaker@{VERSION} guide ci > /tmp/specmaker-ci.sh && sh /tmp/specmaker-ci.sh"
CONVENTION = "without branch protection and CI, team mode is only a convention"


def host_of(ws: Workspace) -> str | None:
    url = (git(ws, "remote", "get-url", "origin") or "").lower()
    return next((name for part, name in (("github", "GitHub"), ("gitlab", "GitLab"), ("bitbucket", "Bitbucket"), ("dev.azure", "Azure DevOps"), ("visualstudio", "Azure DevOps"))
                 if part in url), None)


def host_lines(ws: Workspace) -> list[str]:
    """What to set on the project's host, or on all of them when it can't be told."""
    host = host_of(ws)
    out = ["The Git host must enforce this, because specmaker can't:"]
    for name in [host] if host else HOSTS:
        out += [f"  {name}", *(f"    {what}: {how}" for what, how in zip(CONTROLS, HOSTS[name], strict=True))]
    return [*out, "  No self-approval doesn't help when an agent opens the pull request under another account."]


def ci_lines(ws: Workspace) -> list[str]:
    """The offer of the check of pull requests, the same on every host. It needs this workspace on main, so it comes in a later pull request."""
    if git(ws, "grep", "--quiet", "-e", "ayuna-specmaker@", "--", "*.yml", "*.yaml", "*Jenkinsfile*") is not None:
        return []
    return [f"CI: once this is on main, let your Git host check every pull request, in a pull request of its own. On any host, the job runs: {CHECK}",
            "  It needs two settings: SPECMAKER_BASE, the target branch, and SPECMAKER_APPROVERS, the content of your list of approvers. `uvx specmaker` would run another project"]
