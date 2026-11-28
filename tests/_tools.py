"""Load the repository maintenance tools in `tools/` for tests."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def load_tool(name: str) -> ModuleType:
    """Import `tools/<name>.py` by path. The tools are not part of the wheel."""
    path = TOOLS / f"{name}.py"
    module_name = f"eatlas_tool_{name}"
    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


BENCH = ROOT / "bench"


def load_bench(name: str) -> ModuleType:
    """Import `bench/<name>.py` by path. Sibling bench modules resolve from BENCH."""
    if str(BENCH) not in sys.path:
        sys.path.insert(0, str(BENCH))
    module_name = f"eatlas_bench_{name}"
    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(module_name, BENCH / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load bench/{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module
