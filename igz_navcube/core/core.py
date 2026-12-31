# SPDX-License-Identifier: GPL-3.0-or-later
"""
igz_navcube.core.core - Translations (KEYS), persisted settings, and host adapter.

Version: 1.1.1
Author: Ezequiel Mendonça Rezende (ARK-Z Arquitetura Ltda)
License: GPL-3.0-or-later
"""
import json
import os
import re
import time
import traceback
import unicodedata
from dataclasses import dataclass, fields

from PySide6.QtCore import QByteArray, QLocale, QRect, QSettings, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QIconEngine,
    QPainter,
    QPalette,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget

try:                                    # Qt6: lives in its own module
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:                     # pragma: no cover
    QOpenGLWidget = None

_PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_I18N_DIR = os.path.join(_PACKAGE_DIR, "i18n")
_ICONS_DIR = os.path.join(_PACKAGE_DIR, "icons")
DEFAULT_LOCALE = "en-US"
_strings = {}
_svg_cache: dict[str, str] = {}
_renderer_cache: dict[tuple[str, str, str], QSvgRenderer] = {}


# ------------------------------------------------------------------ i18n
def _read_json(locale):
    try:
        with open(os.path.join(_I18N_DIR, f"{locale}.json"), "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _host_language() -> str:
    """Retorna o idioma atual do IngeTrazo (código tipo 'en-US', 'pt-BR')."""
    try:
        from core.i18n import current_language
        lang = current_language()
        if lang:
            return str(lang).replace("_", "-")
    except Exception:
        pass
    return QLocale().name().replace("_", "-")


def _host_tr(text):
    """Translate ``text`` with IngeTrazo's own catalogue, when available.

    The host's menus use its translation for every language it ships (27
    today), while this plugin only bundles 7. Matching through
    ``core.i18n.tr`` keeps the Visual Styles and Projection commands working
    in the other languages even when the plugin's own labels fall back to
    English.
    """
    try:
        from core.i18n import tr as host_tr
        return host_tr(text)
    except Exception:
        return text


def _locale_candidates(locale):
    """Translation files that may serve ``locale``, best match first.

    IngeTrazo reports the selected code (``pt-BR``, ``zh-CN``…), while the
    bundled files use the base language where that is unambiguous.  The two
    Chinese catalogues are kept apart on purpose: the plugin ships Simplified
    Chinese (``zh.json``) only, so ``zh-TW`` stays in English instead of
    showing Simplified text.
    """
    yield locale
    base = locale.split("-")[0]
    if base == "zh":
        if locale in ("zh-CN", "zh-SG") or locale.startswith("zh-Hans"):
            yield "zh"
    elif base != locale:
        yield base


def load_language(locale=None):
    """Load en-US (base keys) and overlay the requested locale, if a file exists."""
    global _strings
    data = _read_json(DEFAULT_LOCALE)
    locale = locale or _host_language()
    if locale != DEFAULT_LOCALE:
        for candidate in _locale_candidates(locale):
            extra = _read_json(candidate)
            if extra:
                data.update(extra)
                break
    _strings = data


def tr(key, **kwargs):
    """Translate a KEY. Falls back to the key itself so missing strings are visible."""
    if not _strings:
        load_language()
    text = _strings.get(key, key)
    try:
        return text.format(**kwargs) if kwargs else text
    except (KeyError, IndexError):
        return text


# -------------------------------------------------------------- settings
CORNERS = ("top_right", "top_left", "bottom_right", "bottom_left")
OPACITY_RANGE = (10, 100)
SIZE_RANGE = (80, 300)


@dataclass
class NavCubeSettings:
    enabled: bool = False
    opacity: int = 60            # idle opacity, in percent
    size: int = 120              # cube edge area, in pixels
    corner: str = "top_right"
    hover_opaque: bool = True    # become 100% opaque while the mouse is over it
    animate: bool = True
    orbit_selection: bool = False  # orbit around the selection centre, not the target
    show_home_btn: bool = True
    show_arrows: bool = True
    show_compass: bool = True
    show_perspective_btn: bool = True
    show_visual_styles: bool = True

    _ORG = "IngeTrazo"
    _APP = "igz_navcube"

    @classmethod
    def load(cls):
        qs = QSettings(cls._ORG, cls._APP)
        s = cls()
        for f in fields(cls):
            default = getattr(s, f.name)
            value = qs.value(f.name, default, type=type(default))
            setattr(s, f.name, value)
        s.clamp()
        return s

    def save(self):
        qs = QSettings(self._ORG, self._APP)
        for f in fields(self):
            qs.setValue(f.name, getattr(self, f.name))

    def clamp(self):
        self.opacity = max(OPACITY_RANGE[0], min(OPACITY_RANGE[1], int(self.opacity)))
        self.size = max(SIZE_RANGE[0], min(SIZE_RANGE[1], int(self.size)))
        if self.corner not in CORNERS:
            self.corner = "top_right"

    def update_from(self, other):
        for f in fields(self):
            setattr(self, f.name, getattr(other, f.name))

    def copy(self):
        c = NavCubeSettings()
        c.update_from(self)
        return c


# ----------------------------------------------------------- host adapter
class Host:
    """Everything the plugin needs from IngeTrazo.

    Camera vectors are world-space tuples (x, y, z) in a Z-up system:
      toward = direction from the target (orbit center) to the eye
      up     = camera up vector
    """

    def main_window(self):
        raise NotImplementedError

    def viewport_widget(self):
        """QWidget that displays the 3D scene; the overlay is parented to it."""
        raise NotImplementedError

    def get_camera(self):
        """Return (toward, up)."""
        raise NotImplementedError

    def set_camera(self, toward, up, pivot=None):
        """Orient the camera keeping the current distance.

        ``pivot`` is an optional orbit centre (world-space Z-up). When it is
        ``None`` the camera keeps its current target.
        """
        raise NotImplementedError

    def selection_pivot(self):
        """World-space Z-up centre of the current selection, or ``None``.

        ``None`` when the host has no selection API or nothing selected has a
        place in space; the caller then keeps the current camera target.
        """
        return None

    def add_toolbar(self, toolbar):
        raise NotImplementedError

    def standard_view(self, name: str, pivot=None) -> bool:
        """Put the view on a standard orientation (same presets as ``Standard Views``).

        Uses the public ``OrbitCamera.set_view(name)`` first and refreshes the
        viewport, so the plugin never depends on the window's private
        ``_on_standard_view``; that call is kept only as a fallback for older
        hosts that have no ``set_view``.

        ``pivot`` is an optional orbit centre (world-space Z-up): the view
        orientation comes from the preset and the target moves to the pivot.

        name ∈ {'top','bottom','front','back','right','left','iso'}.
        Returns True when applied; otherwise the caller keeps the old
        ``frame_for_direction`` path.
        """
        vp = self.viewport_widget()
        cam = getattr(vp, "camera", None) if vp is not None else None
        set_view = getattr(cam, "set_view", None)
        applied = False
        if callable(set_view):
            try:
                set_view(name)
                applied = True
            except Exception:
                traceback.print_exc()

        if not applied:
            win = self.main_window()
            fn = getattr(win, "_on_standard_view", None) if win is not None else None
            if not callable(fn):
                return False
            try:
                fn(name)
                applied = True
            except Exception:
                traceback.print_exc()
                return False

        # Moving only the target leaves the exact preset angles untouched
        # (``place`` would clamp Top/Bottom to 89°). The eye follows the
        # target, so the selection is centred while the view stays exact.
        if pivot is not None:
            self._retarget_camera(pivot)

        invalidate = getattr(self, "_invalidate_viewport_caches", None)
        if callable(invalidate):
            invalidate(vp)
        elif vp is not None:
            vp.update()
        return True

    def _retarget_camera(self, pivot):
        """Move the camera target to a Z-up world point, keeping the pose."""
        return None

    def get_perspective(self):
        """Return True if perspective projection is active, False otherwise."""
        return True

    def set_perspective(self, enabled: bool):
        """Set perspective (True) or parallel/orthographic (False) projection."""
        raise NotImplementedError

    def get_visual_style(self):
        """Return active visual style key/name if available, else None."""
        return None

    def set_visual_style(self, style_key: str):
        """Apply a visual style key/name if available."""
        raise NotImplementedError

    def get_style_flag(self, flag_key: str) -> bool:
        """Return state of a style flag (toggle_xray, edges, profiles, back_edges)."""
        return False

    def set_style_flag(self, flag_key: str, enabled: bool) -> bool:
        """Toggle or set a style flag (toggle_xray, edges, profiles, back_edges)."""
        return False


_CAM_NAMES = ("camera", "cam", "_camera", "_cam", "active_camera")
_EYE_NAMES = ("eye", "position", "pos", "location")
_TGT_NAMES = ("target", "center", "look_at", "lookat", "focus", "pivot")
_UP_NAMES = ("up", "up_vector")

#: IngeTrazo translates its menus, so these are the ``Camera`` / ``Style``
#: titles in the languages this plugin ships (``_norm_label`` removes the
#: accents: ``Cámara``/``Câmera``/``Caméra`` all become ``camara``/``camera``).
_CAMERA_MENU_TITLES = frozenset({"camera", "camara", "kamera", "相机"})
_STYLE_MENU_TITLES = frozenset({"style", "estilo", "stile", "stil", "样式"})

#: English label of every style/flag the host menu offers. The translated
#: label from this plugin's i18n is tried first, then these.
_STYLE_LABELS = {
    "default": ("Default",),
    "architectural": ("Architectural",),
    "shaded": ("Shaded",),
    "hidden_line": ("Hidden line", "Hidden Line"),
    "monochrome": ("Monochrome",),
    "wireframe": ("Wireframe",),
    "xray": ("X-ray", "Xray"),
    "toggle_xray": ("Toggle X-ray", "Toggle Xray"),
    "edges": ("Edges",),
    "profiles": ("Profiles",),
    "back_edges": ("Back edges",),
}

#: English source strings of the host's style menu; ``_host_tr`` turns them
#: into the host's current language, whatever it is.
_STYLE_SOURCE = {
    "default": "Default",
    "architectural": "Architectural",
    "shaded": "Shaded",
    "hidden_line": "Hidden line",
    "monochrome": "Monochrome",
    "wireframe": "Wireframe",
    "xray": "X-ray",
    "toggle_xray": "Toggle X-ray",
    "edges": "Edges",
    "profiles": "Profiles",
    "back_edges": "Back edges",
}


def _first_attr(obj, names):
    for n in names:
        if hasattr(obj, n):
            v = getattr(obj, n)
            if callable(v):
                try:
                    v = v()
                except Exception:
                    continue
            return n, v
    return None, None


def _to_tuple(v):
    x = getattr(v, "x", None)
    if callable(x):                              # QVector3D
        return (float(v.x()), float(v.y()), float(v.z()))
    if x is not None:                            # simple object with .x .y .z
        return (float(v.x), float(v.y), float(v.z))
    return tuple(float(c) for c in v)[:3]        # tuple / list / numpy array


def _like(old, tup):
    """Build a value of the same kind as `old` from a 3-tuple."""
    try:
        if callable(getattr(old, "x", None)) or hasattr(old, "x"):
            return type(old)(*tup)
        if isinstance(old, list):
            return list(tup)
        if type(old).__module__.startswith("numpy"):
            import numpy as np
            return np.array(tup, dtype=old.dtype)
    except Exception:
        pass
    return tuple(tup)


def _norm_label(text) -> str:
    """Lowercase, drop ``&``/accents and collapse spaces, for menu matching."""
    text = (text or "").replace("&", "").lower()
    decomposed = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(text.split())


try:
    from shiboken6 import isValid as _valid
except ImportError:                     # pragma: no cover
    _valid = lambda obj: True           # noqa: E731


def _area(w):
    return w.width() * w.height()


class IngeTrazoHost(Host):
    """Adapter for IngeTrazo v0.6.4.2 (best-effort discovery).

    Window, viewport and camera are discovered by name. The canonical camera
    is ``vp.camera`` (``core.camera.OrbitCamera``) with ``eye``, ``target``
    and ``up`` attributes, updated via ``cam.place(...)`` followed by
    ``vp.update()``.
    """

    Y_UP = False

    def __init__(self, app=None):
        self.app = app
        self._diagnosed = False
        self._vp_cache = (None, 0.0)
        self._current_style = None
        self._style_flags = {
            "toggle_xray": False,
            "edges": True,
            "profiles": True,       # IngeTrazo's Style.profiles default
            "back_edges": False,
        }

    # -- window / viewport / toolbar
    def main_window(self):
        for n in ("main_window", "mainwindow", "window", "win"):
            w = getattr(self.app, n, None)
            w = w() if callable(w) else w
            if isinstance(w, QWidget) and w.isVisible():
                return w
        wins = [w for w in QApplication.topLevelWidgets()
                if isinstance(w, QMainWindow) and w.isVisible()]
        if not wins:
            wins = [w for w in QApplication.topLevelWidgets()
                    if w.isVisible() and not (w.windowFlags() & Qt.Tool)]
        if not wins:
            return None
        active = QApplication.activeWindow()
        return active if active in wins else max(wins, key=_area)

    def viewport_widget(self):
        """The *visible* 3D viewport (changes when the user switches tabs)."""
        w, stamp = self._vp_cache
        now = time.monotonic()
        if w is not None and _valid(w) and w.isVisible() and now - stamp < 0.5:
            return w
        w = self._find_viewport()
        self._vp_cache = (w, now)
        return w

    def _find_viewport(self):
        for n in ("viewport", "view", "gl_widget", "canvas"):
            w = getattr(self.app, n, None)
            w = w() if callable(w) else w
            if isinstance(w, QWidget) and w.isVisible():
                return w
        win = self.main_window()
        if win is None:
            return None
        pat = re.compile(r"viewport|glwidget|canvas|scene|view3d|opengl", re.I)
        found = [w for w in win.findChildren(QWidget)
                 if w.isVisible()
                 and ((QOpenGLWidget is not None and isinstance(w, QOpenGLWidget))
                      or pat.search(type(w).__name__))]
        if found:
            return max(found, key=_area)
        central = win.centralWidget() if isinstance(win, QMainWindow) else None
        return central or win

    def add_toolbar(self, toolbar):
        adder = getattr(self.app, "add_toolbar", None)
        if callable(adder):
            try:
                adder(toolbar)
                toolbar.show()
                return
            except Exception:
                pass
        win = self.main_window()
        if isinstance(win, QMainWindow):
            win.addToolBar(Qt.TopToolBarArea, toolbar)
        else:
            toolbar.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint)
        toolbar.show()

    # -- camera
    def _find_orbit_camera(self):
        vp = self.viewport_widget()
        if vp is None:
            return None, None
        cam = getattr(vp, "camera", None)
        if cam is None:
            return vp, None
        if not all(hasattr(cam, a) for a in ("eye", "target", "up")):
            return vp, None
        return vp, cam

    def selection_pivot(self):
        """Centre of the bounding box of ``vp.scene.selection`` (Z-up)."""
        vp = self.viewport_widget()
        scene = getattr(vp, "scene", None) if vp is not None else None
        bounds = getattr(scene, "selection_bounds", None)
        if not callable(bounds):
            return None
        try:
            lo, hi = bounds()
        except Exception:
            return None
        if lo is None or hi is None:
            return None
        try:
            centre = ((lo.x() + hi.x()) * 0.5,
                      (lo.y() + hi.y()) * 0.5,
                      (lo.z() + hi.z()) * 0.5)
        except (AttributeError, TypeError, ValueError):
            return None
        return self._zup(centre)

    def _retarget_camera(self, pivot):
        """Move the camera target to a Z-up world point, keeping the pose.

        Assigning ``target`` alone keeps ``yaw``/``pitch`` untouched, so the
        exact Top/Bottom presets stay at ±90° (``place`` would clamp them) and
        the eye follows the target at the same orbit distance.
        """
        _vp, cam = self._find_orbit_camera()
        if cam is None:
            return
        try:
            p = tuple(float(c) for c in pivot)
            if len(p) != 3:
                return
            eye_attr = cam.eye
            eye = eye_attr() if callable(eye_attr) else eye_attr
            e = self._zup(_to_tuple(eye))
            radius = sum((e[i] - p[i]) ** 2 for i in range(3)) ** 0.5
            if radius > 0.0:
                setattr(cam, "distance", radius)
            target = _like(cam.target, self._native(p))
            setattr(cam, "target", target)
        except Exception:
            traceback.print_exc()

    def _owners(self):
        vp = self.viewport_widget()
        owners = [self.app, getattr(self.app, "viewport", None), vp, self.main_window()]
        return [o for o in owners if o is not None]

    def _camera(self):
        _vp, cam = self._find_orbit_camera()
        if cam is not None:
            return cam, ("eye", cam.eye), ("target", cam.target), ("up", cam.up)

        for owner in self._owners():
            for cand in (owner, *[_first_attr(owner, (n,))[1] for n in _CAM_NAMES]):
                if cand is None:
                    continue
                e_n, e = _first_attr(cand, _EYE_NAMES)
                t_n, t = _first_attr(cand, _TGT_NAMES)
                u_n, u = _first_attr(cand, _UP_NAMES)
                if e is not None and t is not None and u is not None:
                    return cand, (e_n, e), (t_n, t), (u_n, u)
        return None

    def _diagnose(self):
        if self._diagnosed:
            return
        self._diagnosed = True
        pat = re.compile(r"cam|eye|view|target|orbit|zoom|pan|look", re.I)
        print("[igz_navcube] camera not found. Camera-like attributes seen:")
        for o in self._owners():
            names = [n for n in dir(o) if pat.search(n) and not n.startswith("__")]
            print(f"  {type(o).__name__}: {names}")

    def _zup(self, v):
        x, y, z = _to_tuple(v)
        return (x, -z, y) if self.Y_UP else (x, y, z)

    def _native(self, v):
        x, y, z = v
        return (x, z, -y) if self.Y_UP else (x, y, z)

    def _invalidate_viewport_caches(self, vp):
        if vp is not None:
            try:
                vp.update()
            except Exception:
                traceback.print_exc()

    def get_camera(self):
        _vp, cam = self._find_orbit_camera()
        if cam is None:
            self._diagnose()
            raise NotImplementedError(tr("navcube.error.camera_unavailable"))

        eye_attr = cam.eye
        eye = eye_attr() if callable(eye_attr) else eye_attr

        up_attr = getattr(cam, "up_vector", None)
        if up_attr is None:
            up_attr = cam.up
        try:
            up = up_attr() if callable(up_attr) else up_attr
        except Exception:
            up = cam.up

        e = self._zup(_to_tuple(eye))
        t = self._zup(_to_tuple(cam.target))
        u = self._zup(_to_tuple(up))
        return (e[0] - t[0], e[1] - t[1], e[2] - t[2]), u

    def set_camera(self, toward, up, pivot=None):
        vp, cam = self._find_orbit_camera()
        if cam is None:
            self._diagnose()
            raise NotImplementedError(tr("navcube.error.camera_unavailable"))

        eye_attr = cam.eye
        eye = eye_attr() if callable(eye_attr) else eye_attr
        e = self._zup(_to_tuple(eye))
        t = self._zup(_to_tuple(cam.target))
        # Keep the current scale, then move the orbit centre to the pivot
        # when one is given (the selection, see ``selection_pivot``).
        if pivot is not None:
            try:
                p = tuple(float(c) for c in pivot)
            except (TypeError, ValueError):
                p = ()
            if len(p) == 3:
                t = p
        dist = sum((a - b) ** 2 for a, b in zip(e, t)) ** 0.5 or 1.0
        n = sum(c * c for c in toward) ** 0.5 or 1.0
        new_eye = tuple(t[i] + dist * toward[i] / n for i in range(3))

        native_eye = self._native(new_eye)
        native_target = self._native(t)

        eye_vec = _like(eye, native_eye)
        tgt_vec = _like(cam.target, native_target)

        placed = False
        try:
            if hasattr(cam, "place"):
                cam.place(eye_vec, tgt_vec)
                placed = True
        except Exception:
            traceback.print_exc()

        if not placed:
            setattr(cam, "eye", eye_vec)
            setattr(cam, "up", _like(cam.up, self._native(up)))

        self._invalidate_viewport_caches(vp)

    def _find_action_by_keywords(self, keywords):
        win = self.main_window()
        if win is None:
            return None
        needles = [k.lower().replace("_", " ").replace("-", " ") for k in keywords]
        for act in win.findChildren(QAction):
            raw = f"{act.objectName() or ''} {act.text() or ''}".replace("&", "").lower()
            norm = " ".join(raw.replace("_", " ").replace("-", " ").split())
            if any(n in norm for n in needles):
                return act
        return None

    def _find_camera_style_menu(self):
        win = self.main_window()
        if not isinstance(win, QMainWindow):
            return None
        menubar = win.menuBar()
        if menubar is None:
            return None

        camera_titles = set(_CAMERA_MENU_TITLES)
        style_titles = set(_STYLE_MENU_TITLES)
        camera_titles.add(_norm_label(_host_tr("Camera")))
        style_titles.add(_norm_label(_host_tr("Style")))

        for top_act in menubar.actions():
            top_menu = top_act.menu()
            if top_menu is None:
                continue
            if _norm_label(top_menu.title()) not in camera_titles:
                continue
            for sub_act in top_menu.actions():
                sub_menu = sub_act.menu()
                if (sub_menu is not None
                        and _norm_label(sub_menu.title()) in style_titles):
                    return sub_menu
        return None

    def _style_menu_actions(self):
        menu = self._find_camera_style_menu()
        if menu is None:
            return []
        return [a for a in menu.actions() if not a.isSeparator() and (a.text() or "").strip()]

    def _style_candidates(self, key: str):
        """Labels the host may use for a style/flag, in every supported language."""
        candidates = list(_STYLE_LABELS.get(key, (key.replace("_", " ").title(),)))
        source = _STYLE_SOURCE.get(key)
        if source:
            host_label = _host_tr(source)
            if host_label and host_label not in candidates:
                candidates.append(host_label)
        for tr_key in (f"navcube.style.{key}", f"navcube.style_flag.{key}"):
            label = tr(tr_key)
            if label != tr_key and label not in candidates:
                candidates.append(label)
        return candidates

    def _find_style_menu_action(self, key: str):
        needles = {_norm_label(n) for n in self._style_candidates(key)}
        for act in self._style_menu_actions():
            if _norm_label(act.text()) in needles:
                return act
        return None

    # -- projection (perspective / parallel)
    def get_perspective(self):
        _vp, cam = self._find_orbit_camera()
        for obj in (cam, *self._owners()):
            if obj is None:
                continue
            for attr in ("perspective", "is_perspective", "use_perspective"):
                if hasattr(obj, attr):
                    val = getattr(obj, attr)
                    val = val() if callable(val) else val
                    if isinstance(val, bool):
                        return val
            for attr in ("projection", "projection_mode", "proj_mode"):
                if hasattr(obj, attr):
                    val = getattr(obj, attr)
                    val = val() if callable(val) else val
                    if isinstance(val, str):
                        low = val.lower()
                        if "ortho" in low or "parallel" in low:
                            return False
                        if "persp" in low:
                            return True
                    elif val is not None:
                        return bool(val)
        return True

    def set_perspective(self, enabled: bool):
        enabled = bool(enabled)
        vp, cam = self._find_orbit_camera()

        for obj in (cam, vp, getattr(self.app, "viewport", None), self.app):
            if obj is None:
                continue
            set_projection = getattr(obj, "set_projection", None)
            if callable(set_projection):
                try:
                    set_projection("perspective" if enabled else "parallel")
                    self._invalidate_viewport_caches(vp)
                    return True
                except Exception:
                    pass
            for fn_name in ("set_perspective", "setPerspective"):
                fn = getattr(obj, fn_name, None)
                if callable(fn):
                    try:
                        fn(enabled)
                        self._invalidate_viewport_caches(vp)
                        return True
                    except Exception:
                        pass
            for attr in ("perspective", "is_perspective", "use_perspective"):
                if hasattr(obj, attr) and not callable(getattr(obj, attr)):
                    try:
                        setattr(obj, attr, enabled)
                        self._invalidate_viewport_caches(vp)
                        return True
                    except Exception:
                        pass
            for attr in ("projection", "projection_mode", "proj_mode"):
                if hasattr(obj, attr) and not callable(getattr(obj, attr)):
                    cur = getattr(obj, attr)
                    if isinstance(cur, str):
                        try:
                            setattr(obj, attr, "perspective" if enabled else "parallel")
                            self._invalidate_viewport_caches(vp)
                            return True
                        except Exception:
                            pass

        act = self._find_action_by_keywords(("perspective", "perspectiva", "parallel", "ortho"))
        if act is not None:
            try:
                if act.isCheckable():
                    if act.isChecked() != enabled:
                        act.trigger()
                else:
                    act.trigger()
                self._invalidate_viewport_caches(vp)
                return True
            except Exception:
                pass

        self._invalidate_viewport_caches(vp)
        return False

    # -- visual styles
    def get_visual_style(self):
        for key in ("default", "architectural", "shaded", "hidden_line", "monochrome", "wireframe", "xray"):
            act = self._find_style_menu_action(key)
            if act is not None and act.isCheckable() and act.isChecked():
                self._current_style = key
                return key
        return self._current_style

    def set_visual_style(self, style_key: str):
        key = (style_key or "").strip().lower().replace(" ", "_").replace("-", "_")
        if not key:
            return False
        vp = self.viewport_widget()
        act = self._find_style_menu_action(key)
        if act is not None:
            try:
                if act.isCheckable() and not act.isChecked():
                    act.trigger()
                elif not act.isCheckable():
                    act.trigger()
                self._current_style = key
                if key == "xray":
                    self._style_flags["toggle_xray"] = True
                self._invalidate_viewport_caches(vp)
                return True
            except Exception:
                traceback.print_exc()

        self._invalidate_viewport_caches(vp)
        return False

    def get_style_flag(self, flag_key: str) -> bool:
        key = (flag_key or "").strip().lower().replace(" ", "_").replace("-", "_")
        act = self._find_style_menu_action(key)
        if act is not None and act.isCheckable():
            val = bool(act.isChecked())
            self._style_flags[key] = val
            return val
        return bool(self._style_flags.get(key, False))

    def set_style_flag(self, flag_key: str, enabled: bool) -> bool:
        key = (flag_key or "").strip().lower().replace(" ", "_").replace("-", "_")
        enabled = bool(enabled)
        vp = self.viewport_widget()
        act = self._find_style_menu_action(key)
        if act is not None:
            try:
                if act.isCheckable():
                    if act.isChecked() != enabled:
                        act.trigger()
                else:
                    act.trigger()
                new_state = bool(act.isChecked()) if act.isCheckable() else enabled
                self._style_flags[key] = new_state
                if key == "toggle_xray":
                    self._current_style = "xray" if new_state else self._current_style
                self._invalidate_viewport_caches(vp)
                return True
            except Exception:
                traceback.print_exc()

        self._style_flags[key] = enabled
        self._invalidate_viewport_caches(vp)
        return False


