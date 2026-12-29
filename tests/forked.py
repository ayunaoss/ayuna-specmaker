"""Runs `specmaker` in a fork of a process that has loaded it already. Each command still has a process of its own,
as isolated as a new one, and the tests save the start-up time of Python. test_setup.py also runs the installed command."""

from __future__ import annotations

import atexit
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path


def serve() -> None:
    from ayuna_specmaker.cli.main import main
    for line in iter(sys.stdin.readline, ""):
        job = json.loads(line)
        pid = os.fork()
        if pid == 0:
            os._exit(_child(main, job))
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        sys.stdout.write(f"{code}\n")
        sys.stdout.flush()


def _child(main, job: dict) -> int:
    code: object = 1
    try:
        for fd, name, how in ((0, job["in"], os.O_RDONLY), (1, job["out"], os.O_WRONLY), (2, job["err"], os.O_WRONLY)):
            f = os.open(name, how)
            os.dup2(f, fd)
            os.close(f)
        os.environ.clear()
        os.environ.update(job["env"])
        os.chdir(job["cwd"])
        sys.argv = ["specmaker", *job["args"]]
        code = main()
    except SystemExit as e:
        code = e.code
        if isinstance(code, str):
            print(code, file=sys.stderr)
    except BaseException:  # noqa: BLE001 - as Python itself ends on an uncaught exception
        traceback.print_exc()
    sys.stdout.flush()
    sys.stderr.flush()
    return code if isinstance(code, int) else 1 if code else 0


_server: subprocess.Popen | None = None
_files: list[Path] = []


def run(args: list[str], cwd: Path, env: dict[str, str] | None = None, say: str = "") -> subprocess.CompletedProcess:
    """`say`: what a person types, one line for each question."""
    global _server
    if _server is None or _server.poll() is not None:
        _server = subprocess.Popen([sys.executable, __file__], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        folder = tempfile.TemporaryDirectory(prefix="specmaker-out-")
        _files[:] = [Path(folder.name) / "out", Path(folder.name) / "err", Path(folder.name) / "in"]
        atexit.register(folder.cleanup)
        atexit.register(_server.stdin.close)
    for f in _files:
        f.write_bytes(b"")
    _files[2].write_text(say, encoding="utf-8")
    _server.stdin.write(json.dumps({"args": args, "cwd": str(cwd), "env": env or dict(os.environ), "out": str(_files[0]), "err": str(_files[1]), "in": str(_files[2])}) + "\n")
    _server.stdin.flush()
    code = _server.stdout.readline()
    if not code:
        raise RuntimeError("the process that runs specmaker for the tests ended")
    out, err = (f.read_text(encoding="utf-8") for f in _files[:2])
    return subprocess.CompletedProcess(["specmaker", *args], int(code), out, err)


if __name__ == "__main__":
    serve()
