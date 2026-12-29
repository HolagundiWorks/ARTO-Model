# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""The suite's project: ARTO Launcher starts ARTO Model with a project's drawing folder, after "--".

The model is kept in the project's Visualisation folder, and is built from the building file ARTO Draft writes beside
its drawings.
"""

from __future__ import annotations

import glob
import os
import sys

import bpy

import arto_draft

PROP_PROJECT = "oform_project"


def asked_for():
    """The drawing folder this copy was started for, or an empty string."""
    rest = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return rest[0] if len(rest) == 1 and os.path.isdir(rest[0]) else ""


def model_file(drawings):
    """Where the project's model is kept: named after the project, in its Visualisation folder."""
    root = os.path.dirname(os.path.abspath(drawings))
    return os.path.join(root, "Visualisation", os.path.basename(root) + ".blend")


def building_file(drawings):
    """The newest building ARTO Draft has written in the folder, or an empty string."""
    found = glob.glob(os.path.join(glob.escape(drawings), "*-Model.json"))
    return max(found, key=os.path.getmtime) if found else ""


def open_project(context, drawings):
    """Open the project's model, or start it. Returns what there is to tell the user."""
    target = model_file(drawings)
    if os.path.isfile(target):
        bpy.ops.wm.open_mainfile(filepath=target, load_ui=False)
        context = bpy.context
    building = building_file(drawings)
    scene = context.scene
    message = "Project model opened"
    if not building:
        message = "No building from ARTO Draft yet: save the plan there, then File > Sync with ARTO Draft"
        scene[arto_draft.SYNC_PATH] = ""
    elif not scene.get(arto_draft.SYNC_PATH):
        _ok, message = arto_draft.build(context, building)
    elif os.path.isfile(target) and os.path.getmtime(building) > os.path.getmtime(target):
        # Not done unasked: a sync replaces what came from the drawing, edits to it included.
        message = "The drawing has changed since this model was saved: File > Sync with ARTO Draft"
    scene[PROP_PROJECT] = drawings
    if not os.path.isfile(target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=target)
    scene.oform_status = message
    return message


def _remember_where_we_are():
    """ARTO Model has no installer, so it notes its own program for ARTO Launcher to find."""
    local = os.environ.get("LOCALAPPDATA")
    if not local or bpy.app.background:
        return
    try:
        folder = os.path.join(local, "ARTO Suite")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "arto-model.txt"), "w", encoding="utf-8") as note:
            note.write(bpy.app.binary_path)
    except OSError:
        pass


def _start():
    window = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
    if window is None:
        return 0.2
    with bpy.context.temp_override(window=window):
        open_project(bpy.context, asked_for())
    return None


def register():
    _remember_where_we_are()
    if asked_for() and not bpy.app.background:
        # After the window is up, and kept across the file load that start-up makes.
        bpy.app.timers.register(_start, first_interval=0.5, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_start):
        bpy.app.timers.unregister(_start)