# ------------------------------------------------------------------ icons
# Loader dinâmico de ícones: o SVG é lido com currentColor/__ACCENT__ e
# substituído em tempo de pintura pelas cores do tema do IngeTrazo
# (Icon line colour + Accent colour). Espelha views.icons dos plugins oficiais.

def _theme_ink() -> QColor:
    """Cor das linhas: respeita 'Icon line colour' e o tema Light/Dark."""
    try:
        from views.theme import icon_ink
        c = icon_ink()
        if isinstance(c, QColor) and c.isValid():
            return c
    except Exception:
        pass
    try:
        app = QApplication.instance()
        if app is not None:
            return app.palette().color(QPalette.ColorRole.WindowText)
    except Exception:
        pass
    return QColor(40, 44, 52)


def _theme_accent() -> QColor:
    """Cor de destaque: respeita 'Accent colour'."""
    try:
        from views.theme import accent_color
        c = accent_color()
        if isinstance(c, QColor) and c.isValid():
            return c
    except Exception:
        pass
    return QColor(232, 116, 42)


def _read_svg(path: str) -> str:
    if path in _svg_cache:
        return _svg_cache[path]
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception:
        text = ""
    _svg_cache[path] = text
    return text


def _tinted_svg_bytes(path: str) -> bytes:
    text = _read_svg(path)
    if not text:
        return b""
    ink = _theme_ink().name()
    accent = _theme_accent().name()
    return (
        text
        .replace("currentColor", ink)
        .replace("__ACCENT__", accent)
        .replace("var(--accent)", accent)
        .replace("var(--icon-accent)", accent)
    ).encode("utf-8")


