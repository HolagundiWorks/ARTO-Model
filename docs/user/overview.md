# ARTO Model user overview

ARTO Model is the 3D modelling application in the **ARTO** apps. It is built for focused solid modelling: draw on faces, push and pull, measure as you go.

It follows SketchUp's layout, tools and keys. There is nothing for sculpting, rendering or animation.

ARTO Model is **not** affiliated with the Blender Foundation or Trimble. It does not use SketchUp files, icons, or artwork.

## The window

ARTO Model opens a model ready to draw in.

- **Menus:** File, Edit, View, Camera, Draw, Tools, Window, Help.
- **Top left:** the tools, as a strip of five groups: Select, Draw, Modify, Construction and Camera. Point at a group
  to open its pane; its icon shows the tool in use.
- **Top right:** Entity Info and Tips. Point at an icon to open its pane; Entity Info stays open while something is
  selected with the Select tool.
- **Bottom:** what the tool expects, the model unit, and Measurements.
- **Right-click:** the Entity menu (Erase, Hide, Make Component, Make Group, Edit Group, Explode, Reverse Faces,
  Zoom Extents).
- **View:** light only, a white canvas with the red, green and blue axes and no ground grid.

Middle mouse orbits, Shift+middle mouse pans and the wheel zooms.

A face with an opening in it, such as a wall with a window, selects, paints, measures and pushes as one surface.

- **Materials** (top right): sixteen building materials. Pick one, then click faces.
- **Solid Tools:** click one group, Shift+click another, then Union, Subtract, Intersect, Trim or Outer Shell. The
  first is the one kept.
- **Edges and Faces** (left strip, Edit menu and right-click): Intersect Faces, Weld Edges, Explode Curve, Make Faces,
  Erase Stray Lines, which deletes every line that bounds no face, and Merge Faces, which turns flat triangulated
  areas back into single faces.
- **Follow Me** (J): click the path (edges, Shift to add, or a face for its outline), then the profile face. The
  profile stays where you drew it and the corners are mitred.

## Tools and shortcuts

