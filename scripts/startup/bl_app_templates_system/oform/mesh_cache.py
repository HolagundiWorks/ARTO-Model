# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The edit mesh as arrays, so snapping and picking stay quick on a large model.

Snapping runs on every mouse move. Points and edges are read once after each change and projected in one pass;
the face search tree is built once, when first asked for.
"""

import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils.bvhtree import BVHTree

_revision = 0
_cache = None


def touch():
    """The geometry changed: read it again at the next use."""
    global _revision
    _revision += 1


class Mesh:
    def __init__(self, key, points, edges, bm):
        self.key = key
        self.points = points  # (points, 3), in the mesh's own coordinates
        self.edges = edges  # (edges, 2) point indices
        self._bm = bm
        self._tree = None
        self._shown = None

    def shown(self):
        """Which edges are drawn. A hidden one is neither picked nor snapped to."""
        if self._shown is None:
            self._shown = np.fromiter((not edge.hide for edge in self._bm.edges), bool, len(self.edges))
        return self._shown

    def tree(self):
        if self._tree is None:
            self._tree = BVHTree.FromBMesh(self._bm, epsilon=0.0)
        return self._tree


def get(context, bm):
    global _cache
    import groups

    obj = groups.context_object(context, create=False)
    name = obj.name if obj else ""
    key = (name, _revision, len(bm.verts), len(bm.edges), len(bm.faces))
    if _cache is not None and _cache.key == key and _cache._bm.is_valid:
        return _cache
    points = edges = None
    if obj is not None and obj.type == "MESH" and obj.mode == "EDIT":
        obj.update_from_editmode()
        data = obj.data
        if len(data.vertices) == len(bm.verts) and len(data.edges) == len(bm.edges):
            points = np.empty(len(data.vertices) * 3, dtype=np.float32)
            data.vertices.foreach_get("co", points)
            edges = np.empty(len(data.edges) * 2, dtype=np.int32)
            data.edges.foreach_get("vertices", edges)
    if points is None:
        bm.verts.index_update()
        points = np.array([v.co for v in bm.verts], dtype=np.float32)
        edges = np.array([(e.verts[0].index, e.verts[1].index) for e in bm.edges], dtype=np.int32)
    _cache = Mesh(key, points.reshape(-1, 3).astype(np.float64), edges.reshape(-1, 2), bm)
    return _cache


def project(context, matrix, points):
    """Region pixels of each point; a point behind the view is infinitely far off."""
    region = context.region
    transform = context.region_data.perspective_matrix
    if matrix is not None:
        transform = transform @ matrix
    transform = np.array(transform, dtype=np.float64)
    clip = points @ transform[:, :3].T + transform[:, 3]
    seen = clip[:, 3] > 1e-6
    half = np.array((region.width / 2.0, region.height / 2.0))
    screen = np.full((len(points), 2), np.inf)
    screen[seen] = clip[seen, :2] / clip[seen, 3:4] * half + half
    return screen


def nearest(distance, limit):
    """Index of the smallest distance within the limit, or None."""
    if not len(distance):
        return None
    index = int(np.argmin(distance))
    return index if distance[index] <= limit else None


def along(screen, edges, mouse):
    """For each edge: how far along it the mouse is (0 to 1 is beside it), and whether it has a length on screen."""
    start = screen[edges[:, 0]]
    span = screen[edges[:, 1]] - start
    squared = np.einsum("ij,ij->i", span, span)
    usable = np.isfinite(squared) & (squared >= 1e-8)
    t = np.zeros(len(edges))
    t[usable] = np.einsum("ij,ij->i", mouse - start[usable], span[usable]) / squared[usable]
    return start, span, t, usable


def distances(screen, mouse):
    return np.hypot(screen[:, 0] - mouse[0], screen[:, 1] - mouse[1])


@persistent
def _changed(_scene, depsgraph=None):
    if depsgraph is None or any(update.is_updated_geometry for update in depsgraph.updates):
        touch()


@persistent
def _reloaded(*_args):
    global _cache
    _cache = None
    touch()


_HANDLERS = (("depsgraph_update_post", _changed), ("undo_post", _reloaded), ("redo_post", _reloaded), ("load_post", _reloaded))


def register():
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler not in handlers:
            handlers.append(handler)


def unregister():
    for name, handler in _HANDLERS:
        handlers = getattr(bpy.app.handlers, name)
        if handler in handlers:
            handlers.remove(handler)
