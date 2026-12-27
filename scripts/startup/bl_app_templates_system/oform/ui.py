# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Menus, status bar, keymap, theme and the starting window.

The window is a menu bar, the tool column on the left and one view. The side
panes float on the view (panes.py).
"""

import traceback

import bpy

import mesh_cache
import panes
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, FloatVectorProperty, StringProperty
from bpy.types import Menu, Operator, Panel

import brand
import design

_DRAW = []
_KEYMAPS = []
_SAVED_KEYS = []
_UI = False
_ICON_SCALE = design.ICON_SCALE


# SketchUp Large Tool Set order (icon-only). Separators match the reference strip.
# https://help.sketchup.com/en/sketchup/getting-started-toolbar
_LARGE_TOOL_SET = (
    # Select / modify
    ("oform.tool_select", "Select"),
    ("oform.make_component", "Make Component"),
    ("oform.tool_paint", "Paint Bucket"),
    ("oform.tool_eraser", "Eraser"),
    None,  # separator
    # Draw
    ("oform.tool_line", "Line"),
    ("oform.tool_freehand", "Freehand"),
    ("oform.tool_rectangle", "Rectangle"),
    ("oform.tool_circle", "Circle"),
    ("oform.tool_polygon", "Polygon"),
    ("oform.tool_arc", "Arc"),
    None,
    # Transform
    ("oform.tool_move", "Move"),
    ("oform.tool_push_pull", "Push/Pull"),
    ("oform.tool_rotate", "Rotate"),
    ("oform.tool_follow_me", "Follow Me"),
    ("oform.tool_scale", "Scale"),
    ("oform.tool_offset", "Offset"),
    None,
    # Construction
    ("oform.tool_tape", "Tape Measure"),
    ("oform.tool_protractor", "Protractor"),
    None,
    # Camera
    ("oform.tool_orbit", "Orbit"),
    ("oform.tool_pan", "Pan"),
    ("oform.tool_zoom", "Zoom"),
    ("oform.tool_zoom_extents", "Zoom Extents"),

)

# Named groups kept for header status / menus (not drawn as separate panels).
_GROUPS = (
    ("Select", (
        ("oform.tool_select", "Select"),
        ("oform.make_component", "Make Component"),
        ("oform.tool_paint", "Paint"),
        ("oform.tool_eraser", "Eraser"),
    )),
    ("Draw", (
        ("oform.tool_line", "Line"),
        ("oform.tool_freehand", "Freehand"),
        ("oform.tool_rectangle", "Rectangle"),
        ("oform.tool_circle", "Circle"),
        ("oform.tool_polygon", "Polygon"),
        ("oform.tool_arc", "Arc"),
    )),
    ("Edit", (
        ("oform.tool_move", "Move"),
        ("oform.tool_push_pull", "Push/Pull"),
        ("oform.tool_rotate", "Rotate"),
        ("oform.tool_follow_me", "Follow Me"),
        ("oform.tool_scale", "Scale"),
        ("oform.tool_offset", "Offset"),
    )),
    ("Measure", (
        ("oform.tool_tape", "Tape Measure"),
        ("oform.tool_protractor", "Protractor"),
        ("oform.tool_back_edges", "Back Edges"),
    )),
    ("View", (
        ("oform.tool_orbit", "Orbit"),
        ("oform.tool_pan", "Pan"),
        ("oform.tool_zoom", "Zoom"),
        ("oform.tool_zoom_extents", "Zoom Extents"),
    )),
    ("Solids", (
        ("oform.boolean_union", "Solid Union"),
        ("oform.boolean_subtract", "Solid Subtract"),
        ("oform.boolean_intersect", "Solid Intersect"),
        ("oform.solid_inspect", "Inspect Solid"),
    )),
)

_TOOLS = tuple(
    tool for item in _LARGE_TOOL_SET if item is not None for tool in (item,)
)
_GROUP_OF = {idname: group for group, tools in _GROUPS for idname, _label in tools}

# Built-in Blender icons approximating the SketchUp Large Tool Set glyphs.
_TOOL_ICONS = {
    "oform.tool_select": "CURSOR",
    "oform.make_component": "MOD_ARRAY",
    "oform.tool_eraser": "X",
    "oform.tool_paint": "BRUSH_DATA",
    "oform.tool_line": "LINE_DATA",
    "oform.tool_freehand": "GREASEPENCIL",
    "oform.tool_arc": "FORCE_CURVE",
    "oform.tool_rectangle": "MESH_PLANE",
    "oform.tool_circle": "MESH_CIRCLE",
    "oform.tool_polygon": "SEQ_CHROMA_SCOPE",
    "oform.tool_push_pull": "EMPTY_SINGLE_ARROW",
    "oform.tool_follow_me": "CURVE_PATH",
    "oform.tool_offset": "MOD_SOLIDIFY",
    "oform.tool_move": "ORIENTATION_GLOBAL",
    "oform.copy_selection": "DUPLICATE",
    "oform.preferences_hint": "PREFERENCES",
    "oform.tool_rotate": "DRIVER_ROTATIONAL_DIFFERENCE",
    "oform.tool_scale": "FULLSCREEN_ENTER",
    "oform.boolean_trim": "MOD_BOOLEAN",
    "oform.boolean_union": "SELECT_EXTEND",
    "oform.boolean_subtract": "SELECT_SUBTRACT",
    "oform.boolean_intersect": "SELECT_INTERSECT",
    "oform.solid_inspect": "MESH_CUBE",
    "oform.tool_tape": "DRIVER_DISTANCE",
    "oform.tool_protractor": "DRIVER_ROTATIONAL_DIFFERENCE",
    "oform.tool_back_edges": "MOD_WIREFRAME",
    "oform.tool_orbit": "VIEW3D",
    "oform.tool_pan": "VIEW_PAN",
    "oform.tool_zoom": "VIEWZOOM",
    "oform.tool_zoom_extents": "ZOOM_ALL",
    "oform.bim_export_ifc": "EXPORT",
    "oform.bim_import_ifc": "IMPORT",
}


def _tool_icon(idname):
    return _TOOL_ICONS.get(idname, "NONE")


# Custom SketchUp-style glyphs (icons/*.png). Fallback to Blender icons.
_ICON_FILES = {
    "oform.tool_select": "select.png",
    "oform.make_component": "component.png",
    "oform.tool_paint": "paint.png",
    "oform.tool_eraser": "eraser.png",
    "oform.tool_line": "line.png",
    "oform.tool_freehand": "freehand.png",
    "oform.tool_rectangle": "rectangle.png",
    "oform.tool_circle": "circle.png",
    "oform.tool_polygon": "polygon.png",
    "oform.tool_arc": "arc.png",
    "oform.tool_move": "move.png",
    "oform.tool_push_pull": "push_pull.png",
    "oform.tool_rotate": "rotate.png",
    "oform.tool_follow_me": "follow_me.png",
    "oform.tool_scale": "scale.png",
    "oform.tool_offset": "offset.png",
    "oform.copy_selection": "copy.png",
    "oform.boolean_trim": "trim.png",
    "oform.preferences_hint": "gear.png",
    "oform.tool_tape": "tape.png",
    "oform.tool_protractor": "protractor.png",
    "oform.tool_back_edges": "back_edges.png",
    "oform.tool_orbit": "orbit.png",
    "oform.tool_pan": "pan.png",
    "oform.tool_zoom": "zoom.png",
    "oform.tool_zoom_extents": "zoom_extents.png",
    # Solids use built-in icons until dedicated glyphs ship
}
_TOOL_PREVIEWS = None


def _tool_icon_value(idname):
    """Custom preview icon id, or 0 to use the built-in ``icon=`` fallback."""
    global _TOOL_PREVIEWS
    path_name = _ICON_FILES.get(idname)
    if not path_name:
        return 0
    import os

    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
    path = os.path.join(folder, path_name)
    if not os.path.isfile(path):
        return 0
    if _TOOL_PREVIEWS is None:
        import bpy.utils.previews

        _TOOL_PREVIEWS = bpy.utils.previews.new()
    key = idname.replace(".", "_")
    if key not in _TOOL_PREVIEWS:
        _TOOL_PREVIEWS.load(key, path, "IMAGE")
    return _TOOL_PREVIEWS[key].icon_id


def _release_tool_icons():
    global _TOOL_PREVIEWS
    if _TOOL_PREVIEWS is None:
        return
    import bpy.utils.previews

    bpy.utils.previews.remove(_TOOL_PREVIEWS)
    _TOOL_PREVIEWS = None

# (idname, key, shift, ctrl). Shift+Z and Ctrl+G are the modified shortcuts.
# SketchUp-aligned defaults: https://help.sketchup.com/en/default-keyboard-shortcuts
# SketchUp defaults + Reddit power-user mappings (U/Shift+U, Y, Shift+V, hide rest).
_SHORTCUTS = (
    ("oform.cancel_command", "ESC", False, False),
    ("oform.tool_select", "SPACE", False, False),
    ("oform.tool_eraser", "E", False, False),
    ("oform.tool_paint", "B", False, False),
    ("oform.tool_line", "L", False, False),
    ("oform.tool_freehand", "L", True, False),
    ("oform.tool_arc", "A", False, False),
    ("oform.tool_rectangle", "R", False, False),
    ("oform.tool_circle", "C", False, False),
    ("oform.tool_polygon", "N", False, False),
    ("oform.tool_push_pull", "P", False, False),
    ("oform.tool_follow_me", "J", False, False),
    ("oform.tool_offset", "F", False, False),
    ("oform.tool_move", "M", False, False),
    ("oform.tool_rotate", "Q", False, False),
    ("oform.tool_scale", "S", False, False),
    ("oform.tool_tape", "T", False, False),
    ("oform.tool_protractor", "X", False, False),
    ("oform.tool_back_edges", "K", False, False),
    ("oform.make_component", "G", False, False),
    ("oform.make_group", "G", False, True),
    ("oform.delete_selection", "DEL", False, False),
    ("oform.tool_orbit", "O", False, False),
    ("oform.tool_pan", "H", False, False),
    ("oform.tool_zoom", "Z", False, False),
    ("oform.tool_zoom_extents", "Z", True, False),
    # Power-user (r/Sketchup + QRC workflows)
    ("oform.unhide_last", "U", False, False),
    ("oform.unhide_all", "U", True, False),
    ("oform.hide_selected", "H", False, True),
    ("oform.hide_rest", "H", True, True),
    ("oform.reverse_faces", "Y", False, False),
    ("oform.paste_in_place", "V", True, False),
    ("oform.copy_selection", "C", False, True),
    ("oform.cut_selection", "X", False, True),
    ("oform.paste_in_place", "V", False, True),
    ("oform.select_all", "A", False, True),
    ("oform.deselect_all", "T", False, True),
    ("ed.redo", "Y", False, True),
    ("oform.delete_guides", "G", True, True),
    ("oform.face_style", "X", True, True),
    ("oform.previous_view", "LEFT_BRACKET", False, False),
    ("oform.zoom_window", "W", False, False),
)

_PLAIN_KEYS = {item[1] for item in _SHORTCUTS if not item[2] and not item[3]}


def _view_item(layout, mode, text):
    operator = layout.operator("oform.view", text=text)
    operator.mode = mode


class OFORM_MT_file_import(Menu):
    bl_idname = "OFORM_MT_file_import"
    bl_label = "Import"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.import_obj", text="OBJ (.obj)…")
        layout.operator("oform.import_skp", text="SketchUp (.skp)…")
        layout.operator("oform.import_dwg", text="DWG (.dwg)…")
        layout.operator("oform.import_dxf", text="DXF (.dxf)…")
        layout.separator()
        layout.operator("oform.bim_import_ifc", text="IFC (.ifc, .ifczip)…")


class OFORM_MT_file_export(Menu):
    bl_idname = "OFORM_MT_file_export"
    bl_label = "Export"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.export_obj", text="OBJ (.obj)…")
        layout.operator("oform.export_skp", text="SketchUp (.skp)…")
        layout.operator("oform.export_dwg", text="DWG (.dwg)…")
        layout.operator("oform.export_dxf", text="DXF (.dxf)…")
        layout.separator()
        layout.operator("oform.bim_export_ifc", text="IFC (.ifc, .ifczip)…")


class OFORM_MT_file(Menu):
    bl_idname = "OFORM_MT_file"
    bl_label = "File"

    def draw(self, _context):
        layout = self.layout
        layout.operator("wm.read_homefile", text="New")
        layout.operator("wm.open_mainfile", text="Open…")
        layout.separator()
        layout.operator("wm.save_mainfile", text="Save")
        layout.operator("wm.save_as_mainfile", text="Save As…")
        layout.separator()
        layout.menu("OFORM_MT_file_import", text="Import")
        layout.menu("OFORM_MT_file_export", text="Export")
        layout.separator()
        layout.operator("wm.quit_blender", text="Quit")


class OFORM_MT_edit_hide(Menu):
    bl_idname = "OFORM_MT_edit_hide"
    bl_label = "Hide"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.hide_selected", text="Hide")
        layout.operator("oform.hide_rest", text="Hide Rest of Model")
        layout.separator()
        layout.operator("oform.unhide_last", text="Unhide Last")
        layout.operator("oform.unhide_all", text="Unhide All")


class OFORM_MT_edit_group(Menu):
    bl_idname = "OFORM_MT_edit_group"
    bl_label = "Group"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.make_group", text="Make Group")
        layout.operator("oform.make_component", text="Make Component")
        layout.operator("oform.instance_component", text="Instance Component")
        layout.separator()
        layout.operator("oform.enter_group", text="Edit Group")
        layout.operator("oform.exit_group", text="Close Group")
        layout.separator()
        layout.operator("oform.explode", text="Explode")


class OFORM_MT_edit(Menu):
    bl_idname = "OFORM_MT_edit"
    bl_label = "Edit"

    def draw(self, context):
        layout = self.layout
        layout.operator("ed.undo", text="Undo")
        layout.operator("ed.redo", text="Redo")
        layout.separator()
        layout.operator("oform.cut_selection", text="Cut")
        layout.operator("oform.copy_selection", text="Copy")
        layout.operator("oform.paste_in_place", text="Paste in Place")
        layout.operator("oform.delete_selection", text="Delete")
        layout.operator("oform.delete_guides", text="Delete Guides")
        layout.separator()
        layout.operator("oform.select_all", text="Select All")
        layout.operator("oform.deselect_all", text="Select None")
        layout.separator()
        layout.menu("OFORM_MT_edit_hide", text="Hide")
        layout.menu("OFORM_MT_edit_group", text="Group")
        layout.operator("oform.reverse_faces", text="Reverse Faces")


class OFORM_MT_solids(Menu):
    bl_idname = "OFORM_MT_solids"
    bl_label = "Solid"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.boolean_trim", text="Trim")
        layout.operator("oform.boolean_union", text="Union", icon=_tool_icon("oform.boolean_union"))
        layout.operator(
            "oform.boolean_subtract", text="Subtract", icon=_tool_icon("oform.boolean_subtract")
        )
        layout.operator(
            "oform.boolean_intersect",
            text="Intersect",
            icon=_tool_icon("oform.boolean_intersect"),
        )
        layout.operator("oform.boolean_outer_shell", text="Outer Shell")
        layout.separator()
        layout.operator(
            "oform.solid_inspect", text="Inspect", icon=_tool_icon("oform.solid_inspect")
        )


class OFORM_MT_entity(Menu):
    """Right-click menu for what is selected, as in SketchUp."""

    bl_idname = "OFORM_MT_entity"
    bl_label = "Entity"

    def draw(self, context):
        layout = self.layout
        layout.operator("oform.delete_selection", text="Erase")
        layout.operator("oform.hide_selected", text="Hide")
        layout.separator()
        layout.operator("oform.make_component", text="Make Component")
        layout.operator("oform.make_group", text="Make Group")
        layout.operator("oform.enter_group", text="Edit Group")
        layout.operator("oform.explode", text="Explode")
        layout.separator()
        layout.operator("oform.reverse_faces", text="Reverse Faces")
        layout.operator("oform.tool_zoom_extents", text="Zoom Extents")


class OFORM_MT_camera(Menu):
    bl_idname = "OFORM_MT_camera"
    bl_label = "Camera"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.previous_view", text="Previous")
        layout.menu("OFORM_MT_view_standard", text="Standard Views")
        layout.separator()
        for idname, label in (("oform.tool_orbit", "Orbit"), ("oform.tool_pan", "Pan"), ("oform.tool_zoom", "Zoom")):
            layout.operator(idname, text=label, icon=_tool_icon(idname))
        layout.operator("oform.zoom_window", text="Zoom Window")
        layout.operator("oform.tool_zoom_extents", text="Zoom Extents", icon=_tool_icon("oform.tool_zoom_extents"))


class OFORM_MT_view_standard(Menu):
    bl_idname = "OFORM_MT_view_standard"
    bl_label = "Standard Views"

    def draw(self, _context):
        layout = self.layout
        _view_item(layout, "TOP", "Top")
        _view_item(layout, "FRONT", "Front")
        _view_item(layout, "RIGHT", "Right")
        _view_item(layout, "ISO", "Iso")
        layout.separator()
        _view_item(layout, "PERSP", "Perspective")
        _view_item(layout, "ORTHO", "Parallel Projection")


class OFORM_MT_view_style(Menu):
    bl_idname = "OFORM_MT_view_style"
    bl_label = "Face Style"

    def draw(self, _context):
        layout = self.layout
        op = layout.operator("oform.face_style", text="Shaded")
        op.style = "shaded"
        op = layout.operator("oform.face_style", text="X-Ray")
        op.style = "xray"
        op = layout.operator("oform.face_style", text="Wireframe")
        op.style = "wire"
        op = layout.operator("oform.face_style", text="Monochrome")
        op.style = "mono"


class OFORM_MT_view(Menu):
    bl_idname = "OFORM_MT_view"
    bl_label = "View"

    def draw(self, context):
        layout = self.layout
        layout.menu("OFORM_MT_view_style", text="Face Style")
        layout.operator("oform.tool_back_edges", text="Back Edges", icon=_tool_icon("oform.tool_back_edges"))


class OFORM_MT_draw(Menu):
    bl_idname = "OFORM_MT_draw"
    bl_label = "Draw"

    def draw(self, _context):
        layout = self.layout
        layout.operator("oform.tool_line", text="Line", icon=_tool_icon("oform.tool_line"))
        layout.operator("oform.tool_freehand", text="Freehand", icon=_tool_icon("oform.tool_freehand"))
        layout.operator("oform.tool_circle", text="Circle", icon=_tool_icon("oform.tool_circle"))
        layout.operator("oform.tool_arc", text="Arc", icon=_tool_icon("oform.tool_arc"))
        layout.operator("oform.tool_rectangle", text="Rectangle", icon=_tool_icon("oform.tool_rectangle"))
        layout.operator("oform.tool_polygon", text="Polygon", icon=_tool_icon("oform.tool_polygon"))


class OFORM_MT_tools(Menu):
    bl_idname = "OFORM_MT_tools"
    bl_label = "Tools"

    def draw(self, context):
        layout = self.layout
        layout.operator("oform.tool_select", text="Select")
        layout.operator("oform.tool_eraser", text="Eraser")
        layout.operator("oform.tool_paint", text="Paint Bucket")
        layout.separator()
        layout.operator("oform.tool_move", text="Move")
        layout.operator("oform.tool_rotate", text="Rotate")
        layout.operator("oform.tool_scale", text="Scale")
        layout.separator()
        layout.operator("oform.tool_push_pull", text="Push/Pull")
        layout.operator("oform.tool_follow_me", text="Follow Me")
        layout.operator("oform.tool_offset", text="Offset")
        layout.separator()
        layout.menu("OFORM_MT_solids", text="Solid Tools")
        layout.separator()
        layout.operator("oform.tool_tape", text="Tape Measure")
        layout.operator("oform.tool_protractor", text="Protractor")


class OFORM_MT_units(Menu):
    bl_idname = "OFORM_MT_units"
    bl_label = "Units"

    def draw(self, context):
        import units as units_mod

        layout = self.layout
        current = units_mod.current_unit(context.scene)
        layout.label(text="Model unit (bare numbers)")
        layout.separator()
        for key, label, _scale in units_mod.UNIT_CHOICES:
            op = layout.operator(
                "oform.set_units",
                text=label,
                depress=key == current,
            )
            op.unit = key
        layout.separator()
        tip = layout.column()
        tip.enabled = False
        tip.label(text="VCB always accepts mixed units:")
        tip.label(text="10'  ·  6\"  ·  5'6\"  ·  100mm  ·  2.5m")


class OFORM_OT_set_units(Operator):
    bl_idname = "oform.set_units"
    bl_label = "Set Units"
    bl_description = "Set the model length unit for bare VCB numbers and display"
    bl_options = {"REGISTER"}

    unit: EnumProperty(
        name="Unit",
        items=(
            ("m", "Meters", "Bare numbers are metres"),
            ("mm", "Millimeters", "Bare numbers are millimetres"),
            ("cm", "Centimeters", "Bare numbers are centimetres"),
            ("ft", "Feet", "Bare numbers are feet"),
            ("in", "Inches", "Bare numbers are inches"),
        ),
        default="m",
    )

    def execute(self, context):
        import units as units_mod

        key = units_mod.set_unit(context.scene, self.unit)
        msg = "Units: " + units_mod.label_of(key)
        context.scene.oform_status = msg
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class OFORM_MT_window(Menu):
    bl_idname = "OFORM_MT_window"
    bl_label = "Window"

    def draw(self, _context):
        layout = self.layout
        layout.menu("OFORM_MT_units", text="Units")
        layout.separator()
        layout.operator("wm.window_fullscreen_toggle", text="Full Screen")
        layout.operator("oform.preferences_hint", text="Preferences…")


class OFORM_MT_help_keys(Menu):
    bl_idname = "OFORM_MT_help_keys"
    bl_label = "Keyboard"

    def draw(self, _context):
        layout = self.layout
        for line in (
            "Space Select · E Erase · B Paint",
            "L Line · Shift+L Polyline · A Arc · R Rectangle · C Circle · N Polygon",
            "P Push/Pull · J Follow Me · F Offset · M Move · Q Rotate · S Scale",
            "T Distance · X Angle · K Back Edges",
            "G Component · Ctrl+G Group · Delete removes the selection",
            "O Orbit · H Pan · Z Zoom · Shift+Z Extents",
            "U Unhide Last · Shift+U Unhide All · Ctrl+H Hide · Ctrl+Shift+H Hide Rest",
            "Y Reverse Faces · Shift+V Paste in Place · Ctrl+Shift+X Face Style",
        ):
            row = layout.row()
            row.enabled = False
            row.label(text=line)


class OFORM_MT_help(Menu):
    bl_idname = "OFORM_MT_help"
    bl_label = "Help"

    def draw(self, _context):
        layout = self.layout
        layout.operator("wm.splash_about", text="About " + brand.PRODUCT)
        layout.separator()
        layout.label(text=brand.SUITE)
        layout.label(text=brand.DEVELOPED_BY)
        layout.separator()
        layout.menu("OFORM_MT_help_keys", text="Keyboard")
        layout.separator()
        for line in (
            "Double-click a group to edit. Esc closes it.",
            "Select: click, double-click related, triple-click connected.",
            "Draw on a face to lock that working plane.",
            "Ctrl with Move, Rotate, or Push/Pull copies. Then 5x or 3/ and Enter.",
            "Shift locks inference. Arrows lock axes. Type a length and Enter.",
            "Tools → Solid Tools: Union, Subtract, Intersect, Outer Shell, Inspect.",
            "Push/Pull: double-click a face to repeat the last distance.",
            "Right-click for the Entity menu: erase, hide, group, component.",
            "Units: Window → Units, or the status bar. VCB: 10'  6\"  100mm  2.5m",
        ):
            row = layout.row()
            row.enabled = False
            row.label(text=line)


# Every menu class, including submenus. The bar draws _BAR_MENUS only.
_MENUS = (
    OFORM_MT_camera,
    OFORM_MT_file_import,
    OFORM_MT_file_export,
    OFORM_MT_file,
    OFORM_MT_edit_hide,
    OFORM_MT_edit_group,
    OFORM_MT_edit,
    OFORM_MT_view_standard,
    OFORM_MT_view_style,
    OFORM_MT_view,
    OFORM_MT_draw,
    OFORM_MT_solids,
    OFORM_MT_tools,
    OFORM_MT_entity,
    OFORM_MT_units,
    OFORM_MT_window,
    OFORM_MT_help_keys,
    OFORM_MT_help,
)

# SketchUp's bar order, limited to the menus ARTO Model actually has.
_BAR_MENUS = (
    OFORM_MT_file,
    OFORM_MT_edit,
    OFORM_MT_view,
    OFORM_MT_camera,
    OFORM_MT_draw,
    OFORM_MT_tools,
    OFORM_MT_window,
    OFORM_MT_help,
)


def _draw_menus(self, _context):
    layout = self.layout
    for menu in _BAR_MENUS:
        layout.menu(menu.bl_idname)


def _draw_topbar(self, context):
    # Menu row only. The modelling toolbar is the full-width line under it.
    if context.region.alignment == "RIGHT":
        return
    from bl_ui.space_topbar import TOPBAR_MT_editor_menus

    TOPBAR_MT_editor_menus.draw_collapsible(context, self.layout)


def _draw_splash(self, _context):
    layout = self.layout
    layout.operator_context = "EXEC_DEFAULT"
    column = layout.column()
    column.operator("wm.read_homefile", text="New")
    column.operator("wm.open_mainfile", text="Open...")
    column.separator()
    column.label(text=brand.PRODUCT)
    column.label(text=brand.TAGLINE)
    column.label(text=brand.PRINCIPLE)
    column.separator()
    column.label(text=brand.SUITE)
    credit = column.row()
    credit.enabled = False
    credit.label(text=brand.DEVELOPED_BY)


def _draw_about(self, _context):
    column = self.layout.column()
    column.label(text=brand.PRODUCT)
    column.label(text=brand.TAGLINE)
    column.label(text=brand.PRINCIPLE)
    column.separator()
    column.label(text=brand.SUITE)
    column.label(text=brand.DEVELOPED_BY)
    column.separator()
    column.label(text=brand.ENGINE_LINE + " " + bpy.app.version_string)
    column.label(text=brand.LICENSE_LINE)


def _draw_properties_header(self, context):
    """The tool column has no header."""
    if _is_toolbar_area(context.area):
        return
    self.layout.label(text=brand.PRODUCT)


def _active_tool(context):
    scene = context.scene
    active = getattr(scene, "oform_tool", "") if scene is not None else ""
    return active or "oform.tool_select"


def _draw_view3d_header(self, context):
    # Active tool once (avoid "Select · Select"); prefer custom glyph.
    active = _active_tool(context)
    label = dict(_TOOLS).get(active, "Select")
    group = _GROUP_OF.get(active, "Select")
    if group == label:
        text = label
    elif group in {"Select", "Draw", "Edit", "Measure", "View", "Solids"}:
        text = "{} · {}".format(group, label) if group != label else label
        if group == "Select" and label == "Select":
            text = "Select"
    else:
        text = label
    custom = _tool_icon_value(active)
    row = self.layout.row(align=True)
    if custom:
        row.label(text=text, icon_value=custom)
    else:
        row.label(text=text, icon=_tool_icon(active))


def _draw_status(self, context):
    import units as units_mod

    layout = self.layout
    scene = context.scene
    status = getattr(scene, "oform_status", "") if scene is not None else ""
    measure = getattr(scene, "oform_measure", "") if scene is not None else ""
    layout.label(text=status or "Ready")
    layout.separator_spacer()
    units_mod.draw_status_chips(layout, scene)
    layout.separator()
    # Visible VCB (Measurements) — SketchUp-style typed dimensions surface.
    box = layout.row(align=True)
    box.alignment = "RIGHT"
    box.ui_units_x = 14
    if measure:
        box.label(text="Measurements  " + measure, icon="DRIVER_DISTANCE")
    else:
        box.label(text="Measurements")


def _swap(cls, name, fn):
    _DRAW.append((cls, name, getattr(cls, name)))
    setattr(cls, name, fn)


def register_properties():
    scene = bpy.types.Scene
    if hasattr(scene, "oform_status"):
        return
    scene.oform_status = StringProperty(name="ARTO Model Status", default="Select a tool")
    scene.oform_measure = StringProperty(name="ARTO Model Measure", default="")
    scene.oform_tool = StringProperty(name="ARTO Model Tool", default="")
    scene.oform_color = FloatVectorProperty(
        name="ARTO Model Color",
        size=3,
        subtype="COLOR",
        min=0.0,
        max=1.0,
        default=brand.accent_rgb(),
    )


def unregister_properties():
    scene = bpy.types.Scene
    for name in ("oform_status", "oform_measure", "oform_tool", "oform_color"):
        if hasattr(scene, name):
            delattr(scene, name)


def _conflicts(kmi):
    if kmi.idname.startswith("oform."):
        return False
    if kmi.idname.startswith(_NOT_FOR_MODELLING):
        return True
    if kmi.idname == "object.mode_set" and kmi.type == "TAB":
        return True
    # Prefer ARTO Model cancel over Blender's screen.animation_cancel / view3d escapes
    # when no modal operator is active (modals still receive Esc first).
    if kmi.type == "ESC" and not kmi.ctrl and not kmi.alt and not kmi.shift:
        return True
    if kmi.type not in _PLAIN_KEYS:
        return False
    if kmi.ctrl or kmi.alt or kmi.oskey or getattr(kmi, "hyper", False):
        return False
    if kmi.type == "Z":
        return True
    return not kmi.shift


# Blender parts a building modeller has no use for. Their keys are switched off.
_NOT_FOR_MODELLING = (
    "render.", "anim.", "action.", "graph.", "nla.", "marker.", "sculpt.", "sculpt_curves.", "paint.", "brush.",
    "armature.", "pose.", "poselib.", "particle.", "clip.", "sequencer.", "rigidbody.", "screen.animation_",
    "screen.frame_", "screen.keyframe_", "screen.marker_", "screen.space_type_set", "screen.workspace",
    "screen.area_split", "screen.userpref", "wm.search_", "wm.call_menu_pie", "object.mode_",
    "view3d.toggle_shading", "view3d.camera", "view3d.view_camera", "view3d.object_as_camera", "view3d.render_border",
)


def _known_key(kmi):
    for saved, _active in _SAVED_KEYS:
        try:
            if saved == kmi:
                return True
        except ReferenceError:
            continue
    return False


def _takes_ctrl_key(keymap, kmi):
    """A Blender mesh or object key that would win over SketchUp's Ctrl keys while drawing."""
    if keymap.name not in {"Mesh", "Object Mode", "3D View", "Screen", "Window"}:
        return False
    if not kmi.ctrl or kmi.shift or kmi.alt or kmi.type not in {"A", "T", "C", "X", "V", "Y"}:
        return False
    return not kmi.idname.startswith(("oform.", "ed."))