Defaults follow [SketchUp’s keyboard shortcuts](https://help.sketchup.com/en/default-keyboard-shortcuts) where ARTO Model implements the tool.

| Tool | Key |
| --- | --- |
| Select | Space |
| Eraser | E |
| Paint | B |
| Line | L |
| Freehand | Shift+L |
| Arc | A |
| Rectangle | R |
| Circle | C |
| Polygon | N |
| Push/Pull | P |
| Follow Me | J |
| Offset | F |
| Move | M |
| Rotate | Q |
| Scale | S |
| Tape Measure | T |
| Protractor | X |
| Back Edges | K |
| Orbit | O |
| Pan | H |
| Zoom | Z |
| Zoom Extents | Shift+Z |
| Make Component | G |
| Make Group | Ctrl+G |
| Delete | Delete |
| Select All / None | Ctrl+A / Ctrl+T |
| Cut / Copy / Paste in place | Ctrl+X / Ctrl+C / Ctrl+V |
| Undo / Redo / Save | Ctrl+Z / Ctrl+Y / Ctrl+S |

**Groups and components**

- Select geometry, then **G** (component) or **Ctrl+G** (group).  
- Click a group or component to select it; **Move** / **Rotate** / **Scale** transform the whole entity.  
- **Double-click** a group or component to edit inside it.
- **Esc** cancels the active command: clears in-progress points/VCB first, then selection / group edit, then returns to Select.
- **Edit → Group → Explode** merges the selection into the current context.
- Components share a mesh definition; **Instance Component** places another linked copy.

**Selection**

- **Click** takes a corner or edge when the pointer is near one, otherwise the face. A group or component is taken whole.
- **Double-click** takes the face and its edges.
- **Triple-click** takes everything connected.
- **Shift** or Ctrl adds to the selection, and Shift+click on something selected removes it.
- **Drag** a box: left to right takes what is wholly inside it, right to left (dashed) takes what it touches.
- Delete erases the selection.
- Snap labels (Origin, Endpoint, Midpoint, On Edge, On Face, On Red / Green / Blue Axis) show while selecting and
  drawing. Corners and edges hidden behind a face are not picked.

**Mouse** — Click, move and click, or press, drag and let go: both work in the drawing and editing tools. Move, Rotate
and Scale show the result while the cursor moves. The wheel zooms towards the cursor and orbit turns about what is
under it.

**Drawing** — Lines that close a loop make a face, and the run of lines ends there. A line ending on an edge, or
crossing one, splits it, so a line across a face divides it.

**Solids** — Select two closed solids and use **Tools → Solid Tools**: Trim, Union, Subtract, Intersect, Outer Shell
and Inspect. A Boolean that fails leaves both solids as they were.

**Modifiers (SketchUp-style)**

- Move / Push/Pull: **Ctrl** copies  
- Eraser: hold and drag across edges; **Ctrl** softens edges, **Shift** hides edges. Erasing an edge between two faces in
  one plane joins them; erasing any other edge removes its faces  
- Tape Measure: **Ctrl** on the second click creates a construction guide  
- Protractor: **Ctrl** on the third click creates guide lines  
- Polygon: type `8s` then Enter to set side count before picking the radius  

Arrow keys during a tool lock axes: Right = X (red), Left = Y (green), Up = Z (blue), Down = parallel to the inferred edge. Hold **Shift** to lock the current inference. Type a length and press Enter; after Line, Move or Push/Pull you can type again to change it. Rectangle accepts `width, depth`. Circle accepts a segment count such as `24s`, then a radius.

**Units** — **Window → Units** sets the model unit for bare numbers and VCB display (`m`, `mm`, `cm`, `ft`, `in`). Typed lengths always accept mixed units: `10'` (feet), `6"` (inches), `5'6"` (feet+inches), `100mm`, `30cm`, `2.5m`. Geometry is stored in metres internally.

**Copy arrays (SketchUp power workflow)** — Move or Rotate, tap **Ctrl** to copy, place the first copy, then type `5x` (external) or `3/` (internal) and Enter. You can retype another count before switching tools. This works for groups and for faces and lines.

**Push/Pull** — **Double-click** a face to repeat the last extrusion distance. Extruding a lone face builds a closed solid (bottom + sides + top). Pushing a face drawn on another face into a solid chops a pocket; push through the thickness to punch an opening.

**Offset** — Click a face, then move inside or outside it: every edge is offset by the distance from the nearest one.
Click or type the distance.

**More keys** — `U` / `Shift+U` unhide last / all · `Ctrl+H` hide · `Ctrl+Shift+H` hide the rest of the model · `Y`
reverse faces · `Ctrl+Shift+G` delete guides · `Ctrl+Shift+X` face style · `W` zoom window · `[` previous view.

The [SketchUp case study](sketchup-case-study.md) records the research behind these.

## Inference and working planes

Starting a draw on a face locks that face as the **working plane**; further points stay on the plane unless you lock an axis or pick a stronger snap. Snaps include endpoint, midpoint, on edge, on face, from-point alignments, and axis / parallel locks. Inference guides and snap labels appear while drawing. Drawing a closed shape on a face splits that face so the inner face can be pushed or pulled.

## Files

| Format | Role |
| --- | --- |
| `.blend` | Save and open |
| OBJ, DXF, IFC4 (`.ifc`, `.ifczip`) | Import and export from the File menu |
| SketchUp `.skp` | Import only, if Rhino 7 or later is installed: Rhino opens in the background to read it. Faces and lines come in as one group, without materials, groups or components. Without Rhino, export OBJ, IFC or DXF from SketchUp |
| DWG | Import only: lines and faces, blocks expanded, as one group. Text, dimensions, hatches and 3D solids are left out. Needs the .NET 10 runtime |

## More documentation

- [Documentation index](../README.md)  
- [Windows build](../build/windows.md)  
- [Licensing / attribution](../licensing/attribution.md)  
