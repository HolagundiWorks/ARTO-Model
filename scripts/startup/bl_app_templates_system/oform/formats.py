# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""File exchange: OBJ, DXF, DWG and SketchUp.

OBJ uses Blender's importer. DXF reads and writes lines, polylines, circles,
arcs, and 3D faces. DWG is read by the arto-dwg program beside the app, which expands
blocks and writes plain lines and faces. SketchUp files are read by Rhino, if it is installed.
"""

from __future__ import annotations

import math
import os

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

_CLASSES = []


def _register(cls):
    _CLASSES.append(cls)
    return cls


def _pairs(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    index = 0
    while index + 1 < len(lines):
        raw = lines[index].strip()
        value = lines[index + 1].rstrip()
        index += 2
        try:
            yield int(raw), value.strip()
        except ValueError:
            continue


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _entities(text):
    """Yield entity dicts from an ASCII DXF ENTITIES section."""
    in_entities = False
    expect_name = False
    current = None
    for code, value in _pairs(text):
        if code == 0 and value == "SECTION":
            expect_name = True
            continue
        if expect_name and code == 2:
            in_entities = value == "ENTITIES"
            expect_name = False
            continue
        if code == 0 and value == "ENDSEC":
            if current is not None and in_entities:
                yield current
                current = None
            in_entities = False
            continue
        if not in_entities:
            continue
        if code == 0:
            if current is not None:
                yield current
            current = {"kind": value, "nums": {}}
            continue
        if current is None:
            continue
        bucket = current["nums"].setdefault(code, [])
        bucket.append(value)
    if current is not None and in_entities:
        yield current


def _num(entity, code, index=0, default=0.0):
    values = entity["nums"].get(code) or []
    if index >= len(values):
        return default
    return _as_float(values[index], default)


def _circle(center, radius, segments, start=0.0, sweep=None):
    if radius <= 0.0:
        return []
    span = math.tau if sweep is None else sweep
    points = []
    steps = max(int(segments), 8)
    for step in range(steps + (0 if sweep is None else 1)):
        angle = start + span * (step / float(steps))
        points.append(
            (
                center[0] + radius * math.cos(angle),
                center[1] + radius * math.sin(angle),
                center[2],
            )
        )
    return points


class _Face(list):
    """A face's corners, and the sides of it that the file marks as not to be shown."""

    hidden = ()


def _entity_geometry(entity):
    """Return (loops, faces) in metres-as-file-units."""
    kind = entity["kind"]
    loops = []
    faces = []
    if kind == "LINE":
        start = (_num(entity, 10), _num(entity, 20), _num(entity, 30))
        end = (_num(entity, 11), _num(entity, 21), _num(entity, 31))
        loops.append([start, end])
    elif kind == "LWPOLYLINE":
        xs = entity["nums"].get(10) or []
        ys = entity["nums"].get(20) or []
        elevation = _num(entity, 38)
        points = [
            (_as_float(x), _as_float(ys[index]) if index < len(ys) else 0.0, elevation)
            for index, x in enumerate(xs)
        ]
        flags = int(_num(entity, 70))
        if flags & 1 and len(points) > 2:
            points.append(points[0])
        if len(points) >= 2:
            loops.append(points)
    elif kind == "POLYLINE":
        # Vertices arrive as separate VERTEX entities; handled by the caller.
        return loops, faces
    elif kind == "CIRCLE":
        center = (_num(entity, 10), _num(entity, 20), _num(entity, 30))
        points = _circle(center, _num(entity, 40), 32)
        if points:
            points.append(points[0])
            loops.append(points)
    elif kind == "ARC":
        center = (_num(entity, 10), _num(entity, 20), _num(entity, 30))
        start = math.radians(_num(entity, 50))
        end = math.radians(_num(entity, 51))
        sweep = end - start
        if sweep <= 0.0:
            sweep += math.tau
        points = _circle(center, _num(entity, 40), 24, start, sweep)
        if len(points) >= 2:
            loops.append(points)
    elif kind == "3DFACE":
        corners = []
        for code_x, code_y, code_z in ((10, 20, 30), (11, 21, 31), (12, 22, 32), (13, 23, 33)):
            if code_x not in entity["nums"]:
                continue
            corners.append((_num(entity, code_x), _num(entity, code_y), _num(entity, code_z)))
        if len(corners) >= 3:
            flags = int(_num(entity, 70))
            sides = [(corners[i], corners[(i + 1) % len(corners)]) for i in range(len(corners))]
            if len(corners) == 4 and corners[2] == corners[3]:
                corners = corners[:3]
            face = _Face(corners)
            face.hidden = [side for i, side in enumerate(sides) if flags & (1 << i)]
            faces.append(face)
    return loops, faces


def _looks_like_dxf(text):
    head = text[:4000].upper()
    return "SECTION" in head and ("ENTITIES" in head or "HEADER" in head)