def _deactivate_conflicts():
    user = bpy.context.window_manager.keyconfigs.user
    if user is None:
        return
    for keymap in user.keymaps:
        for kmi in keymap.keymap_items:
            if not (_conflicts(kmi) or _takes_ctrl_key(keymap, kmi)) or _known_key(kmi):
                continue
            _SAVED_KEYS.append((kmi, kmi.active))
            kmi.active = False


def _addon_has_tools():
    addon = bpy.context.window_manager.keyconfigs.addon
    if addon is None:
        return False
    for keymap in addon.keymaps:
        for kmi in keymap.keymap_items:
            if kmi.idname == "oform.tool_line":
                return True
    return False


def _ensure_esc_cancel(addon):
    """Bind Esc → cancel when the tool keymap already exists."""
    _deactivate_conflicts()
    for name, space in (("Window", "EMPTY"), ("3D View", "VIEW_3D")):
        keymap = addon.keymaps.new(name=name, space_type=space, region_type="WINDOW")
        if keymap not in _KEYMAPS:
            _KEYMAPS.append(keymap)
        has_esc = any(
            kmi.idname == "oform.cancel_command" and kmi.type == "ESC"
            for kmi in keymap.keymap_items
        )
        if not has_esc:
            keymap.keymap_items.new("oform.cancel_command", "ESC", "PRESS")