def _renderer_for(path: str) -> QSvgRenderer:
    """QSvgRenderer do SVG já tingido, em cache por (arquivo, ink, accent)."""
    text = _read_svg(path)
    if not text:
        return QSvgRenderer()
    ink = _theme_ink().name()
    accent = _theme_accent().name()
    cache_key = (path, ink, accent)
    cached = _renderer_cache.get(cache_key)
    if cached is not None:
        return cached
    renderer = QSvgRenderer(QByteArray(_tinted_svg_bytes(path)))
    if renderer.isValid():
        _renderer_cache[cache_key] = renderer
    return renderer


def _is_valid_svg(path: str) -> bool:
    return _renderer_for(path).isValid()


class _SvgThemeEngine(QIconEngine):
    """Desenha o SVG em qualquer tamanho com ink/accent atuais.

    A espessura do traço fica no viewBox do SVG e escala proporcionalmente
    ao tamanho pedido — mesma convenção dos ícones nativos do IngeTrazo.
    O ``paint()`` é vetorial (acompanha o devicePixelRatio do painter) e
    ``scaledPixmap()`` devolve o pixmap já na escala pedida, para os menus e
    estilos que desenham pixmaps em vez de pintar o ícone.
    """

    def __init__(self, svg_path: str) -> None:
        super().__init__()
        self._path = svg_path

    def clone(self):
        return _SvgThemeEngine(self._path)

    def key(self):
        return (
            f"igz_navcube:{self._path}:"
            f"{_theme_ink().name()}:{_theme_accent().name()}"
        )

    def paint(self, painter, rect, mode, state):
        r = _renderer_for(self._path)
        if not r.isValid():
            return
        painter.save()
        if mode == QIcon.Disabled:
            painter.setOpacity(painter.opacity() * 0.35)
        painter.setRenderHint(QPainter.Antialiasing, True)
        r.render(painter, rect)
        painter.restore()

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        """Pixmap em ``scale`` px físicos por px lógico (nítido em HiDPI).

        O pixmap sai com o ``devicePixelRatio`` pedido, por isso o
        :class:`QPainter` desenha em pixels lógicos e o Qt o mostra no
        tamanho certo — igual ao ``mark_pixmap()`` do host.
        """
        dpr = max(1.0, float(scale or 1.0))
        width = max(1, int(round(size.width() * dpr)))
        height = max(1, int(round(size.height() * dpr)))
        pm = QPixmap(width, height)
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, size.width(), size.height()), mode, state)
        p.end()
        return pm


