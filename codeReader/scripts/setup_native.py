"""Copy vendored ZBar DLLs into the active pyzbar package directory."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    native_dir = repo_root / "native" / "win64"
    required = ("libzbar-64.dll", "libiconv.dll")

    if sys.platform != "win32":
        print("setup_native: Windows-only step, skipped")
        return 0

    try:
        import pyzbar
    except ImportError as exc:
        print("pyzbar is not installed. Run: pip install -r requirements.txt", file=sys.stderr)
        raise SystemExit(1) from exc

    pyzbar_dir = Path(pyzbar.__file__).resolve().parent
    for name in required:
        source = native_dir / name
        if not source.is_file():
            print(f"Missing vendored file: {source}", file=sys.stderr)
            return 1
        dest = pyzbar_dir / name
        shutil.copy2(source, dest)
        print(f"Copied {name} -> {dest}")

    from pyzbar.pyzbar import decode  # noqa: F401

    print("pyzbar OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
