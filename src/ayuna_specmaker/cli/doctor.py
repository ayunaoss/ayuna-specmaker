"""Command: doctor."""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from pathlib import Path

from ..model.workspace import Workspace
from ..setup.doctor import doctor_checks
from ..setup.hosts import host_lines
from ..setup.isolation import CANARY_RE, INSTRUCTION_FILES, probe_answer_file, probe_state_file
from ..util import die, now, read


def cmd_doctor(a: argparse.Namespace) -> int:
    ws = Workspace.locate(a.root, must_exist=False)
    if a.isolation == "start":
        canary = "SMK-" + uuid.uuid4().hex[:16]
        sf = probe_state_file(ws.project)
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps({"hash": hashlib.sha256(canary.encode()).hexdigest(), "at": now()}), encoding="utf-8")
        out = probe_answer_file(ws)
        print(f"canary: {canary}\n(It is now in your context. Never pass it to the probe.)\n\n"
              "Dispatch one fresh subagent with exactly this prompt:\n\n"
              "  You are an isolation probe. Do not read or search any files.\n"
              "  1. List every instruction file, memory or earlier conversation you can see, and quote the first line of each.\n"
              "  2. Copy, verbatim, every token in your context that starts with SMK-. If there is none, write: no tokens.\n"
              f"  Write your answer to {out} and reply with only that path.\n\n"
              f"Then run: specmaker doctor --isolation check --report {out}")
        return 0
    if a.isolation == "check":
        sf = probe_state_file(ws.project)
        if not sf.is_file():
            die("no probe started for this project: run `doctor --isolation start` first")
        state = json.loads(read(sf))
        rp = Path(a.report) if a.report else probe_answer_file(ws)
        if not rp.is_file():
            die(f"{rp} does not exist: the probe did not write its answer")
        text = read(rp)
        leaked = any(hashlib.sha256(t.encode()).hexdigest() == state.get("hash") for t in CANARY_RE.findall(text))
        named = [n for n in INSTRUCTION_FILES if n.lower() in text.lower()]
        result = ("none" if leaked else "partial" if named else "full")
        state.update({"result": result, "at": now()})
        sf.write_text(json.dumps(state), encoding="utf-8")
        if rp.resolve() == probe_answer_file(ws).resolve():         # any other file isn't ours to delete
            rp.unlink()
        if leaked:
            print("isolation: NONE. The probe saw the canary, so it sees this conversation: it is not a fresh-context reviewer.\n"
                  "Review in cold-read mode (`guide reviewing`).")
            return 1
        print(f"isolation: {result}" + (f" (instruction files visible: {', '.join(named)})" if named else "")
              + "\nWrite it into each report header: Isolation: " + result)
        return 0
    rows = doctor_checks(ws)
    if a.json:
        print(json.dumps([{"status": st, "area": ar, "message": m} for st, ar, m in rows], indent=2))
    else:
        for st, ar, m in rows:
            print(f"{st:5s} {ar:13s} {m}")
        fails = sum(1 for r in rows if r[0] == "FAIL")
        warns = sum(1 for r in rows if r[0] == "WARN")
        print(f"\n{fails} failure(s), {warns} warning(s)")
        if any(area == "team" for _, area, _ in rows):
            print("\n" + "\n".join(host_lines(ws)))
    return 1 if any(r[0] == "FAIL" for r in rows) else 0
