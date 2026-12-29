# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""ARTO Model identity and theme.

ARTO Model is a clone of Blender. Its look follows ARTO UI: light only, Carbon White, Carbon Blue for actions and
Noto Sans (https://github.com/HolagundiWorks/ARTO-UI). The values are those of ARTO-Desktop's
assets/design-tokens/tokens.json.
"""

import os

_HERE = os.path.dirname(os.path.abspath(__file__))

WHITE = (255, 255, 255)          # background
LAYER = (244, 244, 244)          # #F4F4F4 what is set apart from the background
FIELD = (224, 224, 224)          # #E0E0E0 pressed and hovered
INK = (22, 22, 22)               # #161616 text
MUTED = (82, 82, 82)             # #525252 secondary text
EDGE = (198, 198, 198)           # #C6C6C6 border
ACCENT = (15, 98, 254)           # #0F62FE action, selection, focus
ACCENT_HOVER = (0, 80, 230)      # #0050E6
ACCENT_PRESS = (0, 45, 156)      # #002D9C
HIGHLIGHT = (208, 226, 255)      # #D0E2FF behind a selected item
ACCENT_ON = HIGHLIGHT
SELECT = ACCENT
SELECTED_CTRL = HIGHLIGHT
AI_ACCENT = ACCENT
CAD_ACCENT = (25, 128, 56)       # #198038 the measurements box
CANVAS = WHITE
FONT_FILE = os.path.join(_HERE, "fonts", "NotoSans-Regular.ttf")

PRODUCT = "ARTO Model"
SUBTITLE = "3D modelling"
TAGLINE = "Architectural solid modelling"
PRINCIPLE = "Open Source. Built for Architects. Driven by Community."
SUITE = "ARTO"
DEVELOPER = "Human Centric Works"
COMPANY_LINE = "Human Centric Works · Hospet"
DEVELOPED_BY = "Developed by Human Centric Works · Hospet"
CLONE_OF = "A clone of Blender"
# End-user About line — engine credit without leading with Blender product chrome.
ENGINE_LINE = "Modelling engine"
LICENSE_LINE = "Licensed under the GNU General Public License, version 2 or later"

def _unit(color):
    return tuple(channel / 255.0 for channel in color)


def accent_rgb():
    return _unit(ACCENT)


def icon_id():
    """Preview icon for layout rows. Loaded on first draw, outside register()."""
    global _PREVIEWS
    import bpy
    path = os.path.join(_HERE, "mark.png")
    if _PREVIEWS is None:
        import bpy.utils.previews
        _PREVIEWS = bpy.utils.previews.new()
        _PREVIEWS.load("mark", path, "IMAGE")
    return _PREVIEWS["mark"].icon_id


def release_icon():
    global _PREVIEWS
    if _PREVIEWS is None:
        return
    import bpy.utils.previews
    bpy.utils.previews.remove(_PREVIEWS)
    _PREVIEWS = None


def _paint(obj, name, color):
    if obj is None or not hasattr(obj, name):
        return
    current = getattr(obj, name)
    try:
        length = len(current)
    except TypeError:
        setattr(obj, name, color[0] if not isinstance(color, tuple) else color)
        return
    value = color[:length]
    if length == 4 and len(color) == 3:
        value = (*color, 1.0)
    try:
        setattr(obj, name, value)
    except (TypeError, ValueError):
        pass


def _widget(widget, inner, text, inner_sel=None, text_sel=None, outline=None):
    _paint(widget, "inner", (*_unit(inner), 1.0))
    _paint(widget, "text", _unit(text))
    _paint(widget, "inner_sel", (*_unit(inner_sel or ACCENT_ON), 1.0))
    _paint(widget, "text_sel", _unit(text_sel or INK))
    _paint(widget, "outline", (*_unit(outline or EDGE), 1.0))
    _paint(widget, "outline_sel", (*_unit(SELECT), 1.0))
    _paint(widget, "item", (*_unit(ACCENT), 1.0))
    if hasattr(widget, "show_shaded"):
        widget.show_shaded = False
    if hasattr(widget, "shadetop"):
        widget.shadetop = 0
        widget.shadedown = 0
    if hasattr(widget, "roundness"):
        widget.roundness = 0.4


def palette():
    """Shell and canvas colours."""
    return {
        "fog": LAYER,
        "soft": LAYER,
        "soft_secondary": LAYER,
        "surface": WHITE,
        "ink": INK,
        "muted": MUTED,
        "edge": EDGE,
        "accent": ACCENT,
        "accent_on": HIGHLIGHT,
        "select": SELECT,
        "selected": HIGHLIGHT,
        "tile": FIELD,
        "canvas": CANVAS,
        "ai": AI_ACCENT,
        "cad": CAD_ACCENT,
        "header": WHITE,
        "panel": LAYER,
    }


def _flat_widget(widget, inner, text, inner_sel, outline, *, fill, roundness):
    """One widget colour slot. ``fill`` draws a box; otherwise only text shows until hover."""
    _paint(widget, "inner", (*_unit(inner), 1.0 if fill else 0.0))
    _paint(widget, "text", _unit(text))
    _paint(widget, "inner_sel", (*_unit(inner_sel), 1.0))
    _paint(widget, "text_sel", _unit(text))
    _paint(widget, "outline", (*_unit(outline), 1.0 if fill else 0.0))
    _paint(widget, "outline_sel", (*_unit(outline), 0.0))
    _paint(widget, "item", (*_unit(inner_sel), 1.0))
    if hasattr(widget, "show_shaded"):
        widget.show_shaded = False
    if hasattr(widget, "shadetop"):
        widget.shadetop = 0
        widget.shadedown = 0
    if hasattr(widget, "roundness"):
        widget.roundness = roundness


def _style_menus(ui, colors):
    """Dropdowns are one panel with flat rows. Idle rows have no button fill or border."""
    hover = FIELD
    panel = colors["surface"]
    ink = colors["ink"]
    edge = colors["edge"]
    slots = (
        # Popup panel: one surface, one border.
        ("wcol_menu_back", panel, True, 0.12),
        ("wcol_tooltip", panel, True, 0.12),
        # Rows stay empty until hover. Hover blends from this fill, so it is the highlight.
        ("wcol_menu_item", hover, False, 0.15),
        # Menu-bar titles are text. Hover uses inner_sel.
        ("wcol_pulldown", panel, False, 0.2),
    )
    for name, inner, fill, roundness in slots:
        widget = getattr(ui, name, None)
        if widget is None or not hasattr(widget, "inner"):
            continue
        _flat_widget(
            widget,
            inner,
            ink,
            hover,
            edge,
            fill=fill,
            roundness=roundness,
        )


def _style_tool_tiles(ui, colors):
    """Icon tiles stay empty until hover or the active tool, then the tile fills."""
    tile = colors["tile"]
    for name in ("wcol_regular", "wcol_tool", "wcol_toolbar_item"):
        widget = getattr(ui, name, None)
        if widget is None or not hasattr(widget, "inner_sel"):
            continue
        _paint(widget, "inner_sel", (*_unit(tile), 1.0))
        _paint(widget, "outline_sel", (*_unit(tile), 0.0))


def apply_theme(context):
    """ARTO UI: white and light grey chrome on a white canvas."""
    # The side panes close when the pointer leaves them.
    context.preferences.view.menu_close_leave = True
    colors = palette()
    theme = context.preferences.themes[0]
    ui = theme.user_interface
    names = (
        "wcol_regular", "wcol_tool", "wcol_toolbar_item", "wcol_radio",
        "wcol_text", "wcol_option", "wcol_toggle", "wcol_num", "wcol_numslider",
        "wcol_box", "wcol_menu", "wcol_pie_menu", "wcol_scroll",
        "wcol_progress", "wcol_list_item", "wcol_state",
    )
    for name in names:
        widget = getattr(ui, name, None)
        if widget is None or not hasattr(widget, "inner"):
            continue
        _widget(
            widget,
            colors["surface"],
            colors["ink"],
            inner_sel=colors["selected"],
            text_sel=INK,
            outline=colors["edge"],
        )
    _style_menus(ui, colors)
    _style_tool_tiles(ui, colors)
    _paint(ui, "editor_border", _unit(colors["edge"]))
    _paint(ui, "editor_outline", (*_unit(colors["edge"]), 1.0))
    _paint(ui, "editor_outline_active", (*_unit(colors["accent"]), 1.0))
    _paint(ui, "widget_text_cursor", _unit(colors["ink"]))
    _paint(ui, "panel_header", (*_unit(colors["header"]), 1.0))
    _paint(ui, "panel_title", _unit(colors["ink"]))
    _paint(ui, "panel_text", _unit(colors["ink"]))
    _paint(ui, "panel_back", (*_unit(colors["panel"]), 1.0))
    _paint(ui, "panel_sub_back", (*_unit(colors["soft"]), 1.0))
    _paint(ui, "panel_outline", (*_unit(colors["edge"]), 1.0))
    _paint(ui, "panel_active", (*_unit(colors["accent"]), 1.0))
    if hasattr(ui, "panel_roundness"):
        ui.panel_roundness = 0.2

    # Blender 5.x dropped per-editor panel colours and some ThemeSpace.back
    # slots (view_3d has gradients only). Paint what still exists.
    for space_name in ("topbar", "view_3d", "properties", "statusbar", "outliner", "preferences"):
        space = getattr(theme, space_name, None)
        if space is None:
            continue
        slot = getattr(space, "space", space)
        back = colors["panel"] if space_name == "properties" else colors["fog"]
        header = colors["header"]
        _paint(slot, "header", (*_unit(header), 1.0))
        _paint(slot, "header_text", _unit(colors["ink"]))
        _paint(slot, "header_text_hi", _unit(colors["ink"]))
        _paint(slot, "title", _unit(colors["ink"]))
        _paint(slot, "text", _unit(colors["ink"]))
        _paint(slot, "text_hi", _unit(colors["ink"]))
        if hasattr(slot, "back"):
            _paint(slot, "back", _unit(back))
        gradients = getattr(slot, "gradients", None)
        if gradients is not None:
            if hasattr(gradients, "background_type"):
                try:
                    gradients.background_type = "SINGLE_COLOR"
                except (TypeError, ValueError):
                    pass
            # SketchUp-like canvas: solid paper, independent of chrome.
            canvas = colors["canvas"] if space_name == "view_3d" else colors["fog"]
            _paint(gradients, "high_gradient", _unit(canvas))
            _paint(gradients, "gradient", _unit(canvas))
    # Tabs (5.x) sit next to the tool strip / BIM strip.
    tab = getattr(ui, "wcol_tab", None)
    if tab is not None and hasattr(tab, "inner"):
        _widget(
            tab,
            colors["soft"],
            colors["ink"],
            inner_sel=colors["selected"],
            text_sel=INK,
            outline=colors["edge"],
        )

    view = getattr(theme, "view_3d", None)
    if view is not None:
        # Thin grey lines that sit with the model's colours, and no dots at the corners.
        line = (132, 130, 126)
        _paint(view, "wire", _unit(line))
        _paint(view, "wire_edit", _unit(line))
        _paint(view, "vertex", _unit(line))
        for name in ("edge_width", "vertex_size"):
            if hasattr(view, name):
                setattr(view, name, 1)
        _paint(view, "vertex_select", _unit(colors["select"]))
        _paint(view, "edge_select", _unit(colors["select"]))
        face_fill = colors["canvas"]
        _paint(view, "face", (*_unit(face_fill), 0.0))
        _paint(view, "face_select", (*_unit(colors["accent"]), 0.45))
        _paint(view, "face_mode_select", (*_unit(colors["accent"]), 0.45))
        _paint(view, "grid", _unit(colors["edge"]))
        _paint(view, "object_selected", _unit(colors["select"]))
        _paint(view, "object_active", _unit(colors["select"]))

    preferences = getattr(context.preferences, "view", None)
    if preferences is not None and hasattr(preferences, "show_splash"):
        preferences.show_splash = False
    if preferences is not None and hasattr(preferences, "font_path_ui") and os.path.isfile(FONT_FILE):
        # Noto Sans, unless the user has chosen a font of their own. Segoe UI was the earlier default.
        if not preferences.font_path_ui or preferences.font_path_ui.lower().endswith("segoeui.ttf"):
            preferences.font_path_ui = FONT_FILE
