# check_env.py  (Python 3.12+)
# Venv aktifken çalıştır:  python check_env.py

from __future__ import annotations
import importlib
import sys

REQ = [
    ("PyQt6", "PyQt6", "6.6.1"),
    ("PyQt6-Qt6", "PyQt6.QtCore", "6.6.1"),  # dağıtım adı farklı, import yolu bu
    ("osmnx", "osmnx", "1.9.2"),
    ("geopandas", "geopandas", "0.14.3"),
    ("shapely", "shapely", "2.0.2"),
    ("folium", "folium", "0.15.1"),
    ("rustworkx", "rustworkx", "0.14.1"),
    ("pandas", "pandas", "2.2.0"),
    ("numpy", "numpy", "1.26.4"),
    ("numba", "numba", "0.59.0"),
    ("pyqtgraph", "pyqtgraph", "0.13.3"),
    ("matplotlib", "matplotlib", "3.8.2"),
    ("requests", "requests", "2.31.0"),
]

def get_version(dist_name: str, module_name: str) -> str | None:
    # Önce dist adıyla dene (PyQt6-Qt6 gibi durumlar için)
    try:
        from importlib.metadata import version
        return version(dist_name)
    except Exception:
        pass
    # Olmazsa modül adına düş
    try:
        from importlib.metadata import version
        return version(module_name)
    except Exception:
        return None

def main() -> int:
    print(f"Python: {sys.version.split()[0]}")
    print(f"Executable: {sys.executable}\n")

    ok = 0
    fail = 0

    for dist, mod, expected in REQ:
        try:
            importlib.import_module(mod)
            ver = get_version(dist, mod) or "unknown"
            status = "OK" if (expected is None or ver == expected or ver == "unknown") else "VERSION_MISMATCH"
            if status == "OK":
                ok += 1
                print(f"[OK]              {dist:<12} import={mod:<18} version={ver}")
            else:
                fail += 1
                print(f"[VERSION_MISMATCH] {dist:<12} import={mod:<18} installed={ver} expected={expected}")
        except Exception as e:
            fail += 1
            print(f"[FAIL]            {dist:<12} import={mod:<18} error={type(e).__name__}: {e}")

    print(f"\nSummary: OK={ok}  FAIL={fail}  TOTAL={ok+fail}")
    return 0 if fail == 0 else 1

if __name__ == "__main__":
    raise SystemExit(main())
