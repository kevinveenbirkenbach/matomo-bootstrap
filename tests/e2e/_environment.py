from __future__ import annotations

import os
from collections import ChainMap
from pathlib import Path


def values(file: str) -> ChainMap[str, str]:
    """Returns: the environment, and behind it the values of a file of this folder."""
    lines = Path(__file__).with_name(file).read_text(encoding="utf-8").splitlines()
    return ChainMap(os.environ, dict(line.split("=", 1) for line in lines))
