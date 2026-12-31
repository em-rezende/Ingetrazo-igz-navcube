# SPDX-License-Identifier: GPL-3.0-or-later
"""Viewport overlay widget that draws and drives the navigation cube."""
import math
import time
import traceback

from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QPointF, QRectF, Qt,
                            QTimer, QVariantAnimation)
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter,
                           QPainterPath, QPen, QPolygonF, QTransform,
                           QWheelEvent)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

try:
    from shiboken6 import isValid as _valid
except ImportError:                     # pragma: no cover
    _valid = lambda obj: True           # noqa: E731

try:
    from . import navcube_math as nm
    from .core import tr
except ImportError:
    import importlib.util
    import os
    import sys

    _here = os.path.dirname(os.path.abspath(__file__))

    def _get_mod(alias, filename):
        if alias not in sys.modules:
            spec = importlib.util.spec_from_file_location(alias, os.path.join(_here, filename))
            if spec is None or spec.loader is None:
                raise ImportError(f"Cannot load {filename} from {_here}")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[alias] = mod
            try:
                spec.loader.exec_module(mod)
            except Exception:
                sys.modules.pop(alias, None)
                raise
        return sys.modules[alias]

    nm = _get_mod("_igz_navcube_math", "navcube_math.py")
    tr = _get_mod("_igz_navcube_core", "core.py").tr

PAD = 24
BOTTOM_EXTRA = 26
MARGIN = 12
DRAG_DEG_PER_PX = 0.6
DRAG_THRESHOLD_PX = 4

COL_FACE = QColor(236, 240, 245)
COL_EDGE = QColor(211, 217, 224)
COL_LINE = QColor(110, 120, 135)
COL_TEXT = QColor(45, 52, 64)
COL_HOVER = QColor(70, 150, 235)
COL_ICON = QColor(105, 115, 130)

COL_COMPASS_RING = QColor(211, 217, 224, 90)
COL_COMPASS_TEXT = QColor(123, 126, 134, 220)

COMPASS_Z = -1.0
COMPASS_R_OUTER = 2.0
COMPASS_R_INNER = 1.6
COMPASS_R_LABEL = 1.8

COMPASS_CARDINALS = (
    ("N", (0.0, COMPASS_R_LABEL), (0, 1, 0), "back"),
    ("S", (0.0, -COMPASS_R_LABEL), (0, -1, 0), "front"),
    ("E", (COMPASS_R_LABEL, 0.0), (1, 0, 0), "right"),
    ("W", (-COMPASS_R_LABEL, 0.0), (-1, 0, 0), "left"),
)

ARROW_STEPS = {"up": (0, 90), "down": (0, -90), "left": (-90, 0), "right": (90, 0)}

CANONICAL_VIEWS = {
    (0, 0, 1):  "top",
    (0, 0, -1): "bottom",
    (0, -1, 0): "front",
    (0, 1, 0):  "back",
    (1, 0, 0):  "right",
    (-1, 0, 0): "left",
}

VISUAL_STYLE_EXCLUSIVE = (
    ("default", "Default"),
    ("architectural", "Architectural"),
    ("shaded", "Shaded"),
    ("hidden_line", "Hidden line"),
    ("monochrome", "Monochrome"),
    ("wireframe", "Wireframe"),
    ("xray", "X-ray"),
)

VISUAL_STYLE_FLAGS = (
    ("toggle_xray", "Toggle X-ray"),
    ("edges", "Edges"),
    ("profiles", "Profiles"),
    ("back_edges", "Back edges"),
)


