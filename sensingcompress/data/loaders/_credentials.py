import os
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_REPO_ROOT / ".env")


def require(var: str) -> str:
    val = os.environ.get(var)
    if not val:
        raise RuntimeError(
            f"Missing credential {var!r}. "
            f"Copy .env.example to .env at the repo root and fill it in."
        )
    return val
