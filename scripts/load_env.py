#!/usr/bin/env python3

from __future__ import annotations

import shlex
import sys
from pathlib import Path

from dotenv import dotenv_values


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: load_env.py <env-file>", file=sys.stderr)
        return 1

    env_path = Path(sys.argv[1]).expanduser()
    if not env_path.exists():
        return 0

    for key, value in dotenv_values(env_path).items():
        if value is None:
            continue
        print(f"export {key}={shlex.quote(value)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