def _setup_keymap():
    addon = bpy.context.window_manager.keyconfigs.addon
    if addon is None:
        return
    if _addon_has_tools():
        _ensure_esc_cancel(addon)
        return
    _deactivate_conflicts()
    window_map = addon.keymaps.new(name="Window", space_type="EMPTY", region_type="WINDOW")
    view_map = addon.keymaps.new(name="3D View", space_type="VIEW_3D", region_type="WINDOW")
    _KEYMAPS.extend((window_map, view_map))
    for keymap in (window_map, view_map):
        for idname, key, shift, ctrl in _SHORTCUTS:
            keymap.keymap_items.new(idname, key, "PRESS", shift=shift, ctrl=ctrl)


def _remove_keymap():
    addon = None
    try:
        addon = bpy.context.window_manager.keyconfigs.addon
    except (AttributeError, RuntimeError):
        addon = None
    if addon is not None:
        for keymap in list(_KEYMAPS):
            try:
                addon.keymaps.remove(keymap)
            except (RuntimeError, ReferenceError):
                pass
    _KEYMAPS.clear()
    for kmi, active in _SAVED_KEYS:
        try:
            kmi.active = active
        except (ReferenceError, RuntimeError):
            pass
    _SAVED_KEYS.clear()


_REMOVED_ADDONS = (
    "io_anim_bvh",
    "pose_library",
    "rigify",
    "viewport_vr_preview",
    "node_wrangler",
    "hydra_storm",
)