class NavCubeOverlay(QWidget):
    """Frameless, translucent overlay widget that follows the active viewport."""

    def __init__(self, host, settings):
        owner = host.main_window()
        super().__init__(owner)
        self._host = host
        self._s = settings
        self._frame = nm.frame_for_direction((0, -1, 0))
        self._hover = None
        self._inside = False
        self._press = None
        self._busy = False
        self._target = None
        self._gesture_pivot = None
        self._camera_ok = True
        self._camera_retry = 0.0
        self._active = False
        self._vp = None
        self._vp_checked = 0.0
        self._owner = owner

        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_X11DoNotAcceptFocus)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)

        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.InOutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self._anim.finished.connect(self._on_anim_done)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

        if owner is not None:
            owner.installEventFilter(self)
        self.apply_settings()

    # ------------------------------------------------------------ lifecycle
    def set_active(self, on):
        self._active = bool(on)
        if on:
            self._camera_ok = True
            self._busy = False
            self._poll()
            self._sync()
            self._timer.start()
        else:
            self._timer.stop()
            self._anim.stop()
            self.hide()

    def apply_settings(self):
        side = self._s.size + 2 * PAD
        extra = BOTTOM_EXTRA if getattr(self._s, "show_visual_styles", True) else 0
        self.setFixedSize(side, side + extra)
        self._update_mask()
        self._sync()
        self.update()

    def eventFilter(self, obj, event):
        if obj is self._owner and event.type() in (
                QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide,
                QEvent.WindowStateChange):
            self._sync()
        return False

    # -------------------------------------------- follow the visible viewport
    def _viewport(self):
        vp = self._vp
        stale = vp is None or not _valid(vp) or not vp.isVisible()
        now = time.monotonic()
        if stale or now - self._vp_checked > 1.0:
            self._vp_checked = now
            cand = self._host.viewport_widget()
            self._vp = cand if (cand is not None and _valid(cand) and cand.isVisible()) else None
        return self._vp

    def _attach_to_viewport(self, vp):
        if vp is not None and self.parentWidget() is not vp:
            was_vis = self.isVisible()
            self.setParent(vp)
            self.setAttribute(Qt.WA_NoSystemBackground, True)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setMouseTracking(True)
            if was_vis:
                self.show()

    def _target_pos(self, vp):
        c = self._s.corner
        if self.parentWidget() is vp:
            x = MARGIN if c.endswith("left") else vp.width() - self.width() - MARGIN
            y = MARGIN if c.startswith("top") else vp.height() - self.height() - MARGIN
        else:
            origin = vp.mapToGlobal(QPoint(0, 0))
            x = origin.x() + (MARGIN if c.endswith("left") else vp.width() - self.width() - MARGIN)
            y = origin.y() + (MARGIN if c.startswith("top") else vp.height() - self.height() - MARGIN)
        return QPoint(int(x), int(y))

    def _sync(self):
        if not self._active:
            return
        win = self._host.main_window()
        vp = self._viewport()
        ok = (vp is not None and (win is None or not win.isMinimized())
              and vp.width() > self.width() + 2 * MARGIN
              and vp.height() > self.height() + 2 * MARGIN)
        if not ok:
            if self.isVisible():
                self.hide()
            return
        self._attach_to_viewport(vp)
        new_pos = self._target_pos(vp)
        if self.pos() != new_pos:
            self.move(new_pos)
        if not self.isVisible():
            self.show()
            self.raise_()

    def _tick(self):
        win = self._host.main_window()
        if win is None or win.isMinimized():
            if self.isVisible():
                self.hide()
            return
        vp = self._viewport()
        if vp is None:
            if self.isVisible():
                self.hide()
            return
        self._attach_to_viewport(vp)
        new_pos = self._target_pos(vp)
        if self.pos() != new_pos:
            self.move(new_pos)
        if not self.isVisible() and self._active:
            self.show()
            self.raise_()
        self._poll()

    # --------------------------------------------------------------- camera
    def _poll(self):
        if self._busy:
            return
        if not self._camera_ok:
            # Do not latch a transient failure (a document swap, a viewport
            # not ready yet) for the whole session: retry every 2 s.
            now = time.monotonic()
            if now - self._camera_retry < 2.0:
                return
            self._camera_retry = now
            self._camera_ok = True
        try:
            toward, up = self._host.get_camera()
            frame = nm.frame_from_view(toward, up)
        except Exception as exc:
            self._camera_ok = False
            self._camera_retry = time.monotonic()
            print(exc)
            return
        if frame != self._frame:
            self._set_frame(frame)

    def _set_frame(self, frame):
        self._frame = frame
        self._update_mask()
        self.update()

    def _selection_pivot(self):
        """Orbit centre of the selection when the option is on, else None."""
        if not getattr(self._s, "orbit_selection", False):
            return None
        fn = getattr(self._host, "selection_pivot", None)
        if not callable(fn):
            return None
        try:
            return fn()
        except Exception:
            return None

    def _apply_frame(self, frame, pivot=None):
        self._set_frame(frame)
        try:
            if pivot is None:
                self._host.set_camera(frame[2], frame[1])
            else:
                self._host.set_camera(frame[2], frame[1], pivot)
        except Exception as exc:
            self._anim.stop()
            self._busy = False
            print(exc)

    def _go_to(self, frame):
        self._anim.stop()
        self._busy = False
        self._target = frame
        # Worked out once per gesture: the pivot must not drift while the
        # camera turns, even if the selection changes meanwhile.
        pivot = self._selection_pivot()
        self._gesture_pivot = pivot
        if not self._s.animate:
            self._apply_frame(frame, pivot)
            self._gesture_pivot = None
            return
        self._q0 = nm.frame_to_quat(self._frame)
        self._q1 = nm.frame_to_quat(frame)
        angle = nm.quat_angle(self._q0, self._q1)
        if angle < 1e-3:
            self._apply_frame(frame, pivot)
            self._gesture_pivot = None
            return
        self._busy = True
        # Não esconder o widget: a animação é curta e o overlay acompanha a
        # câmera em cada passo; esconder/mostrar causava o "solavanco" visual.
        self._anim.setDuration(int(160 + 220 * angle / math.pi))
        self._anim.start()

    def _on_anim_done(self):
        if self._target is not None:
            self._apply_frame(self._target, self._gesture_pivot)
        self._gesture_pivot = None
        self._busy = False

    def _on_anim(self, k):
        self._apply_frame(nm.quat_to_frame(nm.slerp(self._q0, self._q1, float(k))),
                          self._gesture_pivot)

    def _update_mask(self):
        self.clearMask()

    # ------------------------------------------------------------- geometry
    def _cube_height(self):
        extra = BOTTOM_EXTRA if getattr(self._s, "show_visual_styles", True) else 0
        return max(1.0, self.height() - extra)

    def _geom(self):
        return self.width() / 2.0, self._cube_height() / 2.0, self._s.size / 3.9

    def _home_rect(self):
        return QRectF(23, 3, 18, 18)

    def _perspective_rect(self):
        return QRectF(self.width() - 41, 3, 18, 18)

    def _style_dropdown_rect(self):
        w, h = self.width(), self.height()
        return QRectF(w - PAD - 22, h - BOTTOM_EXTRA + 3, 20, 18)

    def _arrow_polys(self):
        w, h, p = self.width(), self._cube_height(), PAD / 2.0
        cx, cy = w / 2.0, h / 2.0
        P = QPointF
        return {
            "up": QPolygonF([P(cx - 8, p + 5), P(cx + 8, p + 5), P(cx, p - 5)]),
            "down": QPolygonF([P(cx - 8, h - p - 5), P(cx + 8, h - p - 5), P(cx, h - p + 5)]),
            "left": QPolygonF([P(p - 5, cy), P(p + 5, cy - 8), P(p + 5, cy + 8)]),
            "right": QPolygonF([P(w - p + 5, cy), P(w - p - 5, cy - 8), P(w - p - 5, cy + 8)]),
        }

    def _compass_ring_paths(self, cx, cy, sc):
        poly_outer = QPolygonF()
        poly_inner = QPolygonF()
        for i in range(72):
            ang = math.radians(i * 5)
            ca, sa = math.cos(ang), math.sin(ang)
            ox, oy = COMPASS_R_OUTER * ca, COMPASS_R_OUTER * sa
            ix, iy = COMPASS_R_INNER * ca, COMPASS_R_INNER * sa
            poly_outer.append(QPointF(*nm.project((ox, oy, COMPASS_Z), self._frame, cx, cy, sc)))
            poly_inner.append(QPointF(*nm.project((ix, iy, COMPASS_Z), self._frame, cx, cy, sc)))

        path_outer = QPainterPath()
        path_outer.addPolygon(poly_outer)
        path_outer.closeSubpath()

        path_inner = QPainterPath()
        path_inner.addPolygon(poly_inner)
        path_inner.closeSubpath()

        return path_outer.subtracted(path_inner), poly_outer, poly_inner

    def _hit(self, pos):
        if getattr(self._s, "show_home_btn", True) and self._home_rect().contains(pos):
            return ("home",)
        if getattr(self._s, "show_perspective_btn", True) and self._perspective_rect().contains(pos):
            return ("perspective",)
        if getattr(self._s, "show_visual_styles", True) and self._style_dropdown_rect().contains(pos):
            return ("visual_style",)
        if self._s.show_arrows:
            for name, poly in self._arrow_polys().items():
                if poly.boundingRect().adjusted(-4, -4, 4, 4).contains(pos):
                    return ("arrow", name)

        cx, cy, sc = self._geom()
        for cell in nm.visible_cells(self._frame, cx, cy, sc):
            poly = QPolygonF([QPointF(*q) for q in cell.quad])
            if poly.containsPoint(pos, Qt.OddEvenFill):
                return ("cell", cell.key)

        if getattr(self._s, "show_compass", True):
            for letter, (wx, wy), direction, face_name in COMPASS_CARDINALS:
                px, py = nm.project((wx, wy, COMPASS_Z), self._frame, cx, cy, sc)
                if (QPointF(px, py) - pos).manhattanLength() < 15:
                    return ("compass_dir", direction, face_name, letter)

            _, poly_outer, poly_inner = self._compass_ring_paths(cx, cy, sc)
            if (poly_outer.containsPoint(pos, Qt.OddEvenFill)
                    and not poly_inner.containsPoint(pos, Qt.OddEvenFill)):
                return ("compass_ring",)

        return None

    def _tooltip_for(self, hit):
        if hit is None:
            return ""
        if hit[0] == "home":
            return tr("navcube.view.home")
        if hit[0] == "perspective":
            tip = tr("navcube.perspective.toggle")
            return tip if tip != "navcube.perspective.toggle" else "Alternar Perspectiva / Paralela"
        if hit[0] == "visual_style":
            tip = tr("navcube.visual_style.menu")
            return tip if tip != "navcube.visual_style.menu" else "Estilos visuais"
        if hit[0] == "arrow":
            return tr(f"navcube.arrow.{hit[1]}")
        if hit[0] == "compass_ring":
            tip = tr("navcube.compass.orbit_z")
            return tip if tip != "navcube.compass.orbit_z" else "Orbitar em torno do eixo Z"
        if hit[0] == "compass_dir":
            face_name = hit[2]
            label = tr(f"navcube.face.{face_name}")
            return label if label != f"navcube.face.{face_name}" else face_name.capitalize()
        return " / ".join(tr(f"navcube.face.{f}") for f in nm.key_faces(hit[1]))

    # --------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            e.ignore()
            return
        hit = self._hit(e.position())
        if hit is None:
            e.ignore()
            return
        self._press = {
            "hit": hit,
            "start": e.position(),
            "last": e.position(),
            "dragging": False,
        }
        e.accept()

    def mouseMoveEvent(self, e):
        pos = e.position()
        pr = self._press
        if pr is not None:
            can_drag = pr["hit"][0] in ("cell", "compass_ring")
            if (not pr["dragging"] and can_drag
                    and (pos - pr["start"]).manhattanLength() > DRAG_THRESHOLD_PX):
                pr["dragging"] = True
                self._anim.stop()
                self._busy = True
                # The pivot is fixed for the whole drag, as in the host's
                # own orbit gesture.
                self._gesture_pivot = self._selection_pivot()
            if pr["dragging"]:
                d = pos - pr["last"]
                pr["last"] = pos
                if pr["hit"][0] == "compass_ring":
                    self._apply_frame(nm.orbit(self._frame,
                                               -d.x() * DRAG_DEG_PER_PX,
                                               0.0),
                                      self._gesture_pivot)
                else:
                    self._apply_frame(nm.orbit(self._frame,
                                               -d.x() * DRAG_DEG_PER_PX,
                                               d.y() * DRAG_DEG_PER_PX),
                                      self._gesture_pivot)
            e.accept()
            return
        hit = self._hit(pos)
        if hit != self._hover:
            self._hover = hit
            self.setToolTip(self._tooltip_for(hit))
            self.setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
            self.update()
            e.accept()
            return
        e.ignore()

    def mouseReleaseEvent(self, e):
        pr, self._press = self._press, None
        if pr is None:
            e.ignore()
            return
        if pr["dragging"]:
            self._busy = False
            self._gesture_pivot = None
        else:
            # A click may start an animation that still needs the pivot;
            # ``_go_to``/``_on_anim_done`` clear it when they are done.
            self._activate(pr["hit"])
        e.accept()

    def wheelEvent(self, e):
        vp = self._viewport()
        if vp is None:
            e.ignore()
            return
        g = e.globalPosition()
        ev = QWheelEvent(QPointF(vp.mapFromGlobal(g.toPoint())), g, e.pixelDelta(),
                         e.angleDelta(), e.buttons(), e.modifiers(), e.phase(),
                         e.inverted(), e.source())
        QApplication.sendEvent(vp, ev)
        e.accept()

    def enterEvent(self, e):
        self._inside = True
        self.update()

    def leaveEvent(self, e):
        self._inside = False
        self._hover = None
        self.update()

    def _open_visual_style_menu(self):
        menu = QMenu(self)
        current_key = None
        try:
            current_key = self._host.get_visual_style()
        except Exception:
            pass

        for key, fallback_label in VISUAL_STYLE_EXCLUSIVE:
            tr_key = f"navcube.style.{key}"
            label = tr(tr_key)
            if label == tr_key:
                label = fallback_label
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(current_key == key)
            act.triggered.connect(lambda _checked=False, k=key: self._select_visual_style(k))

        menu.addSeparator()

        for flag_key, fallback_label in VISUAL_STYLE_FLAGS:
            tr_key = f"navcube.style_flag.{flag_key}"
            label = tr(tr_key)
            if label == tr_key:
                label = fallback_label
            is_on = False
            try:
                if hasattr(self._host, "get_style_flag"):
                    is_on = bool(self._host.get_style_flag(flag_key))
            except Exception:
                pass
            act = menu.addAction(label)
            act.setCheckable(True)
            act.setChecked(is_on)
            act.triggered.connect(
                lambda _checked=False, fk=flag_key, cur=is_on: self._toggle_style_flag(fk, not cur)
            )

        rect = self._style_dropdown_rect()
        global_pos = self.mapToGlobal(QPoint(int(rect.left()), int(rect.bottom() + 2)))
        menu.exec(global_pos)
        self.update()

    def _select_visual_style(self, style_key):
        try:
            self._host.set_visual_style(style_key)
        except Exception as exc:
            print(exc)
        self.update()

    def _toggle_style_flag(self, flag_key, enabled):
        try:
            if hasattr(self._host, "set_style_flag"):
                self._host.set_style_flag(flag_key, enabled)
        except Exception as exc:
            print(exc)
        self.update()

    def _activate(self, hit):
        if hit[0] == "home":
            self._go_to(nm.frame_for_direction(nm.HOME_DIRECTION))
        elif hit[0] == "perspective":
            current = False
            try:
                current = bool(self._host.get_perspective())
            except Exception:
                pass
            try:
                self._host.set_perspective(not current)
            except Exception as exc:
                print(exc)
            self.update()
        elif hit[0] == "visual_style":
            self._open_visual_style_menu()
        elif hit[0] == "arrow":
            # Seta gira 90° em torno de um eixo relativo ao frame atual;
            # não é vista canônica, mantém o caminho de interpolação.
            yaw, pitch = ARROW_STEPS[hit[1]]
            self._go_to(nm.orbit(self._frame, yaw, pitch))
        elif hit[0] == "compass_dir":
            key = tuple(hit[1])
            if key in CANONICAL_VIEWS and self._trigger_standard_view(key):
                return
            self._go_to(nm.frame_for_direction(hit[1]))
        elif hit[0] == "compass_ring":
            return
        else:
            # clique numa célula do cubo (face / aresta / canto)
            key = tuple(hit[1])
            if key in CANONICAL_VIEWS and self._trigger_standard_view(key):
                return
            self._go_to(nm.frame_for_direction(hit[1]))

    def _trigger_standard_view(self, key) -> bool:
        """Aciona a vista padrão no host (mesmo caminho da toolbar 'Standard Views').

        Para vistas canônicas isso evita o loop de câmera do plugin (que o
        IngeTrazo sobrescreve via _apply_camera_dict, causando o TOP girado
        e a falta de ortogonalidade exata).
        """
        name = CANONICAL_VIEWS.get(tuple(key))
        if not name:
            return False
        fn = getattr(self._host, "standard_view", None)
        if not callable(fn):
            return False
        pivot = self._selection_pivot()
        try:
            if pivot is None:
                return bool(fn(name))
            return bool(fn(name, pivot))
        except Exception:
            traceback.print_exc()
            return False

    # --------------------------------------------------------------- paint
    def _opacity(self):
        if self._s.hover_opaque and (self._inside or self._press):
            return 1.0
        return self._s.opacity / 100.0

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        p.setOpacity(self._opacity())
        cx, cy, sc = self._geom()

        if getattr(self._s, "show_compass", True):
            self._draw_compass(p, cx, cy, sc)

        hover_key = self._hover[1] if self._hover and self._hover[0] == "cell" else None
        p.setPen(QPen(COL_LINE, 0.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for cell in nm.visible_cells(self._frame, cx, cy, sc):
            if cell.key == hover_key:
                p.setBrush(COL_HOVER)
            else:
                p.setBrush(COL_FACE if cell.kind == "face" else COL_EDGE)
            p.drawPolygon(QPolygonF([QPointF(*q) for q in cell.quad]))

        self._draw_labels(p, cx, cy, sc)
        self._draw_controls(p)
        p.end()

    def _draw_compass(self, p, cx, cy, sc):
        p.save()

        path_ring, _, _ = self._compass_ring_paths(cx, cy, sc)
        ring_hovered = (
            (self._hover is not None and self._hover[0] == "compass_ring")
            or (self._press is not None and self._press["hit"][0] == "compass_ring"
                and self._press["dragging"])
        )

        p.setBrush(QBrush(QColor(70, 150, 235, 75) if ring_hovered else QColor(140, 170, 200, 40)))
        p.setPen(QPen(COL_HOVER if ring_hovered else QColor(140, 170, 200, 150), 1.5, Qt.SolidLine))
        p.drawPath(path_ring)

        _, u_base, v_base = nm.face_basis("bottom", self._frame, cx, cy, sc)
        face_scale = 0.008

        font = QFont("Arial")
        font.setBold(True)
        font.setPixelSize(100)
        p.setFont(font)

        for letter, (wx, wy), _, _ in COMPASS_CARDINALS:
            c = nm.project((wx, wy, COMPASS_Z), self._frame, cx, cy, sc)
            letter_hovered = (
                self._hover is not None
                and self._hover[0] == "compass_dir"
                and self._hover[3] == letter
            )

            p.save()
            invert_v = 1.0 if self._frame[2][2] < 0 else -1.0
            matrix = QTransform(u_base[0], u_base[1],
                                -v_base[0] * invert_v, -v_base[1] * invert_v,
                                c[0], c[1])
            p.setTransform(matrix, True)
            p.scale(face_scale, face_scale)

            p.setPen(QPen(COL_HOVER if letter_hovered else QColor(100, 120, 140), 2))
            p.drawText(QRectF(-100, -100, 200, 200), Qt.AlignCenter, letter)
            p.restore()

        p.restore()

    def _draw_labels(self, p, cx, cy, sc):
        for name in nm.visible_faces(self._frame):
            n = nm.FACES[name][0]
            if nm.dot(n, self._frame[2]) < 0.35:
                continue
            c, u2, v2 = nm.face_basis(name, self._frame, cx, cy, sc)
            text = tr(f"navcube.face.{name}")
            if text == f"navcube.face.{name}":
                text = name.upper()
            p.save()
            p.setTransform(QTransform(u2[0], u2[1], -v2[0], -v2[1], c[0], c[1]), True)
            p.scale(0.01, 0.01)
            font = QFont()
            font.setBold(True)
            font.setPixelSize(34)
            width = QFontMetricsF(font).horizontalAdvance(text)
            font.setPixelSize(max(6, int(34 * min(1.0, 105.0 / max(width, 1.0)))))
            p.setFont(font)
            p.setPen(COL_TEXT)
            p.drawText(QRectF(-60, -30, 120, 60), Qt.AlignCenter, text)
            p.restore()

    def _draw_controls(self, p):
        hv = self._hover

        if getattr(self._s, "show_home_btn", True):
            r = self._home_rect()
            col = COL_HOVER if hv == ("home",) else COL_ICON
            p.setPen(QPen(col, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)

            x, y, w, h = r.x(), r.y(), r.width(), r.height()
            p.drawPolygon(QPolygonF([
                QPointF(x + w / 2, y),
                QPointF(x + w, y + h * 0.5),
                QPointF(x + w * 0.86, y + h * 0.5),
                QPointF(x + w * 0.86, y + h),
                QPointF(x + w * 0.60, y + h),
                QPointF(x + w * 0.60, y + h * 0.66),
                QPointF(x + w * 0.40, y + h * 0.66),
                QPointF(x + w * 0.40, y + h),
                QPointF(x + w * 0.14, y + h),
                QPointF(x + w * 0.14, y + h * 0.5),
                QPointF(x, y + h * 0.5),
            ]))

        if getattr(self._s, "show_perspective_btn", True):
            pr = self._perspective_rect()
            is_persp = False
            try:
                is_persp = bool(self._host.get_perspective())
            except Exception:
                pass
            p_col = COL_HOVER if hv == ("perspective",) else COL_ICON
            p.setPen(QPen(p_col, 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)

            px, py, pw, ph = pr.x(), pr.y(), pr.width(), pr.height()
            if is_persp:
                p.drawPolygon(QPolygonF([
                    QPointF(px + pw * 0.18, py + ph * 0.22),
                    QPointF(px + pw * 0.82, py + ph * 0.10),
                    QPointF(px + pw * 0.82, py + ph * 0.90),
                    QPointF(px + pw * 0.18, py + ph * 0.78),
                ]))
                letter = "P"
            else:
                p.drawRect(QRectF(px + pw * 0.15, py + ph * 0.18, pw * 0.70, ph * 0.64))
                letter = "I"

            f = p.font()
            f.setBold(True)
            f.setPixelSize(8)
            p.setFont(f)
            p.drawText(pr, Qt.AlignCenter, letter)

        if getattr(self._s, "show_visual_styles", True):
            sr = self._style_dropdown_rect()
            s_col = COL_HOVER if hv == ("visual_style",) else COL_ICON
            p.setPen(Qt.NoPen)
            p.setBrush(s_col)
            scx, scy = sr.center().x(), sr.center().y()
            p.drawPolygon(QPolygonF([
                QPointF(scx - 5, scy - 2.5),
                QPointF(scx + 5, scy - 2.5),
                QPointF(scx, scy + 3.5),
            ]))

        if self._s.show_arrows:
            p.setPen(Qt.NoPen)
            for name, poly in self._arrow_polys().items():
                p.setBrush(COL_HOVER if hv == ("arrow", name) else COL_ICON)
                p.drawPolygon(poly)