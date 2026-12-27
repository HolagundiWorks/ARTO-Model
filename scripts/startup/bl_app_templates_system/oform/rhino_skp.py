# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Run inside Rhino, not ARTO Model: write a SketchUp file's faces and lines for ARTO Model to read.

ARTO_SKP_IN is the .skp file and ARTO_SKP_OUT the file to write, in the form arto-dwg writes: a
"U <units> <objects left out>" line, then "F x y z ..." faces and "L closed x y z ..." lines, in metres.
"""

import os

import Rhino

LINES = []
SKIPPED = [0]


def numbers(points, scale):
    return " ".join("{:.6f} {:.6f} {:.6f}".format(p.X * scale, p.Y * scale, p.Z * scale) for p in points)


def add_mesh(mesh, move, scale):
    mesh = mesh.DuplicateMesh()
    mesh.Transform(move)
    for index in range(mesh.Faces.Count):
        face = mesh.Faces[index]
        corners = [face.A, face.B, face.C] + ([face.D] if face.IsQuad else [])
        LINES.append("F " + numbers([mesh.Vertices.Point3dAt(i) for i in corners], scale))


def add(doc, thing, move, scale, depth):
    geometry = thing.Geometry
    if isinstance(thing, Rhino.DocObjects.InstanceObject):
        if depth < 16:
            placed = move * thing.InstanceXform
            for child in thing.InstanceDefinition.GetObjects():
                add(doc, child, placed, scale, depth + 1)
    elif isinstance(geometry, Rhino.Geometry.Mesh):
        add_mesh(geometry, move, scale)
    elif isinstance(geometry, (Rhino.Geometry.Brep, Rhino.Geometry.Extrusion)):
        brep = geometry if isinstance(geometry, Rhino.Geometry.Brep) else geometry.ToBrep()
        for mesh in Rhino.Geometry.Mesh.CreateFromBrep(brep, Rhino.Geometry.MeshingParameters.Default) or []:
            add_mesh(mesh, move, scale)
    elif isinstance(geometry, Rhino.Geometry.Curve):
        curve = geometry.DuplicateCurve()
        curve.Transform(move)
        if curve.IsLinear():
            points = [curve.PointAtStart, curve.PointAtEnd]
        else:
            points = [curve.PointAt(t) for t in curve.DivideByCount(48, True)]
            if curve.IsClosed:
                points.append(points[0])
        LINES.append("L 0 " + numbers(points, scale))
    else:
        SKIPPED[0] += 1


def main():
    doc = Rhino.RhinoDoc.ActiveDoc
    doc.ModelUnitSystem = Rhino.UnitSystem.Meters
    try:
        # The command, not doc.Import, which stops at a dialog for SketchUp files.
        if not Rhino.RhinoApp.RunScript("_-Import \"{}\" _Enter".format(os.environ["ARTO_SKP_IN"]), False):
            return
        scale = Rhino.RhinoMath.UnitScale(doc.ModelUnitSystem, Rhino.UnitSystem.Meters)
        for thing in doc.Objects:
            add(doc, thing, Rhino.Geometry.Transform.Identity, scale, 0)
        with open(os.environ["ARTO_SKP_OUT"], "w") as handle:
            handle.write("U Meters {}\n".format(SKIPPED[0]))
            handle.write("\n".join(LINES))
    finally:
        doc.Modified = False
        Rhino.RhinoApp.Exit()


main()