def _disable_foreign_io():
    """Drop glTF and the other bundled translators. ARTO Model's file menu is the list."""
    try:
        import addon_utils

        prefs = bpy.context.preferences
        for name in _REMOVED_ADDONS + ("io_scene_gltf2",):
            addon = prefs.addons.get(name)
            if addon is None:
                continue
            try:
                prefs.addons.remove(addon)
            except Exception:
                try:
                    addon_utils.disable(name, default_set=True)
                except Exception:
                    pass
    except Exception:
        traceback.print_exc()


def _close_extra_areas(context):
    """Keep only the modeling shell: 3D view, top bar, status, left tools pane."""
    window = context.window
    screen = context.screen if context.screen is not None else getattr(window, "screen", None)
    if window is None or screen is None:
        return
    screen.show_statusbar = True
    keep = {"VIEW_3D", "TOPBAR", "STATUSBAR", "PROPERTIES"}
    for _guard in range(24):
        extra = [area for area in screen.areas if area.type not in keep]
        if not extra:
            return
        area = extra[0]
        region = next((item for item in area.regions if item.type == "WINDOW"), None)
        override = {"window": window, "screen": screen, "area": area}
        if region is not None:
            override["region"] = region
        before = len(screen.areas)
        try:
            with context.temp_override(**override):
                bpy.ops.screen.area_close()
        except (RuntimeError, TypeError):
            return
        if len(screen.areas) >= before:
            return


