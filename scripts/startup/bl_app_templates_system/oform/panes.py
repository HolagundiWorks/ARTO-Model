# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Side panes as in ARTO Draft: a strip of icons at the top right of the canvas.

A pane opens over the drawing when the pointer is on its icon (or on a click) and closes
when the pointer leaves it. Nothing is docked, so the canvas keeps the whole width.
"""

import bpy
from bpy.props import StringProperty
from bpy.types import Gizmo, GizmoGroup, Operator

# (panel, icon) from top to bottom: SketchUp's tray is on the right, and the tools are on the left.
LEFT = ()
RIGHT = (
    ("OFORM_PT_properties", "PROPERTIES"),
    ("OFORM_PT_bim", "HOME"),
    ("OFORM_PT_takeoff", "FILE_REFRESH"),
    ("OFORM_PT_ask", "QUESTION"),
    ("OFORM_PT_instructor", "INFO"),
)

_SIZE = 30  # One icon's square, at 100% display scale.
_under = ""  # The icon the pointer was last on, so a pane opens once per visit.
_keymaps = []


def _scale():
    return bpy.context.preferences.system.ui_scale


def icons(region):
    """(panel, icon, x, y) with the centre of each icon in region pixels."""
    step = _SIZE * _scale()
    top = region.height - step
    found = []
    for x, strip in ((step * 0.75, LEFT), (region.width - step * 0.75, RIGHT)):
        for row, (panel, icon) in enumerate(strip):
            found.append((panel, icon, x, top - row * step))
    return found


def at(region, x, y):
    half = _SIZE * _scale() / 2
    for panel, _icon, cx, cy in icons(region):
        if abs(x - cx) <= half and abs(y - cy) <= half:
            return panel
    return ""


def pointer(context, event):
    """Open the pane under the pointer. True while the pointer is on a strip icon."""
    global _under
    area, region = context.area, context.region
    if area is None or area.type != "VIEW_3D" or region is None or region.type != "WINDOW":
        return False
    panel = at(region, event.mouse_region_x, event.mouse_region_y)
    if event.type == "MOUSEMOVE":
        entered = panel and panel != _under
        _under = panel
        if entered:
            bpy.ops.wm.call_panel("INVOKE_DEFAULT", name=panel, keep_open=False)
    return bool(panel)


class OFORM_OT_pane_hover(Operator):
    bl_idname = "oform.pane_hover"
    bl_label = "Side Pane Under Pointer"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        pointer(context, event)
        return {"PASS_THROUGH"}


class OFORM_OT_pane_open(Operator):
    bl_idname = "oform.pane_open"
    bl_label = "Open Side Pane"
    bl_description = "Open this pane"
    bl_options = {"INTERNAL"}

    panel: StringProperty()

    def invoke(self, context, _event):
        bpy.ops.wm.call_panel("INVOKE_DEFAULT", name=self.panel, keep_open=False)
        return {"FINISHED"}


class OFORM_GGT_panes(GizmoGroup):
    bl_idname = "OFORM_GGT_panes"
    bl_label = "Side Panes"
    bl_space_type = "VIEW_3D"
    bl_region_type = "WINDOW"
    bl_options = {"PERSISTENT", "SCALE"}

    def setup(self, _context):
        for panel, icon in LEFT + RIGHT:
            gizmo = self.gizmos.new("GIZMO_GT_button_2d")
            gizmo.icon = icon
            gizmo.draw_options = {"BACKDROP", "OUTLINE"}
            gizmo.color = 1.0, 1.0, 1.0
            gizmo.alpha = 0.9
            gizmo.color_highlight = 0.82, 0.89, 1.0
            gizmo.alpha_highlight = 1.0
            gizmo.scale_basis = _SIZE * 0.45
            gizmo.target_set_operator("oform.pane_open").panel = panel

    def draw_prepare(self, context):
        for gizmo, (_panel, _icon, x, y) in zip(self.gizmos, icons(context.region)):
            gizmo.matrix_basis[0][3] = x
            gizmo.matrix_basis[1][3] = y


_CLASSES = (OFORM_OT_pane_hover, OFORM_OT_pane_open, OFORM_GGT_panes)


def register():
    for cls in _CLASSES:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)
    config = bpy.context.window_manager.keyconfigs.addon
    if config is not None and not _keymaps:
        keymap = config.keymaps.new(name="3D View", space_type="VIEW_3D")
        _keymaps.append((keymap, keymap.keymap_items.new("oform.pane_hover", "MOUSEMOVE", "ANY", any=True)))


def unregister():
    for keymap, item in _keymaps:
        keymap.keymap_items.remove(item)
    _keymaps.clear()
    for cls in reversed(_CLASSES):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
