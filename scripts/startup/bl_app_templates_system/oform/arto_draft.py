# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Raise the building ARTO Draft describes in its ``-Model.json`` file, and raise it again after the plans change.

Each floor becomes groups for its walls, doors, windows, columns, beams and floor slab, with a roof over the top
floor, all tagged. A sync replaces only the groups made this way; what was modelled by hand stays.
"""

from __future__ import annotations

import json
import os

import bmesh
import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from mathutils import Vector

import groups
import materials
import scene_tools
import solids
import trim

PROP_SYNC = "oform_draft"
SYNC_PATH = "oform_draft_path"
# Sizes of the frames, leaf and pane stood in each opening, in metres.
FRAME, FRAME_DEEP, LEAF, PANE = 0.05, 0.1, 0.035, 0.008


def _mesh(name, points, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _prism(ring, bottom, top, points, faces):
    """Add an upright solid standing on a ring of points."""
    base, count = len(points), len(ring)
    points += [(x, y, bottom) for x, y in ring] + [(x, y, top) for x, y in ring]
    faces.append([base + i for i in range(count)])
    faces.append([base + count + i for i in range(count)])
    faces += [[base + i, base + (i + 1) % count, base + count + (i + 1) % count, base + count + i] for i in range(count)]


def _wall(wall, floor):
    """One wall as a closed solid: its stretches share their mitred ends, so there is nothing inside it."""
    points, faces, index = [], [], {}
    top = floor + wall["height"]

    def at(point, z):
        key = (round(point[0], 4), round(point[1], 4), z)
        if key not in index:
            index[key] = len(points)
            points.append((point[0], point[1], z))
        return index[key]

    stretches = wall["stretches"]
    for number, (a, b, c, d) in enumerate(stretches):
        low = [at(p, floor) for p in (a, b, c, d)]
        high = [at(p, top) for p in (a, b, c, d)]
        faces += [low, high, [low[0], low[1], high[1], high[0]], [low[2], low[3], high[3], high[2]]]
        if not wall["closed"]:
            if number == 0:
                faces.append([low[3], low[0], high[0], high[3]])
            if number == len(stretches) - 1:
                faces.append([low[1], low[2], high[2], high[1]])
    return _mesh("Wall", points, faces)


def _link(context, name, mesh, material, tag, source):
    obj = bpy.data.objects.new(name, mesh)
    context.scene.collection.objects.link(obj)
    groups._tag(obj, groups.KIND_GROUP)
    obj[PROP_SYNC] = source
    obj[scene_tools.PROP_TAG] = tag
    scene_tools.add_tag(context.scene, tag)
    mesh.materials.clear()
    mesh.materials.append(material)
    return obj


def _material(name):
    color, alpha = materials.stored(name)
    found = bpy.data.materials.get(name)
    if found is None:
        found = bpy.data.materials.new(name)
        found.diffuse_color = (*color, alpha)
    return found


def _combine(context, target, other, operation):
    """Union or cut two objects and drop the second. False leaves both as they were."""
    context.view_layer.update()
    ok, _message = solids.boolean_objects(context, target, other, operation)
    if ok:
        mesh = other.data
        bpy.data.objects.remove(other, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)
    return ok


def _outlines(obj, height):
    """The outer outlines of the flat faces a solid has at a height: where its slab goes."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    flat = {face for face in bm.faces if all(abs(vert.co.z - height) < 1e-3 for vert in face.verts)}
    border = [edge for edge in bm.edges if sum(face in flat for face in edge.link_faces) == 1
              and all(abs(vert.co.z - height) < 1e-3 for vert in edge.verts)]
    loops, left = [], set(border)
    while left:
        edge = left.pop()
        loop = [edge.verts[0], edge.verts[1]]
        while loop[-1] != loop[0]:
            following = next((item for item in loop[-1].link_edges if item in left), None)
            if following is None:
                break
            left.discard(following)
            loop.append(following.other_vert(loop[-1]))
        if loop[-1] == loop[0] and len(loop) > 3:
            loops.append([(vert.co.x, vert.co.y) for vert in loop[:-1]])
    bm.free()

    def area(ring):
        return abs(sum(ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1] for i in range(len(ring)))) / 2

    def holds(ring, point):
        x, y = point
        inside = False
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
                inside = not inside
        return inside

    loops.sort(key=area, reverse=True)
    outer = []
    for loop in loops:
        if not any(holds(other, loop[0]) for other in outer):
            outer.append(loop)
    return outer