def _read_text(path):
    raw = open(path, "rb").read()
    if raw.startswith(b"AC10") or raw.startswith(b"AC1") or raw.startswith(b"AC2"):
        return None
    for encoding in ("utf-8", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def import_dxf(context, path):
    text = _read_text(path)
    if text is None or not _looks_like_dxf(text):
        return False, "Not an ASCII DXF file"
    loops = []
    faces = []
    poly = None
    for entity in _entities(text):
        kind = entity["kind"]
        if kind == "POLYLINE":
            poly = []
            continue
        if kind == "VERTEX" and poly is not None:
            poly.append((_num(entity, 10), _num(entity, 20), _num(entity, 30)))
            continue
        if kind == "SEQEND" and poly is not None:
            if len(poly) >= 2:
                loops.append(poly)
            poly = None
            continue
        entity_loops, entity_faces = _entity_geometry(entity)
        loops.extend(entity_loops)
        faces.extend(entity_faces)
    if not loops and not faces:
        return False, "DXF has no drawable entities"
    obj = _drawing_object(context, path, loops, faces)
    return True, "Imported {} ({} edges, {} faces)".format(obj.name, len(obj.data.edges), len(obj.data.polygons))


def _dwg_reader():
    return os.environ.get("ARTO_DWG") or os.path.join(os.path.dirname(bpy.app.binary_path), "dwg", "arto-dwg.exe")


def import_dwg(context, path):
    """Read a DWG through arto-dwg and place it as one group."""
    import subprocess
    import tempfile

    reader = _dwg_reader()
    if not os.path.isfile(reader):
        return False, "The DWG reader is missing: " + reader
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "drawing.txt")
        try:
            done = subprocess.run([reader, path, out], capture_output=True, text=True, timeout=300,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, "The DWG reader did not run: {}".format(error)
        if done.returncode or not os.path.isfile(out):
            message = (done.stderr or "").strip()
            return False, message or "This DWG cannot be read. ARTO Model needs the .NET 10 runtime to read DWG"
        loops, faces, skipped = _read_shapes(out)
    if not loops and not faces:
        return False, "The DWG has no lines or faces in model space"
    obj = _drawing_object(context, path, loops, faces)
    return True, "Imported {} ({} edges, {} faces; {} text and other objects left out)".format(
        obj.name, len(obj.data.edges), len(obj.data.polygons), skipped)


def _read_shapes(out):
    """The lines and faces a reader program wrote."""
    loops = []
    faces = []
    with open(out, encoding="utf-8") as handle:
        skipped = handle.readline().split()[2]
        for line in handle:
            part = line.split()
            if not part:
                continue
            closed = part[0] == "L" and part[1] == "1"
            values = [float(value) for value in part[2 if part[0] == "L" else 1:]]
            points = list(zip(values[0::3], values[1::3], values[2::3]))
            if part[0] == "F":
                faces.append(points)
            else:
                loops.append(points + points[:1] if closed else points)
    return loops, faces, skipped


def _rhino():
    """The newest Rhino installed, which can read SketchUp files."""
    import glob

    named = os.environ.get("ARTO_RHINO")
    if named:
        return named
    found = glob.glob(os.path.join(os.environ.get("ProgramFiles", ""), "Rhino *", "System", "Rhino.exe"))
    return max(found, key=lambda p: int("".join(c for c in p.split("Rhino ")[1].split(os.sep)[0] if c.isdigit()) or 0),
               default="")


def import_skp(context, path):
    """Have Rhino read a SketchUp file, and place what it finds as one group with flat faces merged."""
    import subprocess
    import tempfile

    import bmesh

    import linework

    rhino = _rhino()
    if not os.path.isfile(rhino):
        return False, "Reading .skp needs Rhino 7 or later. Or export OBJ, IFC or DXF from SketchUp and import that"
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rhino_skp.py")
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "model.txt")
        command = '"{}" /nosplash /notemplate /runscript="_-RunPythonScript (""{}"")"'.format(rhino, script)
        try:
            subprocess.run(command, env=dict(os.environ, ARTO_SKP_IN=path, ARTO_SKP_OUT=out), timeout=240)
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, "Rhino did not finish: {}".format(error)
        if not os.path.isfile(out):
            return False, "Rhino could not read this file. Open Rhino once to check that it starts"
        loops, faces, skipped = _read_shapes(out)
    if not loops and not faces:
        return False, "The file has no faces or lines"
    obj = _drawing_object(context, path, loops, faces)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    # Rhino hands faces over as triangles and quads; put the flat ones back together.
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bm.normal_update()
    for face in bm.faces:
        face.select = False
    linework.merge_faces(bm)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return True, "Imported {} ({} faces; {} other objects left out)".format(obj.name, len(obj.data.polygons), skipped)


