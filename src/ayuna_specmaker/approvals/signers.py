"""The approvers: whose keys count, the names people see, and where the list is kept (design 6.2)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import NamedTuple

from ..util import die, read

SIG_NAMESPACE = "specmaker"
MIN_OPENSSH = (8, 1)
LINE_RE = re.compile(r'(\S+)\s+(?:(\S*namespaces="([^"]*)"\S*)\s+)?((?:ssh|sk|ecdsa)-\S+)\s+(\S+)(.*)')


class Approver(NamedTuple):
    """One line of the list. The name and the end date stand beside the key, where OpenSSH reads nothing: its own
    expiry field would make old signatures fail."""

    id: str
    keytype: str
    key: str
    name: str = ""
    ended: str = ""         # the first day on which the key signs nothing any more

    @property
    def hardware(self) -> bool:
        return self.keytype.startswith("sk-")

    def line(self) -> str:
        extra = "".join(f' {k}="{v}"' for k, v in (("name", self.name), ("ended", self.ended)) if v)
        return f'{self.id} namespaces="{SIG_NAMESPACE}" {self.keytype} {self.key}{extra}'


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


def parse_signers(path: Path) -> list[Approver]:
    """The entries that count for specmaker."""
    out = []
    for ln in read(path).splitlines():
        m = LINE_RE.match(ln.strip())
        if ln.strip().startswith("#") or not m:
            continue
        if m.group(3) is not None and SIG_NAMESPACE not in [x.strip() for x in m.group(3).split(",")]:
            continue
        extra = dict(re.findall(r'\b(name|ended)="([^"]*)"', m.group(6)))
        for who in m.group(1).split(","):
            out.append(Approver(who.strip('"'), m.group(4), m.group(5), extra.get("name", ""), extra.get("ended", "")))
    return out


def own_keys() -> tuple[Path, Path]:
    """Where `approvers add` keeps a key that it makes: on hardware, or in a file."""
    ssh = Path.home() / ".ssh"
    return ssh / "specmaker_ed25519_sk", ssh / "specmaker_ed25519"


def signing_key() -> Path | None:
    """What a person chose for specmaker comes before what they use for Git and for logging in."""
    env = os.environ.get("SPECMAKER_SIGNING_KEY")
    if env:
        return Path(env).expanduser()
    if own := next((k for k in own_keys() if k.is_file()), None):
        return own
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


def public_part(key: Path) -> str:
    """The key itself, without its type and comment. The file beside it is read first, so no passphrase is asked for."""
    beside = Path(f"{key}.pub")
    text = read(beside) if beside.is_file() else ""
    if not text:
        try:
            text = subprocess.run(["ssh-keygen", "-y", "-f", str(key)], stdout=subprocess.PIPE, text=True, timeout=120,
                                  check=False).stdout
        except (OSError, subprocess.SubprocessError):
            text = ""
    parts = text.split()
    return parts[1] if len(parts) > 1 else ""


def has_no_passphrase(key: Path) -> bool:
    """Anything that runs as this user can sign with such a key."""
    try:
        r = subprocess.run(["ssh-keygen", "-y", "-P", "", "-f", str(key)], capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def who_signs(by: str | None, today: str) -> tuple[Approver, Path, Path]:
    """(the approver whose key this is, the private key, the list). `by` is only needed for a key with several names."""
    require_openssh()
    signers = signers_file()
    if signers is None:
        die("decisions are signed here, but no approver is registered. A person sets up their key first, in a terminal of their own:\n\n"
            "    specmaker approvers add\n\nthen protects the list (see `approvers check`).", code=3)
    key = signing_key()
    if key is None:
        die("no SSH signing key found: set SPECMAKER_SIGNING_KEY=<path to private key> or git config user.signingkey, or make one with "
            "`specmaker approvers add`",
            code=3)
    mine = [a for a in parse_signers(signers) if a.key == public_part(key)]
    if not mine:
        die(f"{key} is not the key of an approver in {signers}; nothing recorded", code=3)
    if by:
        mine = [a for a in mine if a.id == by.strip()]
        if not mine:
            die(f"'{by.strip()}' is not the approver that {key} belongs to in {signers}; nothing recorded", code=3)
    if len({a.id for a in mine}) > 1:
        die(f"{key} belongs to several approvers ({', '.join(sorted({a.id for a in mine}))}): add --by <one of them>", code=3)
    a = mine[0]
    if a.ended and a.ended <= today:
        die(f"the key of {a.id} ended on {a.ended}; nothing recorded", code=3)
    if not a.name:
        die(f"{a.id} has no display name in {signers}, and the design shows who approved it: add it with "
            f"`specmaker approvers add --principal {a.id} --name \"<Your Name>\" --key <key>.pub`", code=3)
    return a, key, signers