def _hide_seams(mesh):
    """Hide the lines a cut or union leaves across a flat face, as the model hides its own."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    for edge in bm.edges:
        if len(edge.link_faces) == 2 and edge.link_faces[0].normal.dot(edge.link_faces[1].normal) > 0.99999:
            edge.hide = True
    bm.to_mesh(mesh)
    bm.free()


def _box(points, faces, centre, along, width, deep, bottom, top):
    across = Vector((-along.y, along.x))
    ring = [centre + along * (sx * width / 2) + across * (sy * deep / 2)
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    _prism([(p.x, p.y) for p in ring], bottom, top, points, faces)


def _fitting(context, opening, floor, source):
    """The frame of a door or window, with its leaf or pane."""
    centre = Vector(opening["at"])
    along = Vector(opening["along"]).normalized()
    width, sill, height = opening["width"], floor + opening["sill"], opening["height"]
    top = sill + height
    deep = min(FRAME_DEEP, opening["thickness"])
    window = opening["window"]
    points, faces = [], []
    for side in (-1, 1):
        _box(points, faces, centre + along * (side * (width - FRAME) / 2), along, FRAME, deep, sill, top)
    _box(points, faces, centre, along, width - 2 * FRAME, deep, top - FRAME, top)
    if window:
        _box(points, faces, centre, along, width - 2 * FRAME, deep, sill, sill + FRAME)
    frame_faces = len(faces)
    _box(points, faces, centre, along, width - 2 * FRAME, PANE if window else LEAF,
         sill + (FRAME if window else 0.0), top - FRAME)
    name = opening["number"] or ("Window" if window else "Door")
    mesh = _mesh(name, points, faces)
    obj = _link(context, name, mesh, _material("Teak wood"), "Doors and Windows", source)
    if window:
        mesh.materials.append(_material("Glass"))
        for polygon in mesh.polygons[frame_faces:]:
            polygon.material_index = 1
    return obj


def _level(context, level, roof, slab, source):
    name = level["name"] or "Ground"
    floor = level["elevation"]
    failed = []
    walls = None
    for number, wall in enumerate(level["walls"]):
        if wall["low"]:
            _link(context, "Parapet {} {}".format(name, number + 1), _wall(wall, floor), _material("Plaster"), "Walls", source)
            continue
        made = _link(context, "Walls " + name, _wall(wall, floor), _material("Plaster"), "Walls", source)
        if walls is None:
            walls = made
        elif not _combine(context, walls, made, "UNION"):
            made.name = "Wall {} {}".format(name, number + 1)
            failed.append("a wall on " + name + " is kept separate")

    if walls is not None:
        for height, label, tag, base in (
            (floor, "Floor " + name, "Floors", floor - slab),
            (floor + level["height"], "Roof", "Roof", floor + level["height"]),
        ):
            if label == "Roof" and not roof:
                continue
            points, faces = [], []
            for ring in _outlines(walls, height):
                _prism(ring, base, base + slab, points, faces)
            if faces:
                _link(context, label, _mesh(label, points, faces), _material("Concrete"), tag, source)

        points, faces = [], []
        for opening in level["openings"]:
            along = Vector(opening["along"]).normalized()
            bottom = floor + opening["sill"]
            _box(points, faces, Vector(opening["at"]), along, opening["width"], opening["thickness"] + 0.02,
                 bottom - (0.01 if opening["sill"] <= 0 else 0.0), bottom + opening["height"])
        if faces:
            cutter = _link(context, "Openings", _mesh("Openings", points, faces), _material("Plaster"), "Walls", source)
            if not _combine(context, walls, cutter, "DIFFERENCE"):
                bpy.data.objects.remove(cutter, do_unlink=True)
                failed.append("the openings on " + name + " could not be cut")

    if walls is not None:
        _hide_seams(walls.data)

    for opening in level["openings"]:
        _fitting(context, opening, floor, source)

    # Each column and beam is a group of its own, so that each can be trimmed and moved.
    count = {True: 0, False: 0}
    for member in level["members"]:
        ring = member["ring"]
        if len(ring) < 3:
            continue
        ring = ring[:-1] if ring[0] == ring[-1] else ring
        column = member["column"]
        count[column] += 1
        label = "{} {} {}".format("Column" if column else "Beam", name, count[column])
        points, faces = [], []
        # A column carries on through the slab over it, which is cut round it.
        _prism(ring, floor + member["bottom"], floor + member["top"] + (slab if column else 0.0), points, faces)
        _link(context, label, _mesh(label, points, faces), _material("Concrete"), "Structure", source)
    return failed


def build(context, path):
    """Raise, or raise again, the building in a file. Returns whether it worked and what to say."""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if data.get("format") != "arto-model" or data.get("version") != 1:
            return False, "Not a building file from ARTO Draft"
        levels = [level for level in data["levels"] if level["walls"] or level["members"]]
    except (OSError, ValueError, KeyError, AttributeError) as error:
        return False, "Could not read the file: {}".format(error)

    # Stand outside any group, in object mode, while the building is remade.
    context.scene[groups.STACK_PROP] = []
    root = groups.ensure_root(context)
    groups.set_context(context, root)
    groups.set_entity(context, None)
    bpy.ops.object.mode_set(mode="OBJECT")

    source = os.path.abspath(path)
    kept = {}
    for obj in [obj for obj in context.scene.objects if obj.get(PROP_SYNC)]:
        mesh = obj.data
        # A group repainted by hand keeps its paint.
        if len(mesh.materials) == 1 and mesh.materials[0] is not None:
            kept[obj.name] = mesh.materials[0]
        bpy.data.objects.remove(obj, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)

    failed = []
    try:
        for number, level in enumerate(levels):
            failed += _level(context, level, number == len(levels) - 1, data["slab"], source)
        trim.trim_all(context, [obj for obj in context.scene.objects if obj.get(PROP_SYNC)])
    except (KeyError, TypeError, ValueError) as error:
        failed.append("the file is incomplete ({})".format(error))
    for obj in context.scene.objects:
        if obj.get(PROP_SYNC) and obj.name in kept and len(obj.data.materials) == 1:
            obj.data.materials[0] = kept[obj.name]

    context.scene[SYNC_PATH] = source
    scene_tools.apply_visibility(context)
    groups.set_context(context, root)
    made = sum(1 for obj in context.scene.objects if obj.get(PROP_SYNC))
    message = "{}: {} groups on {} floor{}".format(data.get("name", "Building"), made, len(levels), "" if len(levels) == 1 else "s")
    if failed:
        message += " — " + "; ".join(failed)
    return True, message


class OFORM_OT_draft_import(Operator):
    bl_idname = "oform.draft_import"
    bl_label = "ARTO Draft Building"
    bl_description = "Raise the building from the -Model.json file ARTO Draft writes beside a saved plan"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*-Model.json", options={"HIDDEN"})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        ok, message = build(context, bpy.path.abspath(self.filepath))
        context.scene.oform_status = message
        self.report({"INFO"} if ok else {"ERROR"}, message)
        if ok and not bpy.app.background:
            bpy.ops.oform.view(mode="EXTENTS")
        return {"FINISHED"} if ok else {"CANCELLED"}


class OFORM_OT_draft_sync(Operator):
    bl_idname = "oform.draft_sync"
    bl_label = "Sync with ARTO Draft"
    bl_description = "Raise the building again from the plans as they were last saved"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        path = context.scene.get(SYNC_PATH, "")
        if not path or not os.path.isfile(path):
            message = "Import an ARTO Draft building first" if not path else "The building file has moved: import it again"
            context.scene.oform_status = message
            self.report({"WARNING"}, message)
            return {"CANCELLED"}
        ok, message = build(context, path)
        context.scene.oform_status = message
        self.report({"INFO"} if ok else {"ERROR"}, message)
        return {"FINISHED"} if ok else {"CANCELLED"}


_CLASSES = (OFORM_OT_draft_import, OFORM_OT_draft_sync)


def register():
    for cls in _CLASSES:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
