# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Commands on edges and faces: intersect, weld into curves, make faces and erase stray lines."""

import bmesh
from mathutils import Vector
import bpy
from mathutils.bvhtree import BVHTree

CURVE = "oform_curve"
_KEEP = "oform_keep"


def _guide(bm):
    layer = bm.edges.layers.int.get("oform_guide")
    return lambda edge: layer is not None and bool(edge[layer])


def erase_stray(bm):
    """Delete every line that bounds no face, and every loose point. Guides stay."""
    guide = _guide(bm)
    stray = [edge for edge in bm.edges if not edge.link_faces and not guide(edge)]
    if stray:
        bmesh.ops.delete(bm, geom=stray, context="EDGES")
    points = [vert for vert in bm.verts if not vert.link_edges]
    if points:
        bmesh.ops.delete(bm, geom=points, context="VERTS")
    return len(stray)


def weld(bm):
    """Make the selected lines one curve: a click on any of them selects all. Returns how many."""
    # Adding a layer moves the mesh data, so it comes before anything is held.
    if bm.edges.layers.int.get(CURVE) is None:
        bm.edges.layers.int.new(CURVE)
    edges = [edge for edge in bm.edges if edge.select]
    if len(edges) < 2:
        return 0
    bmesh.ops.remove_doubles(bm, verts=list({vert for edge in edges for vert in edge.verts}), dist=1e-4)
    edges = [edge for edge in bm.edges if edge.select]
    layer = bm.edges.layers.int.get(CURVE)
    number = 1 + max((edge[layer] for edge in bm.edges), default=0)
    for edge in edges:
        edge[layer] = number
    return len(edges)


def mark_curve(bm, points, closed=False, tol=1e-4):
    """Weld the lines just drawn along these points into one curve, as SketchUp does with arcs and circles."""
    points = [Vector(point) for point in points]
    if closed and points:
        points.append(points[0])
    # Adding a layer moves the mesh data, so it comes before anything is held.
    if bm.edges.layers.int.get(CURVE) is None:
        bm.edges.layers.int.new(CURVE)
    layer = bm.edges.layers.int.get(CURVE)

    def on(co, a, b):
        along = b - a
        if along.length_squared < 1e-12:
            return False
        fac = max(0.0, min(1.0, (co - a).dot(along) / along.length_squared))
        return (a + along * fac - co).length <= tol

    drawn = [edge for edge in bm.edges
             if any(on(edge.verts[0].co, a, b) and on(edge.verts[1].co, a, b) for a, b in zip(points, points[1:]))]
    if len(drawn) > 1:
        number = 1 + max((edge[layer] for edge in bm.edges), default=0)
        for edge in drawn:
            edge[layer] = number


def explode_curve(bm):
    layer = bm.edges.layers.int.get(CURVE)
    if layer is None:
        return 0
    edges = [edge for edge in bm.edges if edge.select and edge[layer]]
    for edge in edges:
        edge[layer] = 0
    return len(edges)


def curve_of(bm, edge):
    """The edges welded with this one, itself included."""
    layer = bm.edges.layers.int.get(CURVE)
    if layer is None or not edge[layer]:
        return [edge]
    # Only the joined run: a copy made by Move or Push/Pull carries the same number but is its own curve.
    number = edge[layer]
    found, queue = {edge}, [edge]
    for current in queue:
        for vert in current.verts:
            for other in vert.link_edges:
                if other not in found and other[layer] == number:
                    found.add(other)
                    queue.append(other)
    return queue


def make_faces(bm):
    """Fill the closed flat loops of the selected lines, or of all lines when none are selected."""
    open_edges = [edge for edge in bm.edges if len(edge.link_faces) < 2 and not _guide(bm)(edge)]
    edges = [edge for edge in open_edges if edge.select] or [edge for edge in open_edges if not edge.link_faces]
    if len(edges) < 3:
        return 0
    faces = bmesh.ops.edgenet_fill(bm, edges=edges)["faces"]
    bm.normal_update()
    # A face must be flat.
    bent = [face for face in faces
            if any(abs((vert.co - face.verts[0].co).dot(face.normal)) > 1e-3 for vert in face.verts)]
    if bent:
        bmesh.ops.delete(bm, geom=bent, context="FACES_ONLY")
    return len(faces) - len(bent)


