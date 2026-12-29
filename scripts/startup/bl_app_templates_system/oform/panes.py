# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Side panes as ARTO Draft draws them: a floating strip of icons at each side of the canvas, and one pane beside it.

The strip at the left holds the tools, in SketchUp's groups; the one at the right holds Entity Info and Tips. A pane
opens while the pointer is on its strip, stays while the pointer is on either, and closes a moment after it leaves.
Entity Info stays open while something is selected with the Select tool. The running tool passes its events to
``event``, so a click on a pane never reaches the drawing.
"""

import time

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

# (pane, title) from top to bottom of the right strip.
SECTIONS = (
    ("info", "Entity Info"),
    ("materials", "Materials"),
    ("tags", "Tags"),
    ("views", "Saved Views"),
    ("tips", "Tips"),
)
# The left strip: a title for each run of tools in the Large Tool Set (ui._LARGE_TOOL_SET).
TOOL_SECTIONS = ("Select", "Draw", "Modify", "Construction", "Camera")
_SOLIDS = (
    ("oform.boolean_trim", "Trim"),
    ("oform.boolean_union", "Union"),
    ("oform.boolean_subtract", "Subtract"),
    ("oform.boolean_intersect", "Intersect"),
    ("oform.boolean_outer_shell", "Outer Shell"),
    ("oform.solid_inspect", "Inspect"),
)
_LINEWORK = (
    ("oform.intersect_faces", "Intersect"),
    ("oform.weld_edges", "Weld Edges"),
    ("oform.explode_curve", "Explode Curve"),
    ("oform.make_faces", "Make Faces"),
    ("oform.erase_stray", "Erase Stray"),
    ("oform.merge_faces", "Merge Faces"),
)
# Names too long for half a pane.
_SHORT = {"oform.make_component": "Component"}
# ARTO Draft's sizes at 100% display scale.
_STRIP, _ICON, _WIDTH, _TOP, _MARGIN, _GAP, _ROW, _LINE = 32, 24, 248, 36, 8, 4, 24, 18
_DELAY = 0.4

_GROUND = (1.0, 1.0, 1.0, 0.72)
_BORDER = (0.75, 0.75, 0.75, 1.0)
_HOVER = (0.91, 0.91, 0.91, 1.0)
_MARK = (0.82, 0.89, 1.0, 1.0)
_INK = (0.086, 0.086, 0.086, 1.0)
_QUIET = (0.32, 0.32, 0.32, 1.0)
_BLUE = (0.0, 0.263, 0.808, 1.0)

# What the Tips pane says about each tool.
_TIPS = {
    'oform.tool_select': (
        'Click = entity · Double = related · Triple = connected',
        'Alt+1/2/3 · Shift extends · drag for window select',
    ),
    'oform.tool_line': (
        'Click endpoints. Type a length and press Enter.',
        'Arrows lock axes · Shift locks inference · Esc cancels',
    ),
    'oform.tool_move': (
        'Base point → destination. Ctrl toggles copy.',
        'After a copy: type 5x (external) or 3/ (internal) + Enter',
    ),
    'oform.tool_rotate': (
        'Center → reference → destination. Ctrl copies.',
        'After a copy: 8x or 6/ for circular arrays',
    ),
    'oform.tool_push_pull': (
        'Click face, move or type distance. Ctrl copies face.',
        'Double-click another face to repeat the last distance',
    ),
    'oform.tool_rectangle': (
        'Two corners on the working plane.',
        'Type width,depth (e.g. 4,6) then Enter',
    ),
    'oform.tool_circle': (
        'Center then radius. Type 24s for segments first.',
        'Shift locks inference · arrows lock axes',
    ),
    'oform.tool_tape': (
        'Measure between points. Ctrl+second click = guide.',
        'Edit → Delete Guides clears all guides',
    ),
    'oform.tool_eraser': (
        'Click or drag over edges/faces to erase.',
        'Ctrl softens · Shift hides edges',
    ),
}

_SIDES = ("left", "right")
_open = {side: "" for side in _SIDES}  # The pane the pointer opened.
_left_at = {side: 0.0 for side in _SIDES}  # When the pointer left, while the pane waits to close.
_hot = ""  # The button under the pointer.
_pressed = None  # The button pressed, "" for a press elsewhere on a pane, None when the mouse is up.
_textures = {}
_handles = []


def _scale():
    return bpy.context.preferences.system.ui_scale


def _inside(rect, x, y):
    return rect is not None and rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]


def _redraw():
    screen = bpy.context.screen
    for area in (screen.areas if screen else ()):
        if area.type == "VIEW_3D":
            area.tag_redraw()


def _selected(context):
    """Something is selected while the Select tool runs."""
    import groups

    if getattr(context.scene, "oform_tool", "") != "oform.tool_select":
        return False
    if groups.get_entity(context) is not None:
        return True
    obj = groups.context_object(context, create=False)
    return bool(obj is not None and obj.type == "MESH" and obj.mode == "EDIT" and obj.data.count_selected_items()[0])


def tool_groups():
    """(title, ((tool, label), ...)) for each section of the left strip."""
    import ui

    groups, run = [], []
    for item in (*ui._LARGE_TOOL_SET, None):
        if item is not None:
            run.append(item)
        elif run:
            groups.append(tuple(run))
            run = []
    return tuple(zip(TOOL_SECTIONS, groups)) + (("Solid Tools", _SOLIDS), ("Edges and Faces", _LINEWORK))


def current(context, side="right"):
    """The pane on show on a side, or nothing."""
    if _open[side] or side == "left":
        return _open[side]
    if getattr(context.scene, "oform_tool", "") == "oform.tool_paint":
        return "materials"
    return "info" if _selected(context) else ""


def strip(region, side="right"):
    """A strip's rectangle and each icon's, in region pixels."""
    s = _scale()
    names = tuple(title for title, _group in tool_groups()) if side == "left" else tuple(name for name, _title in SECTIONS)
    x0 = _MARGIN * s if side == "left" else region.width - (_MARGIN + _STRIP) * s
    top = region.height - _TOP * s
    height = (8 + len(names) * _ICON + (len(names) - 1) * 2) * s
    frame = (x0, top - height, x0 + _STRIP * s, top)
    icons = []
    y = top - 4 * s
    for name in names:
        icons.append((name, (frame[0] + 4 * s, y - _ICON * s, frame[2] - 4 * s, y)))
        y -= (_ICON + 2) * s
    return frame, icons


def _wrap(text, width, size):
    blf.size(0, size)
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if line and blf.dimensions(0, trial)[0] > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def _info(context):
    import groups
    import solids

    obj = groups.context_object(context, create=False)
    entity = groups.get_entity(context)
    lines = ["Context: " + (obj.name if obj else "—")]
    second = groups.get_second(context)
    if second is not None:
        lines.append("2 solids selected; with " + second.name)
    elif len(groups.get_entities(context)) > 2:
        lines.append("{} groups selected".format(len(groups.get_entities(context))))
    if entity is not None:
        lines += ["Entity: " + entity.name, "Kind: " + groups.kind_of(entity)]
        if entity.type == "MESH":
            lines.append("Solid: " + ("yes" if solids.object_is_solid(entity) else "no"))
    elif obj is not None and obj.type == "MESH" and obj.mode == "EDIT":
        import bmesh

        bm = bmesh.from_edit_mesh(obj.data)
        import geom

        # Faces joined by hidden seams count as the one surface they look like.
        faces, counted = [], set()
        for face in bm.faces:
            if face.select and face not in counted:
                parts = geom.surface(face)
                counted.update(parts)
                faces.append(parts)
        edges = [e for e in bm.edges if e.select and not geom.is_seam(e)]
        lines.append("Faces {} · Edges {} · Points {}".format(len(faces), len(edges), sum(v.select for v in bm.verts)))
        if len(faces) == 1:
            lines.append("Area: {:.3f} m²".format(sum(part.calc_area() for part in faces[0])))
        if len(edges) == 1:
            lines.append("Length: {:.3f} m".format(edges[0].calc_length()))
    buttons = (("Make Group", "make_group"), ("Explode", "explode"), ("Edit Group", "enter_group"),
               ("Close Group", "exit_group"), ("Hide Rest of Model", "hide_rest"))
    return lines, buttons


def _tags(context):
    import scene_tools

    buttons = []
    for name in scene_tools.tags(context.scene):
        buttons += [(name, "tag:toggle:" + name), ("Tag selection", "tag:set:" + name)]
    buttons += [("New Tag…", "tag:new:"), ("Untag", "tag:set:")]
    return ("Blue is shown. Click a name to hide or show it.",), tuple(buttons)


def _views(context):
    import scene_tools

    buttons = []
    for obj in scene_tools.views(context.scene):
        buttons += [(obj.name, "view:go:" + obj.name), ("Delete", "view:delete:" + obj.name)]
    buttons.append(("Save View", "view:save:"))
    return ("Keeps the view and the hidden tags.",), tuple(buttons)


def _tips(context):
    import ui

    active = ui._active_tool(context)
    lines = [dict(ui._TOOLS).get(active, "Select")]
    lines += list(_TIPS.get(active, ("See Help for shortcuts",)))
    return lines, ()


def body(context, region, side="right"):
    """The open pane: its rectangle, lines of text and buttons. None when no pane is open."""
    name = current(context, side)
    if not name:
        return None
    s = _scale()
    frame, _icons = strip(region, side)
    left = frame[2] + _GAP * s if side == "left" else frame[0] - (_GAP + _WIDTH) * s
    right = left + _WIDTH * s
    top = frame[3]
    if side == "left":
        title, texts, buttons = name, (), tuple((_SHORT.get(op, label), op) for op, label in dict(tool_groups())[name])
    else:
        title = dict(SECTIONS)[name]
        if name == "materials":
            import materials

            texts = ("Pick one, then click a face.",)
            buttons = tuple((label, "material:" + label) for label in materials.BY_NAME)
        elif name == "tags":
            texts, buttons = _tags(context)
        elif name == "views":
            texts, buttons = _views(context)
        else:
            texts, buttons = _info(context) if name == "info" else _tips(context)
    size = 11 * s
    y = top - _ROW * s
    rows = [(title, left + 8 * s, y + 7 * s, _BLUE, size * 1.05)]
    for text in texts:
        for line in _wrap(text, (_WIDTH - 16) * s, size):
            y -= _LINE * s
            rows.append((line, left + 8 * s, y + 5 * s, _INK if name == "info" else _QUIET, size))
    placed = []
    y -= _GAP * s
    half = (_WIDTH - 8 * 2 - _GAP) / 2 * s
    for index, (label, op) in enumerate(buttons):
        column = index % 2
        if column == 0:
            y -= (_ROW + _GAP) * s
        x = left + 8 * s + column * (half + _GAP * s)
        # Entity Info fills an odd last row; the tools keep to their two columns.
        wide = side == "right" and name == "info" and column == 0 and index == len(buttons) - 1
        placed.append((label, op, (x, y, right - 8 * s if wide else x + half, y + _ROW * s)))
    return (left, y - 8 * s, right, top), rows, placed


def _rounded(rect, color, radius):
    import math

    x0, y0, x1, y1 = rect
    r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    points = []
    for cx, cy, start in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for step in range(5):
            angle = math.radians(start + step * 22.5)
            points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    shader.uniform_float("color", color)
    batch_for_shader(shader, "TRI_STRIP", {"pos": _zigzag(points)}).draw(shader)


def _zigzag(points):
    """A convex outline as a triangle strip."""
    ordered, low, high = [points[0]], 1, len(points) - 1
    while low <= high:
        ordered.append(points[low])
        low += 1
        if low <= high:
            ordered.append(points[high])
            high -= 1
    return ordered


def _floating(rect, ground=_GROUND, radius=8):
    s = _scale()
    _rounded(rect, _BORDER, radius * s)
    _rounded((rect[0] + s, rect[1] + s, rect[2] - s, rect[3] - s), ground, (radius - 1) * s)


def _text(text, x, y, color, size):
    blf.size(0, size)
    blf.color(0, *color)
    blf.position(0, x, y, 0)
    blf.draw(0, text)


def _texture(idname):
    """A tool's glyph as a texture, or None."""
    if idname not in _textures:
        import ui

        _textures[idname] = None
        if ui._tool_icon_value(idname):
            preview = ui._TOOL_PREVIEWS[idname.replace(".", "_")]
            width, height = preview.image_size
            if width and height:
                pixels = gpu.types.Buffer("FLOAT", width * height * 4, preview.image_pixels_float[:])
                _textures[idname] = gpu.types.GPUTexture((width, height), format="RGBA16F", data=pixels)
    return _textures[idname]