def _ui_scale():
    """Blender pixel scale (DPI and the Interface UI Scale preference)."""
    try:
        system = bpy.context.preferences.system
        dpi = float(getattr(system, "dpi", 72) or 72)
        ui = float(getattr(system, "ui_scale", 1.0) or 1.0)
        return max(1.0, (dpi / 72.0) * ui)
    except (AttributeError, TypeError, ValueError):
        return 1.0


def _toolbar_target_px():
    """Pixel width of the tool column: two buttons plus panel padding."""
    return int(round(78 * _ui_scale()))


def _is_toolbar_area(area):
    """The narrow, tall column left of the canvas that holds the tools."""
    if area is None or area.type != "PROPERTIES":
        return False
    height = int(getattr(area, "height", 0) or 0)
    width = int(getattr(area, "width", 0) or 0)
    return 0 < width <= int(150 * _ui_scale()) and height > width * 3


def _tool_button(layout, context, idname):
    """20px glyph. The tile fills only while hovered or while the tool is active."""
    active = _active_tool(context)
    filled = idname == active
    custom = _tool_icon_value(idname)
    kwargs = {"text": "", "depress": filled, "emboss": filled}
    if custom:
        kwargs["icon_value"] = custom
    else:
        kwargs["icon"] = _tool_icon(idname)
    layout.operator(idname, **kwargs)


