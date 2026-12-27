// SPDX-FileCopyrightText: 2026 ARTO Model Authors
// SPDX-License-Identifier: GPL-2.0-or-later
//
// arto-dwg <drawing.dwg> <out.txt>
// Writes model space as lines ("L closed x y z ...") and faces ("F x y z ..."), in metres, blocks expanded.
// The first line is "U <units> <lines skipped>". Text, dimensions, hatches and 3D solids are not read.

using System.Globalization;
using ACadSharp;
using ACadSharp.Entities;
using ACadSharp.IO;
using CSMath;

if (args.Length != 2) { Console.Error.WriteLine("Use: arto-dwg <drawing.dwg> <out.txt>"); return 2; }
try
{
    var document = DwgReader.Read(args[0], null);
    var units = document.Header.InsUnits.ToString();
    var metres = units switch { "Inches" => 0.0254, "Feet" => 0.3048, "Centimeters" => 0.01, "Meters" => 1.0, _ => 0.001 };
    var writer = new Flatten(metres);
    foreach (var entity in document.Entities) writer.Add(entity, Frame.Identity, 0);
    using var file = new StreamWriter(args[1]);
    file.WriteLine($"U {units} {writer.Skipped}");
    writer.Write(file);
    return 0;
}
catch (Exception exception)
{
    Console.Error.WriteLine("This DWG cannot be read. " + exception.Message);
    return 1;
}

/// <summary>Where a point of a block or a tilted object lands in the drawing.</summary>
record Frame(XYZ X, XYZ Y, XYZ Z, XYZ Origin)
{
    public static readonly Frame Identity = new(new(1, 0, 0), new(0, 1, 0), new(0, 0, 1), new(0, 0, 0));
    public XYZ Turn(XYZ p) => new(X.X * p.X + Y.X * p.Y + Z.X * p.Z, X.Y * p.X + Y.Y * p.Y + Z.Y * p.Z, X.Z * p.X + Y.Z * p.Y + Z.Z * p.Z);
    public XYZ At(XYZ p) { var t = Turn(p); return new(t.X + Origin.X, t.Y + Origin.Y, t.Z + Origin.Z); }
    public Frame Then(Frame inner) => new(Turn(inner.X), Turn(inner.Y), Turn(inner.Z), At(inner.Origin));

    /// <summary>The axes of an object drawn in a plane with this normal (AutoCAD's arbitrary axis rule).</summary>
    public static Frame Plane(XYZ n)
    {
        var length = Math.Sqrt(n.X * n.X + n.Y * n.Y + n.Z * n.Z);
        if (length < 1e-12) return Identity;
        n = new(n.X / length, n.Y / length, n.Z / length);
        var x = Math.Abs(n.X) < 1.0 / 64 && Math.Abs(n.Y) < 1.0 / 64 ? new XYZ(n.Z, 0, -n.X) : new XYZ(-n.Y, n.X, 0);
        var size = Math.Sqrt(x.X * x.X + x.Y * x.Y + x.Z * x.Z);
        x = new(x.X / size, x.Y / size, x.Z / size);
        var y = new XYZ(n.Y * x.Z - n.Z * x.Y, n.Z * x.X - n.X * x.Z, n.X * x.Y - n.Y * x.X);
        return new(x, y, n, new(0, 0, 0));
    }
}

class Flatten(double metres)
{
    private const int Limit = 2_000_000;
    private readonly List<(char Kind, bool Closed, List<XYZ> Points)> shapes = new();
    private int count;
    public int Skipped;

