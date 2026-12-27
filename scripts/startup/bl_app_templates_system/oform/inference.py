# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""SketchUp-style inference: working planes, snaps, locks, and guide cues.

Pipeline: ray → plane hit → geometric candidates (screen-space priority) →
axis / parallel locks → Snap with guide segments for the preview renderer.
"""

from __future__ import annotations

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_line_line
from bpy_extras import view3d_utils

import geom
import mesh_cache

VERTEX_PX = 16.0
EDGE_PX = 14.0
ALIGN_PX = 10.0


class WorkingPlane:
    """Active drawing plane: point + normal (model / local space)."""

    __slots__ = ("origin", "normal", "source")

    def __init__(self, origin, normal, source="ground"):
        self.origin = Vector(origin)
        n = Vector(normal)
        self.normal = n.normalized() if n.length > 1e-8 else Vector((0.0, 0.0, 1.0))
        self.source = source  # "face" | "ground" | "inferred" | "locked"

    def copy(self):
        return WorkingPlane(self.origin, self.normal, self.source)


class Snap:
    __slots__ = ("co", "kind", "normal", "tangent", "label", "guides", "plane")

    def __init__(self, co, kind, normal, tangent=None, label="", guides=None, plane=None):
        self.co = Vector(co)
        self.kind = kind
        self.normal = Vector(normal) if normal is not None else Vector((0.0, 0.0, 1.0))
        self.tangent = None if tangent is None else Vector(tangent)
        self.label = label or _default_label(kind)
        self.guides = list(guides or [])  # [[Vector, Vector], ...] world/local segments
        self.plane = plane


def _default_label(kind):
    return {
        "vertex": "Endpoint",
        "midpoint": "Midpoint",
        "edge": "On Edge",
        "face": "On Face",
        "plane": "On Plane",
        "axis": "Axis",
        "parallel": "Parallel",
        "perpendicular": "Perpendicular",
        "intersection": "Intersection",
        "from_point": "From Point",
    }.get(kind, kind.replace("_", " ").title())


def _edit_matrix(context):
    """World matrix of the active edit-mesh object (identity if unknown)."""
    import groups

    obj = groups.context_object(context, create=False)
    if obj is None:
        obj = getattr(context, "edit_object", None) or getattr(context, "object", None)
    if obj is not None and getattr(obj, "matrix_world", None) is not None:
        return obj.matrix_world
    from mathutils import Matrix

    return Matrix.Identity(4)


def _screen(context, co, matrix_world=None):
    """Project a point to region 2D. ``co`` is local unless already world.

    Pass ``matrix_world`` when ``co`` is mesh-local (BMesh vert/edge coords).
    """
    if matrix_world is not None:
        co = matrix_world @ Vector(co)
    else:
        co = Vector(co)
    return view3d_utils.location_3d_to_region_2d(context.region, context.region_data, co)


def _ray(context, mouse):
    """World-space ray from the mouse."""
    region = context.region
    rv3d = context.region_data
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, mouse)
    direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, mouse)
    return origin, direction


def _ray_local(context, mouse, matrix_world=None):
    """Ray in mesh-local space for BVHTree.FromBMesh casts."""
    origin, direction = _ray(context, mouse)
    mat = matrix_world if matrix_world is not None else _edit_matrix(context)
    try:
        imat = mat.inverted()
    except ValueError:
        return origin, direction
    origin_l = imat @ origin
    direction_l = (imat.to_3x3() @ direction).normalized()
    return origin_l, direction_l


def ray_plane_intersect(origin, direction, plane: WorkingPlane):
    """R(t)=O+tD ∩ plane (P0, n). Returns point or None."""
    denom = plane.normal.dot(direction)
    if abs(denom) < 1e-8:
        return None
    t = plane.normal.dot(plane.origin - origin) / denom
    if t < 0.0:
        return None
    return origin + direction * t


def ground_plane(z=0.0):
    return WorkingPlane(Vector((0.0, 0.0, z)), Vector((0.0, 0.0, 1.0)), "ground")


def establish_plane(bm, snap, fallback=None):
    """Choose a working plane from the first click snap."""
    if snap is None:
        return fallback or ground_plane()
    if snap.kind == "face" and snap.normal.length > 1e-8:
        return WorkingPlane(snap.co, snap.normal, "face")
    if snap.plane is not None and snap.kind in {"plane", "face"}:
        return snap.plane.copy()
    if snap.kind in {"vertex", "midpoint", "edge"} and bm is not None:
        # Prefer a connected face so drawing on a vertical wall stays on that wall.
        best = None
        for face in bm.faces:
            for vert in face.verts:
                if (vert.co - snap.co).length < 1e-5:
                    best = face
                    break
            if best is not None:
                break
            for edge in face.edges:
                a, b = edge.verts[0].co, edge.verts[1].co
                ab = b - a
                length_sq = ab.length_squared
                if length_sq < 1e-12:
                    continue
                t = (snap.co - a).dot(ab) / length_sq
                if 0.0 <= t <= 1.0 and (a + ab * t - snap.co).length < 1e-4:
                    best = face
                    break
            if best is not None:
                break
        if best is not None and best.normal.length > 1e-8:
            return WorkingPlane(snap.co, best.normal, "face")
        base = fallback or ground_plane()
        return WorkingPlane(snap.co, base.normal, "inferred")
    if snap.kind == "plane":
        return WorkingPlane(snap.co, snap.normal, "plane")
    return fallback or ground_plane()


def _axis_vector(axis):
    return {
        "X": Vector((1.0, 0.0, 0.0)),
        "Y": Vector((0.0, 1.0, 0.0)),
        "Z": Vector((0.0, 0.0, 1.0)),
    }.get(axis)


def constrain(origin, direction, co, axis, parallel, anchor):
    if anchor is None or axis is None:
        return Vector(co)
    anchor = Vector(anchor)
    if axis in {"X", "Y", "Z"}:
        direction_axis = _axis_vector(axis)
    elif axis == "PARALLEL" and parallel is not None and parallel.length > 1e-8:
        direction_axis = Vector(parallel).normalized()
    else:
        return Vector(co)
    hits = intersect_line_line(
        anchor,
        anchor + direction_axis,
        origin,
        origin + direction * 10000.0,
    )
    if hits is None or hits[0] is None:
        locked = Vector(co)
        if axis == "X":
            locked.y = anchor.y
            locked.z = anchor.z
        elif axis == "Y":
            locked.x = anchor.x
            locked.z = anchor.z
        elif axis == "Z":
            locked.x = anchor.x
            locked.y = anchor.y
        return locked
    return Vector(hits[0])


def axis_label(axis):
    return {
        "X": "On Red Axis",
        "Y": "On Green Axis",
        "Z": "On Blue Axis",
        "PARALLEL": "Parallel to Edge",
    }.get(axis, "")


def visible(context, mat, tree, point):
    """Whether a point (model space) is in view rather than behind a face."""
    screen = _screen(context, point, mat)
    if screen is None:
        return False
    if tree is None:
        return True
    origin, direction = _ray_local(context, screen, mat)
    hit, _normal, _index, distance = tree.ray_cast(origin, direction, 10000.0)
    return hit is None or distance >= (Vector(point) - origin).dot(direction) - 2e-3


def first_visible(context, mat, tree, dist, limit, point_of):
    """The index of the nearest thing on screen, within ``limit`` pixels, that can be seen."""
    close = np.flatnonzero(dist <= limit)
    for i in close[np.argsort(dist[close])][:12]:
        if visible(context, mat, tree, point_of(i)):
            return int(i)
    return None


def infer(
    context,
    bm,
    mouse,
    axis=None,
    parallel=None,
    anchor=None,
    plane: WorkingPlane | None = None,
    off_plane=False,
):
    """Resolve cursor → Snap with optional working-plane preference.

    ``off_plane`` lets the next point leave the plane along an axis, as a line or a move may.
    """
    mat = _edit_matrix(context)
    origin, direction = _ray(context, mouse)
    origin_l, direction_l = _ray_local(context, mouse, mat)
    geom._ensure(bm)
    mouse_v = Vector(mouse)
    active_plane = plane or ground_plane()

    candidates = []

    # Nearest point, midpoint, edge and aligned spot, each in one pass over the whole mesh.
    mesh = mesh_cache.get(context, bm)
    points, edges = mesh.points, mesh.edges
    screen = mesh_cache.project(context, mat, points)
    pointer = (mouse_v.x, mouse_v.y)

    dist = mesh_cache.distances(screen, pointer)
    tree = mesh.tree() if len(bm.faces) else None
    i = first_visible(context, mat, tree, dist, VERTEX_PX, lambda j: Vector(points[j]))
    if i is not None:
        candidates.append((dist[i], 0, Snap(Vector(points[i]), "vertex", active_plane.normal)))

    if len(edges):
        first, second = points[edges[:, 0]], points[edges[:, 1]]
        middle = (first + second) / 2.0
        dist = mesh_cache.distances(mesh_cache.project(context, mat, middle), pointer)
        dist[~mesh.shown()] = np.inf
        i = first_visible(context, mat, tree, dist, VERTEX_PX, lambda j: Vector(middle[j]))
        if i is not None:
            tangent = Vector(second[i]) - Vector(first[i])
            candidates.append((dist[i], 1, Snap(Vector(middle[i]), "midpoint", active_plane.normal, tangent)))
        start, span, t, usable = mesh_cache.along(screen, edges, pointer)
        usable &= (t >= 0.0) & (t <= 1.0) & mesh.shown()
        dist = np.full(len(edges), np.inf)
        dist[usable] = mesh_cache.distances(start[usable] + span[usable] * t[usable, None], pointer)
        i = first_visible(context, mat, tree, dist, EDGE_PX,
                          lambda j: Vector(first[j]).lerp(Vector(second[j]), float(t[j])))
        if i is not None:
            a_co, b_co = Vector(first[i]), Vector(second[i])
            candidates.append((dist[i], 2, Snap(a_co.lerp(b_co, t[i]), "edge", active_plane.normal, b_co - a_co)))

    start = _screen(context, Vector((0.0, 0.0, 0.0)), mat)
    if start is not None and (start - mouse_v).length <= VERTEX_PX:
        candidates.append(((start - mouse_v).length, 0, Snap(
            Vector((0.0, 0.0, 0.0)), "vertex", active_plane.normal, label="Origin")))

    # The red, green or blue line from the last point, when the cursor runs along it.
    if anchor is not None and axis is None:
        from mathutils.geometry import intersect_line_line

        for name, unit in (("X", Vector((1, 0, 0))), ("Y", Vector((0, 1, 0))), ("Z", Vector((0, 0, 1)))):
            if plane is not None and not off_plane and abs(unit.dot(plane.normal)) > 1e-3:
                continue
            hits = intersect_line_line(anchor, anchor + unit, origin_l, origin_l + direction_l)
            if not hits:
                continue
            on_axis = hits[0]
            place = _screen(context, on_axis, mat)
            if place is None or (on_axis - anchor).length < 1e-4 or (place - mouse_v).length > ALIGN_PX:
                continue
            candidates.append(((place - mouse_v).length, 3, Snap(
                on_axis, "axis", active_plane.normal, unit,
                label=axis_label(name), guides=[[Vector(anchor), on_axis]])))

    # From-point / square / alignment when an anchor exists
    if anchor is not None and len(points):
        for axis_index, vec in enumerate((Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))):
            aligned = np.tile(np.array(anchor, dtype=np.float64), (len(points), 1))
            aligned[:, axis_index] = points[:, axis_index]
            dist = mesh_cache.distances(mesh_cache.project(context, mat, aligned), pointer)
            i = mesh_cache.nearest(dist, ALIGN_PX)
            if i is not None:
                projected = Vector(aligned[i])
                candidates.append((dist[i], 3, Snap(
                    projected, "from_point", active_plane.normal, vec,
                    label="From Point", guides=[[Vector(anchor), projected]],
                )))

    # Face hit (BVH in local space) — also seeds plane when none locked
    face_hit = None
    if len(bm.faces):
        hit, normal, index, _dist = mesh.tree().ray_cast(origin_l, direction_l, 10000.0)
        if hit is not None:
            face_hit = Snap(hit, "face", normal)
            screen = _screen(context, hit, mat)
            dist = (screen - mouse_v).length if screen is not None else 50.0
            candidates.append((dist, 4, face_hit))

    # Preferred plane intersection in local space (not forced to ground)
    plane_pt = ray_plane_intersect(origin_l, direction_l, active_plane)
    if plane_pt is not None:
        screen = _screen(context, plane_pt, mat)
        dist = (screen - mouse_v).length if screen is not None else 80.0
        candidates.append(
            (
                dist,
                5,
                Snap(plane_pt, "plane", active_plane.normal, plane=active_plane),
            )
        )
    elif face_hit is None:
        # Degenerate: fall back along ray onto Z=0 (local)
        ground = ray_plane_intersect(origin_l, direction_l, ground_plane())
        if ground is None:
            ground = origin_l + direction_l * 10.0
            ground.z = 0.0
        candidates.append((999.0, 6, Snap(ground, "plane", Vector((0.0, 0.0, 1.0)))))

    # Geometry first. The face and plane points sit right under the cursor, so by distance alone
    # they would beat every endpoint, midpoint and edge. Points, then edges, alignment, face, plane.
    tier = (0, 0, 1, 2, 3, 4, 5)
    candidates.sort(key=lambda item: (tier[item[1]], item[0]))
    best = candidates[0][2] if candidates else Snap(Vector((0, 0, 0)), "plane", Vector((0, 0, 1)))

    # Axis / parallel lock after pick (local-space ray)
    locked = constrain(origin_l, direction_l, best.co, axis, parallel, anchor)
    best.co = locked
    if axis in {"X", "Y", "Z"}:
        best.kind = "axis"
        best.label = axis_label(axis)
        if anchor is not None:
            best.guides = [[Vector(anchor), Vector(best.co)]]
    elif axis == "PARALLEL":
        best.kind = "parallel"
        best.label = axis_label(axis)
        if anchor is not None:
            best.guides = [[Vector(anchor), Vector(best.co)]]

    # Inference guides from anchor along axes when unlocked and close
    if anchor is not None and axis is None and best.kind in {"plane", "face", "edge", "from_point"}:
        delta = best.co - Vector(anchor)
        guides = list(best.guides)
        for name, unit, color_kind in (
            ("X", Vector((1, 0, 0)), "axis_x"),
            ("Y", Vector((0, 1, 0)), "axis_y"),
            ("Z", Vector((0, 0, 1)), "axis_z"),
        ):
            if abs(delta.dot(unit)) > 1e-6 and delta.cross(unit).length < 1e-3 * max(delta.length, 1e-6):
                best.kind = "axis"
                best.label = axis_label(name)
                guides.append([Vector(anchor), Vector(best.co)])
                break
        best.guides = guides

    # Draw-on-face: free points stay on the locked plane. A real corner, midpoint or edge stays where it is.
    free = off_plane and best.kind == "axis"
    if plane is not None and not free and best.kind not in {"vertex", "midpoint", "edge"}:
        n = plane.normal
        best.co = best.co - n * (best.co - plane.origin).dot(n)
        best.plane = plane
        best.normal = n.copy()
        if best.kind in {"plane", "face"} or not best.label:
            best.label = "On Plane"
    else:
        best.plane = active_plane
    return best
