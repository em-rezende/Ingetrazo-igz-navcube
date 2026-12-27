# SPDX-License-Identifier: GPL-3.0-or-later
"""Core modules for igz_navcube."""
from .core import (
    CORNERS,
    Host,
    IngeTrazoHost,
    NavCubeSettings,
    OPACITY_RANGE,
    SIZE_RANGE,
    _host_language,
    apply_icon_size,
    load_icon,
    load_language,
    toolbar_icon_size,
    tr,
)
from .dialogs import SettingsDialog
from .igz_navcube import NavCubePlugin, register, unregister
from . import navcube_math
from .overlay import NavCubeOverlay

__all__ = [
    "CORNERS",
    "Host",
    "IngeTrazoHost",
    "NavCubeSettings",
    "OPACITY_RANGE",
    "SIZE_RANGE",
    "SettingsDialog",
    "NavCubePlugin",
    "NavCubeOverlay",
    "navcube_math",
    "_host_language",
    "apply_icon_size",
    "load_icon",
    "load_language",
    "toolbar_icon_size",
    "tr",
    "register",
    "unregister",
]