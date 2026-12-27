# SPDX-License-Identifier: GPL-3.0-or-later
"""
igz_navcube - AutoCAD/Revit-style navigation cube overlay for IngeTrazo.

Version: 1.1.0
Author: Ezequiel Mendonça Rezende (ARK-Z Arquitetura Ltda)
License: GPL-3.0-or-later
"""
import importlib.util
import os
import sys

__version__ = "1.1.0"

_PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
_CORE_DIR = os.path.join(_PLUGIN_DIR, "core")


def _load_local_module(mod_name, file_path):
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load module {mod_name} from {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
    except Exception:
        sys.modules.pop(mod_name, None)
        raise
    return mod


_main_mod = _load_local_module(
    "_igz_navcube_main",
    os.path.join(_CORE_DIR, "igz_navcube.py"),
)

NavCubePlugin = _main_mod.NavCubePlugin
register = _main_mod.register
unregister = _main_mod.unregister


def setup(app=None, host=None):
    """Entry point IngeTrazo calls once at load (same thing as ``register``).

    Declared as a real function instead of ``setup = register`` because the
    community catalogue's static check looks for a top-level ``def setup``
    inside the package's ``__init__.py``.
    """
    return register(app=app, host=host)


__all__ = [
    "__version__",
    "NavCubePlugin",
    "register",
    "unregister",
    "setup",
]