def load_icon(base_name: str, window=None) -> QIcon:
    """Carrega um SVG que segue ink, Icon line colour e Accent do tema.

    Só existe o ícone padrão (``<base_name>.svg``) — não há variantes
    ``_light.svg``: as cores são trocadas no render pelo ``_SvgThemeEngine``.
    """
    if not base_name or not os.path.isdir(_ICONS_DIR):
        return QIcon()
    if base_name.endswith(".svg"):
        base_name = base_name[:-4]

    path = os.path.join(_ICONS_DIR, base_name + ".svg")
    if os.path.isfile(path) and _is_valid_svg(path):
        return QIcon(_SvgThemeEngine(path))
    return QIcon()


# ------------------------------------------------------------------ icon size
def toolbar_icon_size() -> QSize:
    """Tamanho oficial dos ícones de toolbar do IngeTrazo (px).

    Lê a preferência via ``views.icons.toolbar_icon_px()``, que devolve o
    valor de Preferences ▸ General ▸ Toolbar icons — ``TOOLBAR_ICON_SIZES``
    do host: Small 20 px (padrão), Normal 24 px, Large 32 px, Extra large
    40 px. Cai para 24 px se o host não expuser a API.
    """
    try:
        from views.icons import toolbar_icon_px
        px = int(toolbar_icon_px())
        if px > 0:
            return QSize(px, px)
    except Exception:
        pass
    return QSize(24, 24)


def apply_icon_size(toolbar) -> None:
    """Aplica o tamanho oficial na QToolBar (idempotente)."""
    if toolbar is None:
        return
    try:
        size = toolbar_icon_size()
        if size.isValid():
            toolbar.setIconSize(size)
    except Exception:
        pass
