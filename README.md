# NavCube Overlay Plugin for IngeTrazo (`igz_navcube`)

An interactive, CAD-style 3D Navigation Cube overlay for **IngeTrazo**, inspired by standard viewport navigation tools found in modern CAD and BIM applications like Autodesk AutoCAD and Revit.

---
- **Author:** Ezequiel M. Rezende
- **Date:** 2026-12-26
- **Version:** 1.1.1
- **License:** [GPL-3.0-or-later](https://www.gnu.org/licenses/gpl-3.0.html)
  (same as IngeTrazo — see [LICENSE](LICENSE))

---

![NavCube Overview](screenshots/igz_navcube.png)

---

## Key Features

* **Interactive 3D Viewport Cube**: Click on any face, edge, or corner of the 3D cube to instantly reorient the 3D camera. Canonical views (`Top`, `Bottom`, `Front`, `Back`, `Right`, `Left`) trigger IngeTrazo's native **Standard Views** commands for exact plan orthogonality and North-up (`+Y`) alignment on the `TOP` view, while edges and corners use smooth quaternion SLERP transitions.
* **Dynamic Compass Ring & Cardinal Directions**: Integrated bottom compass ring supporting smooth $Z$-axis yaw rotation by dragging, along with clickable cardinal direction letters (`N`, `S`, `E`, `W`) scaled dynamically with the cube.
* **Orbit Arrows & Home View Button**: Quick-access directional arrows for incremental $90^\circ$ orbits and a toggleable Home button to instantly reset to the default isometric view.
* **Projection Toggle Button (Perspective / Parallel)**: Integrated top-right overlay button (`P` / `I`) to switch between **Perspective** and **Parallel (Orthographic)** projection modes directly from the viewport.
* **Visual Styles Dropdown Menu**: Bottom-right dropdown arrow synchronized with IngeTrazo's **Camera > Style** menu, providing quick switching between exclusive rendering styles (*Default*, *Architectural*, *Shaded*, *Hidden line*, *Monochrome*, *Wireframe*, *X-ray*) and toggleable display flags (*Toggle X-ray*, *Edges*, *Profiles*, *Back edges*).
* **Live Configuration Dialog**: Adjust opacity, size, corner position, hover opacity behavior, animated transitions, the orbit centre (camera target or current selection), and the visibility of individual controls (Home button, orbit arrows, compass, perspective button, and visual styles menu) in real time with live preview and instant rollback on cancel.
* **Orbit Around Selection**: Optional persisted setting that makes cube rotations orbit around the centre of the current selection, with the camera target (or the selection bounding-box centre) kept stable; when nothing is selected it falls back to the current camera target.
* **Seamless Menu Integration**: Adds a toolbar button and automatically embeds a dedicated submenu inside the host application's **Extensions** menu with synchronized check states.
* **Multi-Language Support (i18n)**: Automatic language detection and dynamic switching for English (`en-US`), Portuguese (`pt-BR`), German (`de`), Spanish (`es`), French (`fr`), Italian (`it`), and Simplified Chinese (`zh`). The Visual Styles and Projection commands follow IngeTrazo's own translations in every language it ships; when the plugin has no file for a language, its labels fall back to English but the commands keep working.
* **Theme-Aware Icons**: Each action uses a single SVG whose stroke colour follows IngeTrazo's **Icon line colour** / Light-Dark theme (`views.theme.icon_ink()`) and whose filled areas follow **Accent colour** (`views.theme.accent_color()`) — no `_light` duplicates. Icons are drawn at IngeTrazo's toolbar size (`views.icons.toolbar_icon_px()`: **Small 20 px** (default), **Normal 24 px**, **Large 32 px**, **Extra large 40 px**), rendered crisp at the screen's device pixel ratio, and repaint when the preference or theme changes.

---

## Directory Structure

```text
igz_navcube/
├─── __init__.py
│
├─── core
│  ├─── core.py
│  ├─── dialogs.py
│  ├─── igz_navcube.py
│  ├─── navcube_math.py
│  └─── overlay.py
│
├─── i18n
│  ├─── de.json
│  ├─── en-US.json
│  ├─── es.json
│  ├─── fr.json
│  ├─── it.json
│  ├─── pt-BR.json
│  └─── zh.json
│
└─── icons
   ├─── navcube.svg
   └─── navcube_settings.svg

```

---

## Module Overview

| File / Folder | Description |
| --- | --- |
| `__init__.py` | Plugin entry point for IngeTrazo. Dynamically loads the core modules safely without namespace collision. |
| `core/core.py` | Core host adapter (`IngeTrazoHost`), native **Standard Views** bridge, projection & visual style synchronization, settings persistence via `QSettings`, multi-language loading logic, and the theme-aware icon loader (`load_icon()` + `_SvgThemeEngine`) with the official icon-size helpers `toolbar_icon_size()` / `apply_icon_size()`. |
| `core/igz_navcube.py` | Plugin life-cycle management (`setup`, `teardown`), toolbar creation, and **Extensions** menu integration. |
| `core/overlay.py` | High-performance frameless PySide6 translucent widget (`NavCubeOverlay`) handling custom 3D rendering, compass drawing, Home/Perspective/Visual Styles controls, mouse interactions, dragging, and camera interpolation. |
| `core/dialogs.py` | `SettingsDialog` offering interactive sliders, dropdowns, and checkboxes for real-time live preview. |
| `core/navcube_math.py` | Pure-Python vector, quaternion, projection, and matrix transformation library without PySide dependencies. |
| `i18n/*.json` | Internationalization dictionary files mapping translation keys for all UI components. |
| `icons/*.svg` | One theme-aware SVG per action, using `currentColor` for lines and `__ACCENT__` for the filled shapes (each icon keeps its own `fill-opacity`); both colours are replaced at paint time from `views.theme`. |

---

## Installation & Setup

1. Install the released ZIP from **Extensions > Manage extensions…**, or copy/clone the `igz_navcube` directory into your IngeTrazo plugins directory:

```text
Windows: %APPDATA%\ingetrazo\plugins\igz_navcube
Linux:   ~/.local/share/ingetrazo/plugins/igz_navcube
```

2. Launch **IngeTrazo**. The plugin finds the active 3D viewport and attaches the NavCube overlay to the selected corner.
3. Click the **NavCube** toolbar button (or **Extensions > NavCube**) to show it; the choice is remembered. Open **NavCube Settings** there to change the opacity, size, position and visible controls.

---

## Configuration Options

| Setting | Range / Options | Default | Description |
| --- | --- | --- | --- |
| **Opacity** | $10\% - 100\%$ | $60\%$ | Idle transparency level of the cube overlay. |
| **Size** | $80\text{ px} - 300\text{ px}$ | $120\text{ px}$ | Dimension of the navigation cube bounding area. |
| **Position** | Top right, Top left, Bottom right, Bottom left | Top right | Viewport corner anchor. |
| **Full opacity on hover** | Enabled / Disabled | Enabled | Temporarily boosts overlay opacity to $100\%$ when hovered. |
| **Animate view transitions** | Enabled / Disabled | Enabled | Smoothly interpolates camera rotation using SLERP quaternions. |
| **Orbit around selection** | Enabled / Disabled | Disabled | Uses the selection's bounding-box centre as the orbit pivot; falls back to the camera target when nothing is selected. |
| **Show home view** | Enabled / Disabled | Enabled | Toggles the top-left Home isometric view button. |
| **Show orbit arrows** | Enabled / Disabled | Enabled | Toggles the 4 incremental orbit arrows around the cube. |
| **Show compass (N/S/E/W)** | Enabled / Disabled | Enabled | Toggles the bottom compass ring and cardinal directions. |
| **Show perspective button** | Enabled / Disabled | Enabled | Toggles the top-right Perspective / Parallel projection button. |
| **Show visual styles arrow** | Enabled / Disabled | Enabled | Toggles the bottom-right dropdown arrow for visual styles and edge flags. |

---

## Changelog

### v1.1.1 (2026-12-26)

* **Theme-Aware Icons**: each action now uses a single SVG whose lines follow IngeTrazo's **Icon line colour** / Light-Dark theme (`views.theme.icon_ink()`) and whose filled shapes follow **Accent colour** (`views.theme.accent_color()`), tinted at paint time — no `_light` duplicates.
* **HiDPI & Caching**: `load_icon()` is backed by `_SvgThemeEngine`, which paints vectorially, returns pixmaps already scaled by the screen's device pixel ratio and caches the `QSvgRenderer` per (file, ink, accent).
* **Toolbar Icon Size**: the toolbar is icon-only and follows `views.icons.toolbar_icon_px()` — **Small 20 px** (default), **Normal 24 px**, **Large 32 px**, **Extra large 40 px** — through `toolbar_icon_size()` / `apply_icon_size()`, tracking **Preferences ▸ General ▸ Toolbar icons** and repainting when the theme changes.
* **Housekeeping**: `# SPDX-License-Identifier: GPL-3.0-or-later` added to every Python file; the unused `_ICON_DIR` constant was removed.

### v1.1.0 (2026-12-05)

* **Standard Views Alignment**: Canonical face views and cardinal compass clicks now invoke IngeTrazo's native `Standard Views` commands, ensuring strict XY orthogonality and North-up (`+Y`) orientation on the `TOP` view. The cube also follows the camera's effective up vector, so `BOTTOM` and rolled views stay aligned.
* **Perspective / Parallel Toggle**: Added a quick-toggle overlay button (`P` / `I`) to switch between perspective and parallel projections.
* **Visual Styles Menu**: Added a bottom dropdown menu synchronized with **Camera > Style** for rendering modes and edge visibility flags (*Toggle X-ray*, *Edges*, *Profiles*, *Back edges*).
* **Expanded Customization & i18n**: Added visibility toggles for the Home, Perspective, and Visual Styles controls in `SettingsDialog`, with full translations — including the visual-style menu labels — across all 7 supported languages. Visual Styles and Projection commands work in every language IngeTrazo ships, even when the plugin's labels fall back to English.

### v1.0.1 (2026-11-27)

* Public release with 3D navigation cube, compass ring, orbit arrows, live settings dialog, and 7-language i18n support.

---

## License

Copyright © 2026 Ezequiel M. Rezende.

This plugin is free software: you can redistribute it and/or modify it under
the terms of the **GNU General Public License, version 3 or later** — the same
licence as [IngeTrazo](https://github.com/ingelibre/ingetrazo). See
[LICENSE](LICENSE) for the full text.
