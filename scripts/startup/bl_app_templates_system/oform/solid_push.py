# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Push/pull on a solid, and lines cut into faces.

Pulling a face of a solid adds the volume it sweeps and pushing takes it away, worked out exactly, so it holds
for a shape in the middle of a face, against an edge or a corner, and pushed right through.
"""

from __future__ import annotations

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon

TOL = 1e-4


def _component(face):
    found, stack = {face}, [face]
    while stack:
        for edge in stack.pop().edges:
            for other in edge.link_faces:
                if other not in found:
                    found.add(other)
                    stack.append(other)
    return found


def closed(face):
    """True when the face is part of a solid: every edge of it lies between exactly two faces."""
    return all(len(edge.link_faces) == 2 for item in _component(face) for edge in item.edges)


def on_segment(point, a, b, tol=TOL):
    along = b - a
    length = along.length_squared
    if length < 1e-12:
        return (point - a).length <= tol
    fac = min(max((point - a).dot(along) / length, 0.0), 1.0)
    return (a + along * fac - point).length <= tol


def _prism(parts, border, delta):
    """The closed outline of what a surface sweeps: the surface, the surface moved, and the sides between."""
    faces = []
    for part in parts:
        ring = [vert.co.copy() for vert in part.verts]
        faces.append((ring, part.material_index))
        faces.append(([point + delta for point in ring], part.material_index))
    for edge in border:
        a, b = (vert.co.copy() for vert in edge.verts)
        faces.append(([a, b, b + delta, a + delta], edge.link_faces[0].material_index))
    return faces


def _normal(ring):
    total = Vector((0.0, 0.0, 0.0))
    for a, b in zip(ring, ring[1:] + ring[:1]):
        total += a.cross(b)
    return total.normalized()


def _tree(faces):
    points, polygons = [], []
    for ring, _material in faces:
        polygons.append(range(len(points), len(points) + len(ring)))
        points.extend(ring)
    return BVHTree.FromPolygons(points, [list(item) for item in polygons])


def _planes(faces):
    """The faces gathered by the flat sides they lie in."""
    planes = []
    for ring, material in faces:
        normal = _normal(ring)
        if normal.length < 0.5:
            continue
        for plane in planes:
            if abs(plane[0].dot(normal)) > 0.99999 and abs(plane[0].dot(ring[0]) - plane[1]) < TOL:
                plane[2].append((ring, material))
                break
        else:
            planes.append((normal, normal.dot(ring[0]), [(ring, material)]))
    return planes


def _crossing(ring, normal, offset):
    """The stretches along which a face passes through a plane."""
    far = [normal.dot(point) - offset for point in ring]
    far = [0.0 if abs(value) < TOL else value for value in far]
    if not (any(value > 0.0 for value in far) and any(value < 0.0 for value in far)):
        return []
    points = []
    for index, (a, da) in enumerate(zip(ring, far)):
        b, db = ring[(index + 1) % len(ring)], far[(index + 1) % len(ring)]
        if da * db < 0.0:
            points.append(a.lerp(b, da / (da - db)))
        elif da == 0.0:
            # A corner on the plane counts where the outline goes from one side to the other.
            before = next(value for value in (far[index - step] for step in range(1, len(far))) if value != 0.0)
            after = next(value for value in (far[(index + step) % len(far)] for step in range(1, len(far))) if value)
            # An edge lying on the plane counts once, at its first corner.
            if before * after < 0.0 and far[index - 1] != 0.0:
                points.append(a.copy())
    direction = normal.cross(_normal(ring))
    points.sort(key=direction.dot)
    return list(zip(points[::2], points[1::2]))


def _pieces(plane, everything):
    """One flat side cut into triangles along every line on it and every line another face crosses it on."""
    normal, offset, here = plane
    u = normal.orthogonal().normalized()
    v = normal.cross(u)
    segments = []
    for ring, _material in here:
        segments.extend(zip(ring, ring[1:] + ring[:1]))
    for ring, _material in everything:
        on = [abs(normal.dot(point) - offset) < TOL for point in ring]
        segments.extend((ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring))
                        if on[i] and on[(i + 1) % len(ring)])
        if abs(normal.dot(_normal(ring))) < 0.99999:
            segments.extend(_crossing(ring, normal, offset))
    points, edges = [], []
    for a, b in segments:
        edges.append((len(points), len(points) + 1))
        points.extend((Vector((u.dot(a), v.dot(a))), Vector((u.dot(b), v.dot(b)))))
    flat, _edges, triangles = delaunay_2d_cdt(points, edges, [], 0, TOL / 2)[:3]
    back = [u * point.x + v * point.y + normal * offset for point in flat]
    return [[back[index] for index in triangle] for triangle in triangles]


def _combine(body, prism, pulling):
    """The faces of the solid with the prism added to it or taken from it, as triangles facing outward."""
    solid, sweep = _tree(body), _tree(prism)

    def filled(point):
        if pulling:
            return _within(solid, point) or _within(sweep, point)
        return _within(solid, point) and not _within(sweep, point)

    everything = body + prism
    made = []
    for plane in _planes(everything):
        for triangle in _pieces(plane, everything):
            a, b, c = triangle
            normal = (b - a).cross(c - a)
            # A sliver with no width, from points in a straight line.
            if normal.length < 2e-4 * max((b - a).length, (c - b).length, (a - c).length):
                continue
            normal.normalize()
            middle = (a + b + c) / 3
            outer, inner = filled(middle + normal * 2e-4), filled(middle - normal * 2e-4)
            if outer == inner:
                continue
            material = next((material for ring, material in plane[2]
                             if _inside_ring(ring, plane[0], middle)), plane[2][0][1])
            made.append((triangle if inner else triangle[::-1], material))
    return made


def _inside_ring(ring, normal, point):
    """Whether a point on the plane of a ring of corners lies inside it."""
    axis = max(range(3), key=lambda index: abs(normal[index]))
    u, v = [index for index in range(3) if index != axis]
    inside = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if (a[v] > point[v]) != (b[v] > point[v]) and point[u] < a[u] + (b[u] - a[u]) * (point[v] - a[v]) / (b[v] - a[v]):
            inside = not inside
    return inside


def _tidy(bm, faces, lines):
    """Join the faces the operation left split, keeping the lines that were there or bound the moved face."""
    def drawn(edge):
        return any(on_segment(edge.verts[0].co, a, b) and on_segment(edge.verts[1].co, a, b) for a, b in lines)

    faces = set(faces)
    edges = {edge for face in faces for edge in face.edges}
    for edge in edges:
        if not edge.is_valid or len(edge.link_faces) != 2:
            continue
        first, second = edge.link_faces
        if first.normal.dot(second.normal) < 0.99999 or drawn(edge):
            continue
        # Faces sharing one edge join into one; a face round a hole cannot, so its split is hidden instead.
        if len(set(first.edges) & set(second.edges)) == 1 and len(set(first.verts) & set(second.verts)) == 2:
            joined = bmesh.utils.face_join([first, second])
            if joined is not None:
                joined.normal_update()
                faces.add(joined)
                continue
        edge.hide = True
    faces = [face for face in faces if face.is_valid]
    # Points left in the middle of a straight line are dropped.
    for vert in list({vert for face in faces for vert in face.verts}):
        if not vert.is_valid or len(vert.link_edges) != 2:
            continue
        a, b = (edge.other_vert(vert).co for edge in vert.link_edges)
        if bm.edges.get(tuple(edge.other_vert(vert) for edge in vert.link_edges)) is None and on_segment(vert.co, a, b, 1e-5) and all(len(face.verts) > 3 for face in vert.link_faces):
            bmesh.utils.vert_collapse_edge(vert, vert.link_edges[0])


def _same(line, other):
    return on_segment(line[0], *other) and on_segment(line[1], *other)


def push(bm, face, parts, delta):
    """Push or pull part of a solid's surface. Returns the moved face, True when it went right through,
    None when it could not be done, or False when nothing of the solid would be left; then nothing changed."""
    body_faces = _component(face)
    normal = face.normal.copy()
    pulling = delta.dot(normal) > 0.0
    border = [edge for part in parts for edge in part.edges
              if sum(other in parts for other in edge.link_faces) <= 1]
    lines = [(edge.verts[0].co.copy(), edge.verts[1].co.copy())
             for edge in {e for f in body_faces for e in f.edges} if not edge.hide]
    cap = [(edge.verts[0].co + delta, edge.verts[1].co + delta) for edge in border]
    outline = [(edge.verts[0].co.copy(), edge.verts[1].co.copy()) for edge in border]
    keep = [line for line in lines if not any(_same(line, other) for other in outline)] + cap
    inner = _inside(face)

    body = [([vert.co.copy() for vert in item.verts], item.material_index) for item in body_faces]
    made = _combine(body, _prism(parts, border, delta), pulling)
    if not made:
        return False
    check = bmesh.new()
    held = {}
    for ring, material in made:
        verts = []
        for point in ring:
            key = tuple(round(value, 4) for value in point)
            if key not in held:
                held[key] = check.verts.new(point)
            verts.append(held[key])
        if len(set(verts)) == 3 and check.faces.get(verts) is None:
            check.faces.new(verts).material_index = material
    _stitch(check)
    check.normal_update()
    sound = all(len(edge.link_faces) == 2 for edge in check.edges)
    if not sound:
        check.free()
        return None
    mesh = bpy.data.meshes.new("oform_push")
    check.to_mesh(mesh)
    check.free()

    bmesh.ops.delete(bm, geom=list(body_faces), context="FACES")
    before = set(bm.faces)
    bm.from_mesh(mesh)
    bpy.data.meshes.remove(mesh)
    added = [item for item in bm.faces if item not in before]
    bm.normal_update()
    _tidy(bm, added, keep)
    bm.normal_update()

    target = inner + delta
    for item in bm.faces:
        if abs(item.normal.dot(normal)) > 0.999 and abs((item.verts[0].co - target).dot(normal)) < TOL:
            if bmesh.geometry.intersect_face_point(item, target):
                return item
    return True


def _stitch(bm):
    """Join faces that meet along a line but not at the same points: a long edge is split where the faces
    beside it have corners, and points left in the middle of a straight line are dropped."""
    loose = [edge for edge in bm.edges if len(edge.link_faces) == 1]
    points = [vert.co.copy() for vert in {vert for edge in loose for vert in edge.verts}]
    for edge in loose:
        a, b = (vert.co.copy() for vert in edge.verts)
        along = b - a
        length = along.length_squared
        if length < 1e-12:
            continue
        stops = sorted(((point - a).dot(along) / length, index) for index, point in enumerate(points)
                       if (point - a).length > TOL and (point - b).length > TOL and on_segment(point, a, b))
        start, done, piece = edge.verts[0], 0.0, edge
        for fac, _index in stops:
            if fac - done < 1e-6:
                continue
            _new, vert = bmesh.utils.edge_split(piece, start, (fac - done) / (1.0 - done))
            piece = next(item for item in vert.link_edges if item.other_vert(vert) != start)
            start, done = vert, fac
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=TOL)
    bmesh.ops.delete(bm, geom=[edge for edge in bm.edges if not edge.link_faces], context="EDGES")
    for vert in list(bm.verts):
        if vert.is_valid and len(vert.link_edges) == 2 and all(len(face.verts) > 3 for face in vert.link_faces):
            a, b = (edge.other_vert(vert).co for edge in vert.link_edges)
            if bm.edges.get(tuple(edge.other_vert(vert) for edge in vert.link_edges)) is None and on_segment(vert.co, a, b):
                bmesh.utils.vert_collapse_edge(vert, vert.link_edges[0])


# Slanted rays, so that they do not run along a face. One may still pass through an edge, so three are asked.
_RAYS = tuple(Vector(ray).normalized() for ray in ((0.5377, 0.6221, 0.5693), (-0.7071, 0.3183, -0.6312), (0.2718, -0.8414, 0.4669)))


def _within(tree, point):
    """Whether a point is inside a closed surface: a ray from it crosses the surface an odd number of times."""
    votes = 0
    for ray in _RAYS:
        start, crossings = point, 0
        while crossings < 1000:
            hit = tree.ray_cast(start, ray)[0]
            if hit is None:
                break
            crossings += 1
            start = hit + ray * 2e-5
        votes += crossings % 2
    return votes >= 2


def _inside(face):
    """A point within a face, which its middle is not when the face is L-shaped or round a hole."""
    ring = [vert.co for vert in face.verts]
    best, size = face.calc_center_median(), 0.0
    for triangle in tessellate_polygon([ring]):
        a, b, c = (ring[index] for index in triangle)
        area = (b - a).cross(c - a).length
        if area > size:
            best, size = (a + b + c) / 3, area
    return best


# -- lines cut into faces ---------------------------------------------------

def _vert_at(bm, point, tol):
    for vert in bm.verts:
        if (vert.co - point).length <= tol:
            return vert
    return None


def face_holding(a, b, point):
    """The face both points are corners of that the point between them lies in."""
    for face in a.link_faces:
        if face not in b.link_faces:
            continue
        normal = face.normal
        if abs((point - face.verts[0].co).dot(normal)) <= TOL * 10 and bmesh.geometry.intersect_face_point(face, point):
            return face
    return None


def cut(bm, a, b, between):
    """Split a face from one of its corners to another, along the points between them."""
    path = [a.co.copy()] + between + [b.co.copy()]
    face = face_holding(a, b, (path[0] + path[1]) / 2)
    if face is None:
        return False
    try:
        bmesh.utils.face_split(face, a, b, coords=between)
    except ValueError:
        return False
    bm.normal_update()
    return True


def chain_through(edge):
    """The run of loose lines this one belongs to, when both its ends sit on faces: (end, between, end, edges)."""
    halves, edges = [], [edge]
    for start in edge.verts:
        vert, came, points = start, edge, []
        while not vert.link_faces:
            onward = [link for link in vert.link_edges if link != came and not link.link_faces]
            if len(onward) != 1 or onward[0] in edges:
                return None
            points.append(vert.co.copy())
            came = onward[0]
            edges.append(came)
            vert = came.other_vert(vert)
        halves.append((vert, points))
    (a, first), (b, second) = halves
    return None if a == b else (a, first[::-1] + second, b, edges)


def imprint(bm, pts, tol=TOL):
    """Draw a closed shape on the flat sides it lies on.

    The sides are redrawn from their lines and the shape's, so it may touch edges, cross lines already drawn
    or surround openings. Returns a face within the shape, or None when it lies on no face.
    """
    import geom

    normal = Vector((0.0, 0.0, 0.0))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        normal += a.cross(b)
    if normal.length < 1e-10:
        return None
    normal.normalize()
    offset = normal.dot(pts[0])
    bm.normal_update()

    def flat(face):
        return abs(face.normal.dot(normal)) > 0.999 and abs(normal.dot(face.verts[0].co) - offset) < tol * 10

    on_plane = [face for face in bm.faces if flat(face)]
    shape = [p.copy() for p in pts]
    middles = [sum(shape, Vector()) / len(shape)] + shape
    middles += [(a + b) / 2 for a, b in zip(shape, shape[1:] + shape[:1])]
    seeds = [face for face in on_plane
             if any(_inside_ring([v.co for v in face.verts], normal, p) for p in middles)
             or _inside_ring(shape, normal, _inside(face))]
    if not seeds:
        return None

    def region():
        found = set(face for face in seeds if face.is_valid)
        stack = list(found)
        while stack:
            for edge in stack.pop().edges:
                for other in edge.link_faces:
                    if other not in found and flat(other):
                        found.add(other)
                        stack.append(other)
        return found

    # Points where the shape meets lines go into those lines first, so that the faces beside share them.
    sides = [(a, b) for a, b in zip(shape, shape[1:] + shape[:1]) if (b - a).length > tol]
    meets = []
    for a, b in sides:
        for edge in {e for f in region() for e in f.edges}:
            c, d = (v.co for v in edge.verts)
            hit = geom._cross(a, b, c, d, tol)
            if hit is not None:
                meets.append(hit[1].copy())
        meets.append(a.copy())
    for point in meets:
        geom._split_edges_at(bm, point, tol)
    bm.normal_update()
    seeds = [face for face in bm.faces if flat(face)
             and (face in seeds or any(_inside_ring([v.co for v in face.verts], normal, p) for p in middles))]
    faces = region()
    if not faces:
        return None
    # Each piece faces the way of the face it comes from: sides in one plane need not face alike.
    rings = [([v.co.copy() for v in face.verts], face.normal.copy()) for face in faces]
    material = next(iter(faces)).material_index
    old_edges = {edge for face in faces for edge in face.edges}
    lines = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in old_edges if not e.hide] + sides

    u = normal.orthogonal().normalized()
    v = normal.cross(u)
    points, edges = [], []
    for a, b in lines:
        edges.append((len(points), len(points) + 1))
        points.extend((Vector((u.dot(a), v.dot(a))), Vector((u.dot(b), v.dot(b)))))
    flat_points, _edges, triangles = delaunay_2d_cdt(points, edges, [], 0, TOL / 2)[:3]
    back = [u * p.x + v * p.y + normal * offset for p in flat_points]

    held = {tuple(round(c, 4) for c in vert.co): vert for edge in old_edges for vert in edge.verts}

    def vert_at(point):
        key = tuple(round(c, 4) for c in point)
        if key not in held:
            held[key] = _vert_at(bm, point, tol) or bm.verts.new(point)
        return held[key]

    keep = []
    for triangle in triangles:
        a, b, c = (back[index] for index in triangle)
        cross = (b - a).cross(c - a)
        if cross.length < 2e-4 * max((b - a).length, (c - b).length, (a - c).length):
            continue
        middle = (a + b + c) / 3
        facing = next((way for ring, way in rings if _inside_ring(ring, normal, middle)), None)
        if facing is None:
            continue
        keep.append((a, b, c) if cross.dot(facing) > 0.0 else (a, c, b))
    if not keep:
        return None
    bmesh.ops.delete(bm, geom=list(faces), context="FACES_ONLY")
    made = []
    for triangle in keep:
        verts = [vert_at(point) for point in triangle]
        if len(set(verts)) == 3 and bm.faces.get(verts) is None:
            face = bm.faces.new(verts)
            face.material_index = material
            made.append(face)
    bmesh.ops.delete(bm, geom=[e for e in old_edges if e.is_valid and not e.link_faces], context="EDGES")
    _split_loose(bm, made)
    bm.normal_update()
    _tidy(bm, made, lines)
    bm.normal_update()
    for edge in bm.edges:
        if edge.hide and any(on_segment(edge.verts[0].co, a, b) and on_segment(edge.verts[1].co, a, b)
                             for a, b in sides):
            edge.hide = False
    for face in bm.faces:
        if flat(face) and _inside_ring(shape, normal, _inside(face)):
            for item in bm.faces:
                item.select = False
            face.select = True
            return face
    return None


def _split_loose(bm, faces):
    """Where a long edge of a neighbouring face meets the corners of new faces, give it those corners."""
    edges = {e for f in faces if f.is_valid for e in f.edges}
    points = [v.co.copy() for v in {v for e in edges for v in e.verts}]
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    loose = [e for e in bm.edges if len(e.link_faces) == 1
             and all(low[i] - TOL <= v.co[i] <= high[i] + TOL for v in e.verts for i in range(3))]
    if loose:
        _stitch(bm)


def _outlines(mesh, matrix, material=None):
    return [([matrix @ mesh.vertices[index].co for index in polygon.vertices],
             polygon.material_index if material is None else material) for polygon in mesh.polygons]


def _overlap(first, second):
    """Whether the boxes round two sets of faces share some volume."""
    for axis in range(3):
        a = [point[axis] for ring, _material in first for point in ring]
        b = [point[axis] for ring, _material in second for point in ring]
        if min(max(a), max(b)) - max(min(a), min(b)) <= TOL:
            return False
    return True


def trim(mesh, matrix, cutter, cutter_matrix):
    """Cut a closed solid back to the faces of another where the two overlap; the other is left as it is.

    Returns whether anything was cut. A mesh that is not a closed solid, or would be cut away altogether, is left.
    """
    body = _outlines(mesh, matrix)
    if not body or not cutter.polygons:
        return False
    tool = _outlines(cutter, cutter_matrix, body[0][1])
    if not _overlap(body, tool):
        return False
    for faces in (body, tool):
        ends = {}
        for ring, _material in faces:
            for a, b in zip(ring, ring[1:] + ring[:1]):
                key = frozenset((tuple(round(c, 4) for c in a), tuple(round(c, 4) for c in b)))
                ends[key] = ends.get(key, 0) + 1
        if any(count != 2 for count in ends.values()):
            return False

    made = _combine(body, tool, False)
    check = bmesh.new()
    held = {}
    for ring, material in made:
        verts = []
        for point in ring:
            key = tuple(round(value, 4) for value in point)
            if key not in held:
                held[key] = check.verts.new(point)
            verts.append(held[key])
        if len(set(verts)) == 3 and check.faces.get(verts) is None:
            check.faces.new(verts).material_index = material
    _stitch(check)
    check.normal_update()
    sound = bool(check.faces) and all(len(edge.link_faces) == 2 for edge in check.edges)
    if sound:
        before = abs(_volume(body))
        # Less than a tenth of a litre is rounding, not an overlap.
        sound = abs(before - abs(check.calc_volume())) > 1e-4
    if not sound:
        check.free()
        return False
    lines = [(matrix @ mesh.vertices[a].co, matrix @ mesh.vertices[b].co)
             for a, b in (edge.vertices for edge in mesh.edges if not edge.hide)]
    _tidy(check, list(check.faces), lines)
    check.transform(matrix.inverted())
    check.to_mesh(mesh)
    check.free()
    mesh.update()
    return True


def _volume(faces):
    total = 0.0
    for ring, _material in faces:
        for b, c in zip(ring[1:-1], ring[2:]):
            total += ring[0].dot(b.cross(c))
    return total / 6.0