def _group_divider(layout):
    """Thin line between tool groups."""
    try:
        layout.separator(factor=1.0, type="LINE")
    except (TypeError, ValueError):
        layout.separator(factor=0.6)


def _draw_tool_bar(layout, context):
    """SketchUp's Large Tool Set: two columns down the left of the canvas."""
    column = layout.column(align=False)
    group = []
    for item in (*_LARGE_TOOL_SET, None):
        if item is not None:
            group.append(item)
            continue
        for start in range(0, len(group), 2):
            row = column.row(align=True)
            row.alignment = "CENTER"
            row.scale_x = _ICON_SCALE
            row.scale_y = _ICON_SCALE
            for idname, _label in group[start:start + 2]:
                _tool_button(row, context, idname)
        _group_divider(column)
        group = []


class OFORM_PT_tool_bar(Panel):
    """The tool column on the left."""

    bl_idname = "OFORM_PT_tool_bar"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_context = "scene"
    bl_label = "Tools"
    bl_order = -20
    bl_options = {"HIDE_HEADER"}

    @classmethod
    def poll(cls, context):
        return _is_toolbar_area(context.area)

    def draw(self, context):
        _draw_tool_bar(self.layout, context)


_NAV_PANELS = (OFORM_PT_tool_bar,)


class OFORM_OT_preferences_hint(Operator):
    """ARTO Model settings surface — avoids dumping users into Blender Preferences."""

    bl_idname = "oform.preferences_hint"
    bl_label = "Preferences"
    bl_description = "ARTO Model modelling preferences"
    bl_options = {"REGISTER"}

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        layout.label(text=brand.PRODUCT + " preferences")
        layout.separator()
        layout.label(text="Tools: left column. Entity Info and Tips: top right.")
        layout.label(text="Measurements: status bar.")
        layout.label(text="Shortcuts: Help menu.")

    def execute(self, context):
        context.scene.oform_status = "Ready"
        return {"FINISHED"}


_SHELL_OPS = (
    OFORM_OT_set_units,
    OFORM_OT_preferences_hint,
)

# Editors / UI modules ARTO Model does not ship. Classes are unregistered (removed),
# not poll-disabled or region-hidden.
_UNUSED_SPACE_TYPES = frozenset({
    "DOPESHEET_EDITOR",
    "GRAPH_EDITOR",
    "NLA_EDITOR",
    "SEQUENCE_EDITOR",
    "CLIP_EDITOR",
    "CONSOLE",
    "INFO",
    "TEXT_EDITOR",
    "NODE_EDITOR",
    "IMAGE_EDITOR",
    "OUTLINER",
    "FILE_BROWSER",
    "SPREADSHEET",
})

_UNUSED_BL_UI_MODULES = (
    "bl_ui.anim",
    "bl_ui.properties_animviz",
    "bl_ui.space_dopesheet",
    "bl_ui.space_graph",
    "bl_ui.space_nla",
    "bl_ui.space_sequencer",
    "bl_ui.space_clip",
    "bl_ui.space_console",
    "bl_ui.space_info",
    "bl_ui.space_text",
    "bl_ui.space_time",
    "bl_ui.space_node",
    "bl_ui.space_outliner",
    "bl_ui.space_spreadsheet",
    "bl_ui.space_view3d_sidebar",
    "bl_ui.space_view3d_toolbar",
    "bl_ui.properties_particle",
    "bl_ui.properties_physics_cloth",
    "bl_ui.properties_physics_dynamicpaint",
    "bl_ui.properties_physics_fluid",
    "bl_ui.properties_physics_softbody",
    "bl_ui.properties_physics_rigidbody",
    "bl_ui.properties_physics_rigidbody_constraint",
    "bl_ui.properties_constraint",
    "bl_ui.properties_data_armature",
    "bl_ui.properties_data_bone",
    "bl_ui.properties_data_camera",
    "bl_ui.properties_data_speaker",
    "bl_ui.properties_data_lightprobe",
    "bl_ui.properties_data_volume",
    "bl_ui.properties_data_grease_pencil",
    "bl_ui.properties_material_gpencil",
    "bl_ui.properties_grease_pencil_common",
    "bl_ui.properties_strip",
    "bl_ui.properties_strip_modifier",
)

_REMOVED_UI = []


def _unregister_ui_class(cls):
    if not getattr(cls, "is_registered", False):
        return
    if str(getattr(cls, "bl_idname", "")).startswith("OFORM_"):
        return
    try:
        bpy.utils.unregister_class(cls)
    except RuntimeError:
        return
    _REMOVED_UI.append(cls)


def _remove_unused_ui():
    """Unregister Blender UI that ARTO Model does not use (modeling shell only)."""
    import sys

    for name in _UNUSED_BL_UI_MODULES:
        mod = sys.modules.get(name)
        if mod is None:
            continue
        for cls in reversed(list(getattr(mod, "classes", ()))):
            _unregister_ui_class(cls)

    def walk(base):
        for sub in list(base.__subclasses__()):
            walk(sub)
            space = getattr(sub, "bl_space_type", None)
            region = getattr(sub, "bl_region_type", "")
            idname = str(getattr(sub, "bl_idname", ""))
            if idname.startswith("OFORM_"):
                continue
            if space in _UNUSED_SPACE_TYPES:
                _unregister_ui_class(sub)
                continue
            if space == "PROPERTIES":
                _unregister_ui_class(sub)
                continue
            if space == "VIEW_3D" and region in {"UI", "TOOLS", "TOOL_PROPS", "HUD"}:
                _unregister_ui_class(sub)
                continue
            if space == "VIEW_3D" and region == "HEADER" and "tool_header" in idname.lower():
                _unregister_ui_class(sub)

    for base_name in ("Panel", "Header", "Menu", "UIList"):
        base = getattr(bpy.types, base_name, None)
        if base is not None:
            walk(base)