    public void Add(Entity source, Frame frame, int depth)
    {
        if (source.IsInvisible) return;
        if (++count > Limit) throw new InvalidDataException("The drawing has too many objects.");
        switch (source)
        {
            case Line line:
                Line(frame, false, [line.StartPoint, line.EndPoint]);
                break;
            case Arc arc when arc.Radius > 0:
                var sweep = arc.EndAngle - arc.StartAngle;
                if (sweep <= 0) sweep += Math.Tau;
                Line(frame.Then(Frame.Plane(arc.Normal)), false, Round(arc.Center, arc.Radius, arc.StartAngle, sweep));
                break;
            case Circle circle when circle.Radius > 0:
                var round = Round(circle.Center, circle.Radius, 0, Math.Tau);
                round.RemoveAt(round.Count - 1);
                Line(frame.Then(Frame.Plane(circle.Normal)), true, round);
                break;
            case LwPolyline light:
                Line(frame.Then(Frame.Plane(light.Normal)), false,
                    Bulged(light.Vertices.Select(v => (new XYZ(v.Location.X, v.Location.Y, light.Elevation), v.Bulge)).ToList(), light.IsClosed));
                break;
            case Polyline2D heavy:
                Line(frame.Then(Frame.Plane(heavy.Normal)), false,
                    Bulged(heavy.Vertices.Select(v => (new XYZ(v.Location.X, v.Location.Y, heavy.Elevation), v.Bulge)).ToList(), heavy.IsClosed));
                break;
            case Polyline3D spatial:
                Line(frame, spatial.IsClosed, spatial.Vertices.Select(v => (XYZ)v.Location).ToList());
                break;
            case Ellipse ellipse when ellipse.RadiusRatio > 0:
                var run = ellipse.EndParameter - ellipse.StartParameter;
                if (run <= 0) run += Math.Tau;
                var major = ellipse.MajorAxisEndPoint;
                var side = Frame.Plane(ellipse.Normal).Z;
                var minor = new XYZ((side.Y * major.Z - side.Z * major.Y) * ellipse.RadiusRatio,
                    (side.Z * major.X - side.X * major.Z) * ellipse.RadiusRatio, (side.X * major.Y - side.Y * major.X) * ellipse.RadiusRatio);
                var steps = Math.Max(8, (int)Math.Ceiling(run / Math.Tau * 48));
                Line(frame, false, Enumerable.Range(0, steps + 1).Select(i =>
                {
                    var t = ellipse.StartParameter + run * i / steps;
                    return new XYZ(ellipse.Center.X + major.X * Math.Cos(t) + minor.X * Math.Sin(t),
                        ellipse.Center.Y + major.Y * Math.Cos(t) + minor.Y * Math.Sin(t),
                        ellipse.Center.Z + major.Z * Math.Cos(t) + minor.Z * Math.Sin(t));
                }).ToList());
                break;
            case Spline spline when spline.TryPolygonalVertexes(128, out var curve):
                Line(frame, false, curve.ToList());
                break;
            case Face3D face:
                Face(frame, [face.FirstCorner, face.SecondCorner, face.ThirdCorner, face.FourthCorner]);
                break;
            case Mesh mesh:
                foreach (var corners in mesh.Faces) Face(frame, corners.Select(i => mesh.Vertices[i]).ToList());
                break;
            case Insert insert when insert.Block is not null && depth < 16:
                var cos = Math.Cos(insert.Rotation);
                var sin = Math.Sin(insert.Rotation);
                var plane = frame.Then(Frame.Plane(insert.Normal));
                var basis = insert.Block.BlockEntity.BasePoint;
                var columns = Math.Clamp((int)insert.ColumnCount, 1, 100);
                var rows = Math.Clamp((int)insert.RowCount, 1, 100);
                for (var row = 0; row < rows; row++)
                    for (var column = 0; column < columns; column++)
                    {
                        double x = column * insert.ColumnSpacing, y = row * insert.RowSpacing;
                        var at = insert.InsertPoint;
                        var placed = plane.Then(new Frame(
                            new(cos * insert.XScale, sin * insert.XScale, 0), new(-sin * insert.YScale, cos * insert.YScale, 0),
                            new(0, 0, insert.ZScale), new(at.X + x * cos - y * sin, at.Y + x * sin + y * cos, at.Z)))
                            .Then(Frame.Identity with { Origin = new(-basis.X, -basis.Y, -basis.Z) });
                        foreach (var child in insert.Block.Entities) Add(child, placed, depth + 1);
                    }
                break;
            default:
                Skipped++;
                break;
        }
    }

    private static List<XYZ> Round(XYZ centre, double radius, double from, double sweep)
    {
        var steps = Math.Max(2, (int)Math.Ceiling(sweep / Math.Tau * 48));
        return Enumerable.Range(0, steps + 1).Select(i => from + sweep * i / steps)
            .Select(a => new XYZ(centre.X + radius * Math.Cos(a), centre.Y + radius * Math.Sin(a), centre.Z)).ToList();
    }

    /// <summary>A polyline's points, with each bulged side drawn as its arc.</summary>
    private static List<XYZ> Bulged(List<(XYZ At, double Bulge)> vertices, bool closed)
    {
        var points = new List<XYZ>();
        var sides = closed ? vertices.Count : vertices.Count - 1;
        for (var i = 0; i < sides; i++)
        {
            var (a, bulge) = vertices[i];
            var b = vertices[(i + 1) % vertices.Count].At;
            points.Add(a);
            if (Math.Abs(bulge) < 1e-9) continue;
            double dx = b.X - a.X, dy = b.Y - a.Y, turn = 4 * Math.Atan(bulge);
            var to = (1 - bulge * bulge) / (4 * bulge);
            double cx = (a.X + b.X) / 2 - dy * to, cy = (a.Y + b.Y) / 2 + dx * to;
            var radius = Math.Sqrt((a.X - cx) * (a.X - cx) + (a.Y - cy) * (a.Y - cy));
            var from = Math.Atan2(a.Y - cy, a.X - cx);
            var steps = Math.Max(2, (int)Math.Ceiling(Math.Abs(turn) / Math.Tau * 48));
            for (var k = 1; k < steps; k++)
                points.Add(new(cx + radius * Math.Cos(from + turn * k / steps), cy + radius * Math.Sin(from + turn * k / steps), a.Z));
        }
        if (vertices.Count > 0) points.Add(vertices[closed ? 0 : vertices.Count - 1].At);
        return points;
    }

    private void Line(Frame frame, bool closed, List<XYZ> points)
    {
        if (points.Count < 2) return;
        shapes.Add(('L', closed, points.Select(frame.At).ToList()));
    }

    private void Face(Frame frame, List<XYZ> points)
    {
        if (points.Count >= 3) shapes.Add(('F', true, points.Select(frame.At).ToList()));
    }

    public void Write(TextWriter file)
    {
        // Survey coordinates are too far out to model at; bring such a drawing to the origin.
        var all = shapes.SelectMany(s => s.Points).ToList();
        double x = 0, y = 0;
        if (all.Count > 0 && all.Max(p => Math.Max(Math.Abs(p.X), Math.Abs(p.Y))) * metres > 10_000)
            (x, y) = (all.Min(p => p.X), all.Min(p => p.Y));
        foreach (var (kind, closed, points) in shapes)
        {
            file.Write(kind == 'L' ? (closed ? "L 1" : "L 0") : "F");
            foreach (var p in points)
                file.Write(string.Create(CultureInfo.InvariantCulture, $" {(p.X - x) * metres:0.######} {(p.Y - y) * metres:0.######} {p.Z * metres:0.######}"));
            file.WriteLine();
        }
    }
}
