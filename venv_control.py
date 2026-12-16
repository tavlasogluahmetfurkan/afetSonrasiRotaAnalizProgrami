"""Kurulu paketleri requirements.txt ile karşılaştırır.

Venv içindeki Python ile çalıştır:  venv\\Scripts\\python venv_control.py
"""

from __future__ import annotations

import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"


def main() -> int:
    print(f"Python: {sys.version.split()[0]}  ({sys.executable})\n")
    problems = 0
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, _, expected = line.partition("==")
        try:
            installed = version(name)
        except PackageNotFoundError:
            status = "EKSİK"
        else:
            status = "TAMAM" if installed == expected else f"FARKLI SÜRÜM (kurulu: {installed})"
        problems += status != "TAMAM"
        print(f"{name:<12} {expected:<8} {status}")
    print("\nHer şey hazır." if not problems else f"\n{problems} pakette sorun var.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