_VIEW_REGION_OFF = (
    ("show_region_tool_header", False),
    ("show_region_toolbar", False),
    ("show_region_ui", False),
    ("show_region_hud", False),
    ("show_gizmo_navigate", False),
)


def _apply_view_region_flags(space):
    for attr, value in _VIEW_REGION_OFF:
        if hasattr(space, attr):
            try:
                setattr(space, attr, value)
            except (TypeError, AttributeError):
                pass


def _hide_empty_view_regions(context, area):
    """Collapse leftover TOOLS / N-panel strips (the black gap beside the canvas).

    New oform View3D spaces omit those regions in C++, but older screens and
    factory layouts can still carry an empty UI region that draws as a dark gutter
    between the viewport and the Properties tool rail.
    """
    space = area.spaces.active
    _apply_view_region_flags(space)
    window = context.window
    for region in list(area.regions):
        if region.type not in {
            "UI",
            "TOOLS",
            "TOOL_HEADER",
            "HUD",
            "ASSET_SHELF",
            "ASSET_SHELF_HEADER",
        }:
            continue
        # Still occupying layout space despite the flags — force closed once.
        if getattr(region, "width", 0) <= 8:
            continue
        try:
            with context.temp_override(window=window, area=area, region=region):
                bpy.ops.screen.region_toggle(region_type=region.type)
        except (RuntimeError, TypeError, AttributeError):
            pass
        _apply_view_region_flags(space)


def _hide_properties_nav(context, area):
    """Hide an empty Properties navigation bar if a leftover layout still has one."""
    window = context.window
    for region in list(area.regions):
        if region.type != "NAVIGATION_BAR":
            continue
        if getattr(region, "width", 0) <= 8:
            continue
        try:
            with context.temp_override(window=window, area=area, region=region):
                bpy.ops.screen.region_toggle(region_type="NAVIGATION_BAR")
        except (RuntimeError, TypeError, AttributeError):
            pass


def _style_view(context):
    """SketchUp-like work area: solid paper, RGB axes, no ground grid."""
    screen = context.screen
    if screen is None and context.window is not None:
        screen = context.window.screen
    if screen is None:
        return
    screen.show_statusbar = True
    canvas = brand.palette()["canvas"]
    for area in screen.areas:
        if area.type == "PROPERTIES":
            _hide_properties_nav(context, area)
            space = area.spaces.active
            if hasattr(space, "show_region_header"):
                space.show_region_header = False
            continue
        if area.type != "VIEW_3D":
            continue
        space = area.spaces.active
        space.show_region_header = True
        _hide_empty_view_regions(context, area)
        if hasattr(space, "show_gizmo"):
            space.show_gizmo = True
        space.shading.type = "SOLID"
        try:
            space.shading.light = "FLAT"
        except (TypeError, ValueError, AttributeError):
            pass
        try:
            space.shading.color_type = "MATERIAL"
        except (TypeError, ValueError):
            pass
        overlay = space.overlay
        overlay.show_overlays = True
        overlay.show_floor = False
        if hasattr(overlay, "show_ortho_grid"):
            overlay.show_ortho_grid = False
        if hasattr(overlay, "show_floor_grid"):
            overlay.show_floor_grid = False
        overlay.show_axis_x = True
        overlay.show_axis_y = True
        overlay.show_axis_z = True
        for attr in ("show_cursor", "show_object_origins", "show_text", "show_stats"):
            if hasattr(overlay, attr):
                setattr(overlay, attr, False)
        space.region_3d.view_perspective = "PERSP"
        # Theme gradient already paints the paper; keep world unused.
        world = context.scene.world
        if world is not None and hasattr(world, "color"):
            try:
                world.color = tuple(c / 255.0 for c in canvas)
            except (TypeError, ValueError):
                pass


def _startup_scene():
    context = bpy.context
    scene = context.scene
    view_layer = context.view_layer
    active = view_layer.objects.active
    if active is not None and active.mode != "OBJECT":
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except RuntimeError:
            pass
    for name in ("Cube", "Light", "Camera"):
        obj = scene.objects.get(name)
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)
    view_layer.update()
    scene.camera = None

    model = scene.objects.get("Model")
    if model is None or model.type != "MESH":
        mesh = bpy.data.meshes.new("Model")
        model = bpy.data.objects.new("Model", mesh)
        scene.collection.objects.link(model)
    elif model.name not in view_layer.objects:
        try:
            scene.collection.objects.link(model)
        except RuntimeError:
            pass
    for obj in list(view_layer.objects):
        if obj is None:
            continue
        obj.select_set(obj == model)
    view_layer.objects.active = model
    if model.mode != "EDIT":
        bpy.ops.object.mode_set(mode="EDIT")
    context.tool_settings.mesh_select_mode = (True, True, True)

    import units as units_mod

    units_mod.set_unit(scene, scene.get(units_mod.PROP_LENGTH_UNIT, "m") or "m")

    inputs = context.preferences.inputs
    if hasattr(inputs, "view_rotate_method"):
        try:
            inputs.view_rotate_method = "TURNTABLE"
        except (TypeError, ValueError):
            pass

    # Keep the status bar (units, measurements) visible.
    try:
        context.screen.show_statusbar = True
    except Exception:
        pass

    try:
        brand.apply_theme(context)
    except Exception:
        traceback.print_exc()
    if not bpy.app.background:
        _close_extra_areas(context)
        bpy.app.timers.register(_open_nav, first_interval=0.05)
        # Second pass after the window has a real pixel size (avoids a full-width rail).
        bpy.app.timers.register(_open_nav, first_interval=0.35)
    _style_view(context)
    if hasattr(scene, "oform_tool"):
        scene.oform_tool = "oform.tool_select"
        scene.oform_status = (
            "Click to select · Alt+1/2/3 · Esc closes groups"
        )
        scene.oform_measure = ""


def _close_area(context, window, screen, area):
    try:
        region = next((r for r in area.regions if r.type == "WINDOW"), None)
        ov = {"window": window, "screen": screen, "area": area}
        if region is not None:
            ov["region"] = region
        with context.temp_override(**ov):
            bpy.ops.screen.area_close()
        return True
    except (RuntimeError, TypeError, AttributeError):
        return False


def _collapse_to_single_view3d(context, screen, window):
    """One VIEW_3D only — drop PROPERTIES / duplicate 3D panes."""
    for _ in range(16):
        props = [a for a in screen.areas if a.type == "PROPERTIES"]
        if not props:
            break
        if not _close_area(context, window, screen, props[0]):
            props[0].type = "VIEW_3D"
            break
    for _ in range(12):
        views = [a for a in screen.areas if a.type == "VIEW_3D"]
        if len(views) <= 1:
            break
        extra = sorted(views, key=lambda a: (a.width, -a.x))[0]
        if not _close_area(context, window, screen, extra):
            break
    return any(a.type == "VIEW_3D" for a in screen.areas)