def _glyph(idname, x, y, size):
    """Draw a tool's glyph with its lower left corner at x, y."""
    texture = _texture(idname)
    if texture is None:
        return
    shader = gpu.shader.from_builtin("IMAGE")
    shader.uniform_sampler("image", texture)
    corners = ((x, y), (x + size, y), (x + size, y + size), (x, y + size))
    batch_for_shader(shader, "TRI_FAN", {"pos": corners, "texCoord": ((0, 0), (1, 0), (1, 1), (0, 1))}).draw(shader)


def _lines_icon(rect):
    """Two crossing lines, for the Edges and Faces section."""
    s = _scale()
    x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    shader.uniform_float("color", _INK)
    points = ((x - 7 * s, y - 5 * s), (x + 7 * s, y + 5 * s), (x - 5 * s, y + 7 * s), (x + 3 * s, y - 7 * s))
    batch_for_shader(shader, "LINES", {"pos": points}).draw(shader)


def _icon(section, rect, color):
    """A list for Entity Info, swatches for Materials, a question mark for Tips."""
    s = _scale()
    x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    if section == "materials":
        import materials

        for index, label in enumerate(("Brick", "Grass", "Teak wood", "Water")):
            left, low = x + (index % 2) * 8 * s - 7 * s, y - (index // 2) * 8 * s
            _rounded((left, low, left + 6 * s, low + 6 * s), materials.BY_NAME[label][0] + (1.0,), s)
        return
    if section == "tags":
        # A luggage label.
        shader = gpu.shader.from_builtin("UNIFORM_COLOR")
        shader.uniform_float("color", color)
        outline = ((-7, -5), (2, -5), (7, 0), (2, 5), (-7, 5))
        points = [(x + px * s, y + py * s) for px, py in outline]
        batch_for_shader(shader, "LINE_LOOP", {"pos": points}).draw(shader)
        _rounded((x + 1 * s, y - 1 * s, x + 3 * s, y + 1 * s), color, s)
        return
    if section == "views":
        # A camera.
        _rounded((x - 7 * s, y - 5 * s, x + 7 * s, y + 4 * s), color, 2 * s)
        _rounded((x - 3 * s, y + 3 * s, x + 2 * s, y + 6 * s), color, s)
        _rounded((x - 3 * s, y - 3 * s, x + 3 * s, y + 2 * s), _GROUND[:3] + (1.0,), 3 * s)
        return
    if section == "tips":
        blf.size(0, 15 * s)
        width, height = blf.dimensions(0, "?")
        _text("?", x - width / 2, y - height / 2, color, 15 * s)
        return
    for row in (-5, 0, 5):
        _rounded((x - 7 * s, y + (row - 1) * s, x - 5 * s, y + (row + 1) * s), color, s)
        _rounded((x - 3 * s, y + (row - 1) * s, x + 7 * s, y + (row + 1) * s), color, s)


def _draw_side(context, region, side, active):
    s = _scale()
    frame, icons = strip(region, side)
    _floating(frame)
    name = current(context, side)
    groups = dict(tool_groups()) if side == "left" else {}
    for section, rect in icons:
        if side == "left":
            tools = [op for op, _label in groups[section]]
            # The group in use shows the running tool's glyph, and is marked.
            if active in tools:
                _rounded(rect, _MARK, 4 * s)
            elif section == name:
                _rounded(rect, _HOVER, 4 * s)
            gpu.state.blend_set("ALPHA")
            if section == "Edges and Faces":
                _lines_icon(rect)
            else:
                _glyph(active if active in tools else tools[0], rect[0] + 2 * s, rect[1] + 2 * s, 20 * s)
        else:
            if section == name:
                _rounded(rect, _MARK, 4 * s)
            _icon(section, rect, _BLUE if section == name else _INK)
    shown = body(context, region, side)
    if not shown:
        return
    rect, rows, buttons = shown
    _floating(rect)
    for row in rows:
        _text(*row)
    for label, op, button in buttons:
        shown_tag = op.startswith("tag:toggle:") and label not in str(context.scene.get("oform_hidden_tags", "")).split("\n")
        ground = _MARK if op == active or shown_tag else _HOVER if op == _hot else (1.0, 1.0, 1.0, 0.9)
        _floating(button, ground, 4)
        blf.size(0, 11 * s)
        if side == "left":
            gpu.state.blend_set("ALPHA")
            _glyph(op, button[0] + 4 * s, button[1] + 4 * s, 16 * s)
            _text(label, button[0] + 24 * s, button[1] + 7 * s, _INK, 11 * s)
        elif op.startswith("material:"):
            import materials

            if label == context.scene.get("oform_material", ""):
                _floating(button, _MARK, 4)
            _rounded((button[0] + 4 * s, button[1] + 4 * s, button[0] + 20 * s, button[3] - 4 * s),
                     materials.BY_NAME[label][0] + (1.0,), 3 * s)
            _text(label, button[0] + 24 * s, button[1] + 7 * s, _INK, 11 * s)
        else:
            width = blf.dimensions(0, label)[0]
            _text(label, (button[0] + button[2] - width) / 2, button[1] + 7 * s, _INK, 11 * s)


def _draw():
    import ui

    context = bpy.context
    area, region = context.area, context.region
    if area is None or area.type != "VIEW_3D" or region is None or region.type != "WINDOW":
        return
    active = ui._active_tool(context)
    gpu.state.blend_set("ALPHA")
    for side in _SIDES:
        _draw_side(context, region, side, active)
        gpu.state.blend_set("ALPHA")
    gpu.state.blend_set("NONE")


def _close():
    """Timer: close a pane once the pointer has been away long enough."""
    waits = []
    for side in _SIDES:
        if not _left_at[side]:
            continue
        wait = _left_at[side] + _DELAY - time.monotonic()
        if wait > 0:
            waits.append(wait)
        else:
            _open[side], _left_at[side] = "", 0.0
            _redraw()
    return min(waits) if waits else None


def _run(op):
    """Press a pane's button."""
    import tools

    if op.startswith(("tag:", "view:")):
        kind, action, name = op.split(":", 2)
        call = getattr(bpy.ops.oform, kind + "_" + action)
        try:
            if action == "new":
                call("INVOKE_DEFAULT")
            elif action == "save":
                call("EXEC_DEFAULT", True)
            else:
                call("EXEC_DEFAULT", True, name=name)
        except RuntimeError:
            pass
        return
    if op.startswith("material:"):
        import materials

        name = op.split(":", 1)[1]
        bpy.context.scene["oform_material"] = name
        tools._prop(bpy.context.scene, "oform_color", materials.BY_NAME[name][0])
        if getattr(bpy.context.scene, "oform_tool", "") != "oform.tool_paint":
            tools._later("tool_paint")
        return
    if any(op == tool for _title, group in tool_groups() for tool, _label in group):
        tools._later(op.split(".")[1])
        return
    try:
        getattr(bpy.ops.oform, op)(True)
    except RuntimeError:
        pass


def event(context, event):
    """Handle a tool's event over a strip or a pane. True when the tool must not see it."""
    global _hot, _pressed
    area, region = context.area, context.region
    if area is None or area.type != "VIEW_3D" or region is None or region.type != "WINDOW":
        return False
    if event.type not in {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "LEFTMOUSE", "RIGHTMOUSE"}:
        return False
    x, y = event.mouse_region_x, event.mouse_region_y
    over, button = False, ""
    for side in _SIDES:
        frame, icons = strip(region, side)
        icon = next((name for name, rect in icons if _inside(rect, x, y)), "")
        shown = body(context, region, side)
        on_body = False
        if shown:
            rect = shown[0]
            # The gap between the strip and its pane counts as the pane.
            reach = (frame[2], rect[1], rect[2], rect[3]) if side == "left" else (rect[0], rect[1], frame[0], rect[3])
            on_body = _inside(reach, x, y)
            button = next((op for _l, op, at in shown[2] if _inside(at, x, y)), button)
        here = _inside(frame, x, y) or on_body
        over = over or here
        if icon and icon != _open[side]:
            _open[side] = icon
            _redraw()
        if here:
            _left_at[side] = 0.0
        elif _open[side] and not _left_at[side]:
            _left_at[side] = time.monotonic()
            if not bpy.app.timers.is_registered(_close):
                bpy.app.timers.register(_close, first_interval=_DELAY)
    if button != _hot:
        _hot = button
        _redraw()
    if event.type == "LEFTMOUSE" and event.value == "RELEASE" and _pressed is not None:
        # A button acts when the mouse is let go on it.
        if _pressed and _pressed == button:
            _run(button)
            _redraw()
        _pressed = None
        return True
    if not over:
        return False
    if event.type == "LEFTMOUSE" and event.value in {"PRESS", "DOUBLE_CLICK"}:
        _pressed = button
    return True


def register():
    if not bpy.app.background and not _handles:
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL"))


def unregister():
    while _handles:
        bpy.types.SpaceView3D.draw_handler_remove(_handles.pop(), "WINDOW")
    if bpy.app.timers.is_registered(_close):
        bpy.app.timers.unregister(_close)
    _textures.clear()