def _drawing_object(context, path, loops, faces):
    """Imported lines and faces, as a group of their own."""
    import bmesh

    import groups

    mesh = bpy.data.meshes.new("Drawing")
    obj = bpy.data.objects.new(os.path.splitext(os.path.basename(path))[0] or "Drawing", mesh)
    context.scene.collection.objects.link(obj)
    obj[groups.PROP_KIND] = groups.KIND_GROUP
    obj.show_name = False
    bm = bmesh.new()
    index = {}

    def vert(point):
        key = (round(point[0], 6), round(point[1], 6), round(point[2], 6))
        found = index.get(key)
        if found is not None:
            return found
        created = bm.verts.new(point)
        index[key] = created
        return created

    bm.verts.ensure_lookup_table()
    for loop in loops:
        made = [vert(point) for point in loop]
        for start, end in zip(made, made[1:]):
            if start != end:
                try:
                    bm.edges.new((start, end))
                except ValueError:
                    pass
    for face in faces:
        made = [vert(point) for point in face]
        unique = []
        for item in made:
            if item not in unique:
                unique.append(item)
        if len(unique) >= 3:
            try:
                bm.faces.new(unique)
            except ValueError:
                pass
        for start, end in getattr(face, "hidden", ()):
            edge = bm.edges.get((vert(start), vert(end))) if vert(start) != vert(end) else None
            if edge is not None:
                edge.smooth = True
                edge.hide = True
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return obj


def export_dxf(context, path):
    objects = [obj for obj in context.view_layer.objects if obj.type == "MESH" and obj.visible_get()]
    if not objects:
        objects = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    lines = ["0", "SECTION", "2", "ENTITIES"]
    count = 0
    import bmesh

    for obj in objects:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.transform(obj.matrix_world)
        faces = list(bm.faces)
        if faces:
            # A 3DFACE has at most four corners: larger faces go as triangles, their inner sides marked
            # invisible.
            bm.normal_update()
            triangles = {}
            if any(len(face.verts) > 4 for face in faces):
                for loops in bm.calc_loop_triangles():
                    triangles.setdefault(loops[0].face, []).append([loop.vert for loop in loops])
            for face in faces:
                if len(face.verts) <= 4:
                    pieces = [(list(face.verts), 0)]
                else:
                    pieces = []
                    for verts in triangles.get(face, []):
                        outline = {frozenset(edge.verts) for edge in face.edges}
                        flags = sum(bit for bit, i, j in ((1, 0, 1), (2, 1, 2), (8, 2, 0))
                                    if frozenset((verts[i], verts[j])) not in outline)
                        pieces.append((verts, flags))
                for verts, flags in pieces:
                    coords = [vert.co.copy() for vert in verts]
                    if len(coords) < 3:
                        continue
                    if len(coords) == 3:
                        coords.append(coords[-1])
                    lines.extend(["0", "3DFACE", "8", "0"])
                    for code, coord in zip((10, 11, 12, 13), coords):
                        lines.extend(
                            [
                                str(code),
                                "{:.6f}".format(coord.x),
                                str(code + 10),
                                "{:.6f}".format(coord.y),
                                str(code + 20),
                                "{:.6f}".format(coord.z),
                            ]
                        )
                    if flags:
                        lines.extend(["70", str(flags)])
                    count += 1
        else:
            for edge in bm.edges:
                a, b = (vert.co for vert in edge.verts)
                lines.extend(
                    [
                        "0",
                        "LINE",
                        "8",
                        "0",
                        "10",
                        "{:.6f}".format(a.x),
                        "20",
                        "{:.6f}".format(a.y),
                        "30",
                        "{:.6f}".format(a.z),
                        "11",
                        "{:.6f}".format(b.x),
                        "21",
                        "{:.6f}".format(b.y),
                        "31",
                        "{:.6f}".format(b.z),
                    ]
                )
                count += 1
        bm.free()
    lines.extend(["0", "ENDSEC", "0", "EOF"])
    if count == 0:
        return False, "Nothing to write"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return True, "Exported {} entities to {}".format(count, os.path.basename(path))


def _obj(operator_name, path):
    operator = getattr(bpy.ops.wm, operator_name, None)
    if operator is None:
        return False, "OBJ translator is not available"
    try:
        result = operator(filepath=path)
    except TypeError:
        result = operator(filepath=path, export_selected_objects=False)
    if "FINISHED" not in result:
        return False, "OBJ did not finish"
    return True, "OBJ " + os.path.basename(path)


def _ensure_ext(path, ext):
    if not path.lower().endswith(ext):
        return path + ext
    return path


