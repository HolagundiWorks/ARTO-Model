# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""SketchUp-style Tags, saved views and Walk Through.

A tag is a name on a group or component; hiding the tag hides them. A saved view is a camera object that keeps
the viewport and the hidden tags, so it also travels to a renderer in the FBX file.
"""

from __future__ import annotations

import json

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from mathutils import Quaternion, Vector

import groups
import poweruser

PROP_TAG = "oform_tag"
PROP_VIEW = "oform_view"
TAGS_PROP = "oform_tags"
HIDDEN_PROP = "oform_hidden_tags"
DEFAULT_TAGS = ("Walls", "Doors and Windows", "Furniture", "Floors", "Roof", "Structure")
EYE_HEIGHT = 1.6  # metres


def _names(scene, prop, default=()):
    value = scene.get(prop)
    if value is None:
        return list(default)
    return [name for name in str(value).split("\n") if name]


def tags(scene):
    return _names(scene, TAGS_PROP, DEFAULT_TAGS)


def hidden_tags(scene):
    return set(_names(scene, HIDDEN_PROP))


def apply_visibility(context):
    """Show and hide groups to match their tags."""
    hidden = hidden_tags(context.scene)
    for obj in context.scene.objects:
        if obj.type == "MESH" and groups.is_container(obj):
            hide = obj.get(PROP_TAG, "") in hidden
            if obj.hide_viewport != hide:
                obj.hide_viewport = hide
    context.view_layer.update()
    # Nothing that cannot be seen stays selected.
    chosen = groups.get_entities(context)
    groups.set_entities(context, [obj for obj in chosen if not obj.hide_viewport])


def add_tag(scene, name):
    names = tags(scene)
    if name not in names:
        names.append(name)
    scene[TAGS_PROP] = "\n".join(names)


def views(scene):
    """The saved views, in the order they were made."""
    found = [obj for obj in scene.objects if obj.type == "CAMERA" and PROP_VIEW in obj]
    return sorted(found, key=lambda obj: json.loads(obj[PROP_VIEW]).get("order", 0))


def _view_space(context):
    """The 3D view's space and region data."""
    area = context.area if context.area is not None and context.area.type == "VIEW_3D" else None
    if area is None:
        window = context.window or context.window_manager.windows[0]
        area = next((item for item in window.screen.areas if item.type == "VIEW_3D"), None)
    if area is None:
        return None, None, None
    space = area.spaces.active
    return area, space, space.region_3d


class OFORM_OT_tag_new(Operator):
    bl_idname = "oform.tag_new"
    bl_label = "New Tag"
    bl_description = "Add a tag, and give it to the selected groups"
    bl_options = {"UNDO"}

    name: StringProperty(name="Name", default="")

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        name = " ".join(self.name.split())
        if not name:
            self.report({"WARNING"}, "Type a name for the tag")
            return {"CANCELLED"}
        add_tag(context.scene, name)
        for obj in groups.get_entities(context):
            obj[PROP_TAG] = name
        apply_visibility(context)
        return {"FINISHED"}


class OFORM_OT_tag_set(Operator):
    bl_idname = "oform.tag_set"
    bl_label = "Tag Selection"
    bl_description = "Give the selected groups and components this tag"
    bl_options = {"UNDO"}

    name: StringProperty()

    def execute(self, context):
        chosen = groups.get_entities(context)
        if not chosen:
            context.scene.oform_status = "Select a group or component to tag"
            self.report({"WARNING"}, "Select a group or component to tag")
            return {"CANCELLED"}
        if self.name:
            add_tag(context.scene, self.name)
        for obj in chosen:
            obj[PROP_TAG] = self.name
        context.scene.oform_status = "Tagged {}: {}".format(len(chosen), self.name or "none")
        apply_visibility(context)
        return {"FINISHED"}


class OFORM_OT_tag_toggle(Operator):
    bl_idname = "oform.tag_toggle"
    bl_label = "Show or Hide Tag"
    bl_options = {"UNDO"}

    name: StringProperty()

    def execute(self, context):
        hidden = hidden_tags(context.scene)
        hidden ^= {self.name}
        context.scene[HIDDEN_PROP] = "\n".join(sorted(hidden))
        apply_visibility(context)
        context.scene.oform_status = "{} {}".format(self.name, "hidden" if self.name in hidden else "shown")
        return {"FINISHED"}


