#!/usr/bin/env python3
"""Prove that guardrails fire: write a violating file, run the check, expect its message, delete the file.

Usage (from the repository root):  python3 probe.py guardrail-probes.json [name-filter]

{
  "command": "npx eslint {file}",
  "probes": [
    {"name": "axios in shared hook", "file": "src/shared/useZzProbe.ts",
     "content": "import axios from 'axios';\nexport const p = axios;\n", "expect": "Only src/shared/api/ knows axios"},
    {"name": "control: hook may use React", "file": "src/shared/useZzProbe.ts",
     "content": "import { useState } from 'react';\nexport const useP = () => useState(0);\n"}
  ]
}

With "expect": the command must fail AND print that text. Without: the command must pass (control).
A probe may override "command". Commands run without a shell. A command without {file} (whole-project
checks such as Maven) is first run unprobed and must be green, otherwise a red probe proves nothing.
Existing files are never overwritten.
"""
import json
import shlex
import shutil
import signal
import subprocess
import sys
from pathlib import Path


def run(command: str, file: str = "") -> tuple[int, str]:
    args = [a.replace("{file}", file) for a in shlex.split(command)]
    args[0] = shutil.which(args[0]) or args[0]  # finds npx.cmd on Windows
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return p.returncode, p.stdout


def check(probe: dict, command: str, root: Path) -> str | None:
    """Returns the problem, or None if the probe behaved as expected."""
    path = (root / probe["file"]).resolve()
    if not path.is_relative_to(root):
        return "file is outside the repository"
    if path.exists():
        return "file already exists, refusing to overwrite"
    new_dirs = [d for d in path.parents if not d.exists()]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(probe["content"], encoding="utf-8")
        code, out = run(command, probe["file"])
    finally:
        path.unlink(missing_ok=True)
        for d in new_dirs:
            if d.exists() and not any(d.iterdir()):
                d.rmdir()
    tail = "\n" + "\n".join(out.strip().splitlines()[-8:])
    if "expect" not in probe:
        return None if code == 0 else f"control should pass, exit {code}{tail}"
    if code == 0:
        return "NOT CAUGHT: check passed"
    # Formatters wrap long lines, so compare without whitespace.
    squash = lambda s: "".join(s.split())
    return None if squash(probe["expect"]) in squash(out) else f"failed for another reason{tail}"


def main() -> int:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # run the cleanup when killed
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    probes = [p for p in spec["probes"] if only in p["name"]]
    if not probes:
        print("no probes selected")
        return 1
    commands = [p.get("command", spec.get("command")) for p in probes]
    if None in commands:
        print("every probe needs a command (own or top-level)")
        return 1
    for c in sorted({c for c in commands if "{file}" not in c}):
        code, out = run(c)
        if code:
            print(f"baseline is red, fix it first: {c}\n" + "\n".join(out.strip().splitlines()[-15:]))
            return 1
    failed = 0
    for probe, command in zip(probes, commands):
        problem = check(probe, command, Path.cwd().resolve())
        failed += problem is not None
        print(f"{'ok  ' if problem is None else 'FAIL'} {probe['name']}" + (f": {problem}" if problem else ""))
    print(f"{len(probes) - failed}/{len(probes)} probes ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