def _flat(edge):
    """Between two faces that lie in one plane and have the same material."""
    if len(edge.link_faces) != 2:
        return False
    first, second = edge.link_faces
    return first.normal.dot(second.normal) > 0.9999 and first.material_index == second.material_index


def merge_faces(bm):
    """Turn flat runs of triangles back into single faces, among the selected faces or in everything.

    Where a single face cannot be made, around an opening, the lines left over are hidden, so it still
    looks and behaves as one. Returns how many lines went.
    """
    bm.normal_update()
    chosen = {face for face in bm.faces if face.select}
    if len(chosen) < 2:
        chosen = set(bm.faces)

    def inner():
        return [edge for edge in bm.edges
                if not edge.hide and _flat(edge) and all(face in chosen for face in edge.link_faces)]

    edges = inner()
    if not edges:
        return 0
    before = len(edges)
    made = bmesh.ops.dissolve_limit(
        bm, angle_limit=0.01, use_dissolve_boundaries=False, delimit={"MATERIAL"},
        edges=edges, verts=list({vert for edge in edges for vert in edge.verts}),
    )
    chosen = {face for face in chosen if face.is_valid} | {face for face in made["region"] if face.is_valid}
    bm.normal_update()
    for edge in inner():
        edge.hide = True
        edge.smooth = True
    return before


def intersect(context, obj, other=None):
    """Add lines where faces cross, as SketchUp's Intersect Faces.

    The selected faces are cut against the rest, or every face against every other when none are selected.
    With a group, the model is cut where the group passes through it; the group is left as it is.
    Returns how many edges were added.
    """
    bm = bmesh.from_edit_mesh(obj.data)
    before = len(bm.edges)
    if other is not None:
        # The cutter's faces are added for the cut and taken out again. The operator does not keep
        # marks on the faces it splits, so the model's own faces are told apart by where they lie.
        keep = bm.edges.layers.int.get(_KEEP) or bm.edges.layers.int.new(_KEEP)
        for edge in bm.edges:
            edge[keep] = int(not edge.link_faces)
        bm.normal_update()
        original = BVHTree.FromBMesh(bm)
        for face in bm.faces:
            face.select = False
        for edge in bm.edges:
            edge.select = False
        for vert in bm.verts:
            vert.select = False
        matrix = obj.matrix_world.inverted() @ other.matrix_world
        source = bmesh.new()
        source.from_mesh(other.data)
        copies = [bm.verts.new(matrix @ vert.co) for vert in source.verts]
        source.verts.index_update()
        for face in source.faces:
            bm.faces.new([copies[vert.index] for vert in face.verts]).select_set(True)
        source.free()
        mode = "SELECT_UNSELECT"
    else:
        chosen = sum(face.select for face in bm.faces)
        if chosen in (0, len(bm.faces)):
            for face in bm.faces:
                face.select_set(True)
            mode = "SELECT"
        else:
            mode = "SELECT_UNSELECT"
    bm.normal_update()
    bmesh.from_edit_mesh(obj.data).normal_update()
    bmesh.update_edit_mesh(obj.data)
    try:
        bpy.ops.mesh.intersect(mode=mode, separate_mode="NONE", solver="FLOAT")
    finally:
        bm = bmesh.from_edit_mesh(obj.data)
        if other is not None:
            bm.normal_update()

            def added(face):
                _at, normal, _index, distance = original.find_nearest(face.calc_center_median())
                return distance is None or distance > 1e-4 or abs(normal.dot(face.normal)) < 0.999

            keep = bm.edges.layers.int.get(_KEEP)
            bmesh.ops.delete(bm, geom=[face for face in bm.faces if added(face)], context="FACES_ONLY")
            stray = [edge for edge in bm.edges if not edge.link_faces and not edge[keep] and not _guide(bm)(edge)]
            bmesh.ops.delete(bm, geom=stray, context="EDGES")
            bmesh.ops.delete(bm, geom=[vert for vert in bm.verts if not vert.link_edges], context="VERTS")
        bm.normal_update()
        bmesh.from_edit_mesh(obj.data).normal_update()
        bmesh.update_edit_mesh(obj.data)
    return len(bm.edges) - before
