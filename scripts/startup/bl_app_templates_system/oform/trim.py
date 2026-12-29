# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Trim groups that run into one another, in the order a building is made: a column is kept whole, a beam is cut
back to it, a floor or roof slab to both, and a wall to all three."""

from __future__ import annotations

import bpy
from bpy.types import Operator

import groups
import scene_tools
import solid_push


def rank(obj):
    """Where an element stands in the order: the lower number is kept whole."""
    name = obj.name.lower()
    tag = str(obj.get(scene_tools.PROP_TAG, "")).lower()
    for number, words in enumerate((("column",), ("beam",), ("floor", "roof", "slab"), ("wall", "parapet"))):
        if any(name.startswith(word) for word in words):
            return number
    return {"floors": 2, "roof": 2, "walls": 3}.get(tag, 4)


def trim_all(context, objects, keep=None):
    """Trim each of the objects back to those that come before it. Returns how many cuts were made.

    Of two with the same rank, ``keep`` stays whole, else the earlier one in the list.
    """
    # Doors and windows stand in their openings and are never cut.
    found = [obj for obj in objects
             if obj.type == "MESH" and str(obj.get(scene_tools.PROP_TAG, "")) != "Doors and Windows"]
    order = sorted(found, key=lambda obj: (rank(obj), obj is not keep))
    context.view_layer.update()
    cuts = 0
    # A second round takes a cut that could only be worked out after its neighbours were made.
    for _round in range(3):
        made = 0
        for number, obj in enumerate(order):
            for stronger in order[:number]:
                if solid_push.trim(obj.data, obj.matrix_world, stronger.data, stronger.matrix_world):
                    made += 1
        cuts += made
        if not made:
            break
    return cuts


class OFORM_OT_trim_overlaps(Operator):
    bl_idname = "oform.trim_overlaps"
    bl_label = "Trim Overlaps"
    bl_description = ("Cut back groups where they run into one another: columns stay whole, then beams, slabs and walls. "
                      "Trims the selected groups, or all of them when fewer than two are selected")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        chosen = groups.get_entities(context)
        if len(chosen) < 2:
            chosen = [obj for obj in context.scene.objects
                      if groups.is_container(obj) and obj.visible_get() and obj is not context.edit_object]
        # Between two of a kind, the one picked first is the one kept.
        cuts = trim_all(context, chosen, keep=chosen[0] if chosen else None)
        message = ("Trimmed {} overlap{}".format(cuts, "" if cuts == 1 else "s") if cuts
                   else "Nothing to trim among {} groups".format(len(chosen)))
        context.scene.oform_status = message
        self.report({"INFO"}, message)
        return {"FINISHED"}


def register():
    if not getattr(OFORM_OT_trim_overlaps, "is_registered", False):
        bpy.utils.register_class(OFORM_OT_trim_overlaps)


def unregister():
    if getattr(OFORM_OT_trim_overlaps, "is_registered", False):
        bpy.utils.unregister_class(OFORM_OT_trim_overlaps)
