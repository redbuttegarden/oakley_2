from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_ENV_FILE = Path.home() / ".config" / "oakley_2" / ".env"


def load_default_env() -> None:
    env_file = Path(os.environ.get("ENV_FILE", DEFAULT_ENV_FILE)).expanduser()
    if env_file.exists():
        load_dotenv(env_file, override=False)
