from __future__ import annotations

from pathlib import Path


# Local development shim so `python -m auto_stock_pool...` works from the repo
# root on Windows without requiring an editable install first.
_SHIM_DIR = Path(__file__).resolve().parent
_SRC_PACKAGE_DIR = _SHIM_DIR.parent / "src" / "auto_stock_pool"

if _SRC_PACKAGE_DIR.is_dir():
    __path__ = [str(_SRC_PACKAGE_DIR)]
else:
    __path__ = [str(_SHIM_DIR)]