def _swap_adjacent_areas(context, window, screen, a, b):
    cursor = (
        int((a.x + a.width + b.x) * 0.5),
        int((min(a.y + a.height, b.y + b.height) + max(a.y, b.y)) * 0.5),
    )
    try:
        with context.temp_override(window=window, screen=screen, area=a):
            result = bpy.ops.screen.area_swap(cursor=cursor)
        return "FINISHED" in result
    except (RuntimeError, TypeError, AttributeError):
        return False


def _peel_toolbar(context, window, screen, view):
    """Put the tool column on the left of the canvas."""
    width = max(int(getattr(view, "width", 0) or getattr(window, "width", 0) or 1600), 600)
    factor = _toolbar_target_px() / float(width)
    if _split_vertical(context, window, screen, view, factor) is None:
        return view
    views = sorted((a for a in screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width)
    if len(views) != 2:
        return views[-1]
    bar, canvas = views
    if bar.x > canvas.x:
        _swap_adjacent_areas(context, window, screen, bar, canvas)
        bar, canvas = sorted((a for a in screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width)
    bar.type = "PROPERTIES"
    space = bar.spaces.active
    if hasattr(space, "show_region_header"):
        # Changing a region needs the window in context; a timer has none.
        with context.temp_override(window=window, area=bar):
            space.show_region_header = False
    _hide_properties_nav(context, bar)
    return canvas


def _split_vertical(context, window, screen, area, factor):
    region = next((r for r in area.regions if r.type == "WINDOW"), None)
    ov = {"window": window, "screen": screen, "area": area}
    if region is not None:
        ov["region"] = region
    before = {a.as_pointer() for a in screen.areas}
    with context.temp_override(**ov):
        result = bpy.ops.screen.area_split(direction="VERTICAL", factor=factor)
    if "FINISHED" not in result:
        return None
    created = [a for a in screen.areas if a.as_pointer() not in before]
    return created[0] if created else None


def _split_shell(context, screen, window):
    """[tool column] beside one view. The side panes float on it (panes.py)."""
    if not _collapse_to_single_view3d(context, screen, window):
        return False
    view = next((a for a in screen.areas if a.type == "VIEW_3D"), None)
    if view is None:
        return False
    view = _peel_toolbar(context, window, screen, view)
    if view is None or view.type != "VIEW_3D":
        return False
    return True


def _shell_needs_rebuild(screen, window):
    _ = window
    views = [a for a in screen.areas if a.type == "VIEW_3D"]
    props = [a for a in screen.areas if a.type == "PROPERTIES"]
    return len(views) != 1 or len(props) != 1 or not _is_toolbar_area(props[0])


def _open_nav():
    """Lay out the window: tool column and view."""
    try:
        context = bpy.context
        window = context.window
        if window is None:
            return 0.2
        screen = window.screen
        if _shell_needs_rebuild(screen, window):
            if not _split_shell(context, screen, window):
                _collapse_to_single_view3d(context, screen, window)
                _split_shell(context, screen, window)
        _use_scene_context(screen)
        _style_view(context)
        for area in screen.areas:
            if _is_toolbar_area(area):
                with context.temp_override(window=window, area=area):
                    area.spaces.active.show_region_header = False
        _remove_unused_ui()
    except Exception:
        traceback.print_exc()
    return None


def _use_scene_context(screen):
    for area in screen.areas:
        if area.type != "PROPERTIES":
            continue
        space = area.spaces.active
        if hasattr(space, "context"):
            try:
                space.context = "SCENE"
            except (TypeError, ValueError):
                pass


def _keep_tool_running():
    """Snapping and clicks only work while a tool runs, so start Select whenever none does."""
    try:
        for window in bpy.context.window_manager.windows:
            if len(window.modal_operators) or window.screen.is_temporary:
                continue
            area = next((item for item in window.screen.areas if item.type == "VIEW_3D"), None)
            if area is None:
                continue
            region = next((item for item in area.regions if item.type == "WINDOW"), None)
            with bpy.context.temp_override(window=window, area=area, region=region):
                bpy.ops.oform.tool_select("INVOKE_DEFAULT")
    except Exception:
        traceback.print_exc()
    return 0.3


@persistent
def _load_post(_dummy):
    try:
        _setup_keymap()
    except Exception:
        traceback.print_exc()
    _disable_foreign_io()
    try:
        _remove_unused_ui()
    except Exception:
        traceback.print_exc()


@persistent
def _load_factory(_dummy):
    try:
        _startup_scene()
    except Exception:
        traceback.print_exc()


def register():
    global _UI
    if _UI:
        return
    import formats

    formats.register()
    for cls in _MENUS:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)
    for cls in _SHELL_OPS:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)
    panes.register()
    mesh_cache.register()
    from bl_operators.wm import WM_MT_splash, WM_MT_splash_about
    from bl_ui.space_properties import PROPERTIES_HT_header
    from bl_ui.space_statusbar import STATUSBAR_HT_header
    from bl_ui.space_topbar import TOPBAR_HT_upper_bar, TOPBAR_MT_editor_menus
    from bl_ui.space_view3d import VIEW3D_HT_header

    _remove_unused_ui()
    for cls in _NAV_PANELS:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)
    _swap(TOPBAR_MT_editor_menus, "draw", _draw_menus)
    _swap(TOPBAR_HT_upper_bar, "draw", _draw_topbar)
    _swap(PROPERTIES_HT_header, "draw", _draw_properties_header)
    _swap(WM_MT_splash, "draw", _draw_splash)
    _swap(WM_MT_splash_about, "draw", _draw_about)
    _swap(VIEW3D_HT_header, "draw", _draw_view3d_header)
    _swap(STATUSBAR_HT_header, "draw", _draw_status)
    if not bpy.app.background and not bpy.app.timers.is_registered(_keep_tool_running):
        bpy.app.timers.register(_keep_tool_running, first_interval=0.3, persistent=True)
    if _load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_load_post)
    if _load_factory not in bpy.app.handlers.load_factory_startup_post:
        bpy.app.handlers.load_factory_startup_post.append(_load_factory)
    _UI = True


def unregister():
    global _UI
    if not _UI:
        return
    handlers = bpy.app.handlers
    if bpy.app.timers.is_registered(_keep_tool_running):
        bpy.app.timers.unregister(_keep_tool_running)
    if _load_post in handlers.load_post:
        handlers.load_post.remove(_load_post)
    if _load_factory in handlers.load_factory_startup_post:
        handlers.load_factory_startup_post.remove(_load_factory)
    _remove_keymap()
    panes.unregister()
    mesh_cache.unregister()
    while _DRAW:
        cls, name, original = _DRAW.pop()
        setattr(cls, name, original)

    for cls in reversed(_NAV_PANELS):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
    for cls in reversed(_SHELL_OPS):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
    # Unused Blender UI stays unregistered — do not re-add animation/physics chrome.
    _REMOVED_UI.clear()
    brand.release_icon()
    _release_tool_icons()
    for cls in reversed(_MENUS):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
    import formats

    formats.unregister()
    _UI = False