class _Exchange(Operator):
    bl_options = {"REGISTER", "UNDO"}
    filepath: StringProperty(subtype="FILE_PATH")
    filename_ext = ""
    filter_glob: StringProperty(default="*", options={"HIDDEN"})

    def invoke(self, context, _event):
        if not self.filepath and self.filename_ext:
            self.filepath = "model" + self.filename_ext
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def _finish(self, context, ok, message):
        context.scene.oform_status = message[:120]
        self.report({"INFO"} if ok else {"ERROR"}, message)
        return {"FINISHED"} if ok else {"CANCELLED"}


@_register
class OFORM_OT_import_dwg(_Exchange):
    bl_idname = "oform.import_dwg"
    bl_label = "Import DWG"
    bl_description = "Import the lines and faces of a DWG drawing as one group. Text and hatches are left out"
    filename_ext = ".dwg"
    filter_glob: StringProperty(default="*.dwg", options={"HIDDEN"})

    def execute(self, context):
        ok, message = import_dwg(context, self.filepath)
        return self._finish(context, ok, message)


@_register
class OFORM_OT_import_skp(_Exchange):
    bl_idname = "oform.import_skp"
    bl_label = "Import SketchUp"
    bl_description = "Import a .skp model as one group. Needs Rhino, which reads it in the background"
    filename_ext = ".skp"
    filter_glob: StringProperty(default="*.skp", options={"HIDDEN"})

    def execute(self, context):
        ok, message = import_skp(context, self.filepath)
        return self._finish(context, ok, message)


@_register
class OFORM_OT_import_obj(_Exchange):
    bl_idname = "oform.import_obj"
    bl_label = "Import OBJ"
    bl_description = "Import a Wavefront .obj mesh"
    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj", options={"HIDDEN"})

    def execute(self, context):
        ok, message = _obj("obj_import", self.filepath)
        return self._finish(context, ok, message)


@_register
class OFORM_OT_export_obj(_Exchange):
    bl_idname = "oform.export_obj"
    bl_label = "Export OBJ"
    bl_description = "Export the model as Wavefront .obj"
    bl_options = {"REGISTER"}
    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj", options={"HIDDEN"})

    def execute(self, context):
        path = _ensure_ext(self.filepath, ".obj")
        ok, message = _obj("obj_export", path)
        return self._finish(context, ok, message)


def export_fbx(context, path):
    """The model and its saved views as FBX, which renderers such as D5 open."""
    import addon_utils

    addon_utils.enable("io_scene_fbx")
    active = context.view_layer.objects.active
    mode = active.mode if active is not None else "OBJECT"
    if mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    try:
        if not any(obj.type == "MESH" and obj.data.polygons for obj in context.scene.objects):
            return False, "No faces to export"
        # Paint is kept as the viewport colour; the FBX writer reads the shader.
        for material in bpy.data.materials:
            tree = material.node_tree
            shader = tree and next((node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
            if shader:
                color = material.diffuse_color
                shader.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
                shader.inputs["Alpha"].default_value = color[3]
        bpy.ops.export_scene.fbx(filepath=path, object_types={"MESH", "CAMERA"}, bake_anim=False)
    except (OSError, RuntimeError) as error:
        return False, "FBX export failed: {}".format(error)
    finally:
        if mode != "OBJECT":
            bpy.ops.object.mode_set(mode=mode)
    return True, "Exported " + os.path.basename(path)


@_register
class OFORM_OT_export_fbx(_Exchange):
    bl_idname = "oform.export_fbx"
    bl_label = "Export FBX"
    bl_description = "Export the model and saved views as FBX, for rendering"
    bl_options = {"REGISTER"}
    filename_ext = ".fbx"
    filter_glob: StringProperty(default="*.fbx", options={"HIDDEN"})

    def execute(self, context):
        ok, message = export_fbx(context, _ensure_ext(self.filepath, ".fbx"))
        return self._finish(context, ok, message)


@_register
class OFORM_OT_import_dxf(_Exchange):
    bl_idname = "oform.import_dxf"
    bl_label = "Import DXF"
    bl_description = "Import ASCII DXF lines, polylines, circles, arcs, and 3D faces"
    filename_ext = ".dxf"
    filter_glob: StringProperty(default="*.dxf", options={"HIDDEN"})

    def execute(self, context):
        ok, message = import_dxf(context, self.filepath)
        return self._finish(context, ok, message)


@_register
class OFORM_OT_export_dxf(_Exchange):
    bl_idname = "oform.export_dxf"
    bl_label = "Export DXF"
    bl_description = "Write mesh faces as DXF 3DFACE entities, or edges as LINE"
    bl_options = {"REGISTER"}
    filename_ext = ".dxf"
    filter_glob: StringProperty(default="*.dxf", options={"HIDDEN"})

    def execute(self, context):
        path = _ensure_ext(self.filepath, ".dxf")
        ok, message = export_dxf(context, path)
        return self._finish(context, ok, message)


def register():
    for cls in _CLASSES:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
