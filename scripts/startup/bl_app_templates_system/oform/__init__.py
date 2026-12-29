# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""ARTO Model application template.

Blender imports this as ``bl_app_templates_system.oform`` and calls ``register``
inside ``RestrictBlend``, so this module must not touch ``bpy.context``.
Keymaps, the window layout, and the factory scene run from load handlers.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import arto_draft
import bim
import project
import trim
import scene_tools
import tools
import ui

_registered = False


def register():
    global _registered
    if _registered:
        return
    ui.register_properties()
    tools.register()
    scene_tools.register()
    arto_draft.register()
    trim.register()
    project.register()
    bim.register()
    ui.register()
    _registered = True


def unregister():
    global _registered
    if not _registered:
        return
    ui.unregister()
    bim.unregister()
    project.unregister()
    trim.unregister()
    arto_draft.unregister()
    scene_tools.unregister()
    tools.unregister()
    ui.unregister_properties()
    _registered = False