class OFORM_OT_view_save(Operator):
    bl_idname = "oform.view_save"
    bl_label = "Save View"
    bl_description = "Keep this view, with the tags that are hidden, to return to it"
    bl_options = {"UNDO"}

    def execute(self, context):
        _area, space, rv3d = _view_space(context)
        if rv3d is None:
            return {"CANCELLED"}
        saved = views(context.scene)
        order = 1 + max((json.loads(obj[PROP_VIEW]).get("order", 0) for obj in saved), default=0)
        name = "View {}".format(order)
        camera = bpy.data.cameras.new(name)
        # The same framing as the viewport, which sees 72 mm of sensor at its lens.
        camera.sensor_width = 72.0
        camera.lens = space.lens
        if rv3d.view_perspective == "ORTHO":
            camera.type = "ORTHO"
            camera.ortho_scale = rv3d.view_distance * 72.0 / space.lens
        obj = bpy.data.objects.new(name, camera)
        context.scene.collection.objects.link(obj)
        rotation = rv3d.view_rotation.copy()
        location = rv3d.view_location.copy()
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = rotation
        obj.location = location + rotation @ Vector((0.0, 0.0, rv3d.view_distance))
        obj.hide_viewport = True
        obj[PROP_VIEW] = json.dumps({
            "order": order,
            "location": list(location),
            "rotation": list(rotation),
            "distance": rv3d.view_distance,
            "perspective": "ORTHO" if rv3d.view_perspective == "ORTHO" else "PERSP",
            "hidden": sorted(hidden_tags(context.scene)),
        })
        context.scene.oform_status = "Saved " + obj.name
        return {"FINISHED"}


class OFORM_OT_view_go(Operator):
    bl_idname = "oform.view_go"
    bl_label = "Go to View"

    name: StringProperty()

    def execute(self, context):
        obj = context.scene.objects.get(self.name)
        area, _space, rv3d = _view_space(context)
        if obj is None or PROP_VIEW not in obj or rv3d is None:
            return {"CANCELLED"}
        state = json.loads(obj[PROP_VIEW])
        poweruser.push_view(context)
        rv3d.view_perspective = state["perspective"]
        rv3d.view_rotation = Quaternion(state["rotation"])
        rv3d.view_location = Vector(state["location"])
        rv3d.view_distance = state["distance"]
        context.scene[HIDDEN_PROP] = "\n".join(state["hidden"])
        apply_visibility(context)
        area.tag_redraw()
        context.scene.oform_status = self.name
        return {"FINISHED"}


class OFORM_OT_view_delete(Operator):
    bl_idname = "oform.view_delete"
    bl_label = "Delete View"
    bl_options = {"UNDO"}

    name: StringProperty()

    def execute(self, context):
        obj = context.scene.objects.get(self.name)
        if obj is None or PROP_VIEW not in obj:
            return {"CANCELLED"}
        camera = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if not camera.users:
            bpy.data.cameras.remove(camera)
        context.scene.oform_status = "Deleted " + self.name
        return {"FINISHED"}


class OFORM_OT_tool_walk(Operator):
    bl_idname = "oform.tool_walk"
    bl_label = "Walk Through"
    bl_description = "Walk at eye height: W A S D to move, mouse to look, Q and E down and up, click to stay"

    def invoke(self, context, _event):
        area, _space, rv3d = _view_space(context)
        if rv3d is None:
            return {"CANCELLED"}
        region = next(item for item in area.regions if item.type == "WINDOW")
        with context.temp_override(area=area, region=region):
            poweruser.push_view(context)
            eye = rv3d.view_matrix.inverted().translation
            ahead = rv3d.view_rotation @ Vector((0.0, 0.0, -1.0))
            ahead.z = 0.0
            if ahead.length < 1e-6:
                ahead = Vector((0.0, 1.0, 0.0))
            ahead.normalize()
            eye.z = EYE_HEIGHT
            rv3d.view_perspective = "PERSP"
            rv3d.view_rotation = ahead.to_track_quat("-Z", "Y")
            rv3d.view_distance = 5.0
            rv3d.view_location = eye + ahead * 5.0
            context.scene.oform_status = "Walk: W A S D, mouse to look, Q/E down/up, click to stay, Esc to go back"
            bpy.ops.view3d.walk("INVOKE_DEFAULT")
        return {"FINISHED"}


_CLASSES = (
    OFORM_OT_tag_new,
    OFORM_OT_tag_set,
    OFORM_OT_tag_toggle,
    OFORM_OT_view_save,
    OFORM_OT_view_go,
    OFORM_OT_view_delete,
    OFORM_OT_tool_walk,
)


def register():
    for cls in _CLASSES:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
