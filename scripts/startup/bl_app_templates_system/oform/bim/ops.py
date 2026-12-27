# SPDX-FileCopyrightText: 2026 ARTO Model Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""IFC4 import and export."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from . import ifc4


class OFORM_OT_bim_export_ifc(Operator):
    bl_idname = "oform.bim_export_ifc"
    bl_label = "Export IFC…"
    bl_description = "Export the BIM model as IFC4 (native ARTO Model writer)"
    bl_options = {"REGISTER"}

    filepath: StringProperty(subtype="FILE_PATH")
    filename_ext = ".ifc"
    filter_glob: StringProperty(default="*.ifc;*.ifczip", options={"HIDDEN"})

    def execute(self, context):
        import os
        import zipfile

        path = self.filepath
        zipped = path.lower().endswith(".ifczip")
        ifc_path = os.path.splitext(path)[0] + ".ifc" if zipped else path
        if not ifc_path.lower().endswith(".ifc"):
            ifc_path += ".ifc"
            path = ifc_path
        ok, message = ifc4.export_ifc(context, ifc_path)
        if ok and zipped:
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
                bundle.write(ifc_path, os.path.basename(ifc_path))
            try:
                os.remove(ifc_path)
            except OSError:
                pass
            message = "Exported " + os.path.basename(path)
        context.scene.oform_status = message[:80]
        if not ok:
            self.report({"ERROR"}, message)
            return {"CANCELLED"}
        self.report({"INFO"}, message)
        return {"FINISHED"}

    def invoke(self, context, _event):
        if not self.filepath:
            self.filepath = "model.ifc"
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


class OFORM_OT_bim_import_ifc(Operator):
    bl_idname = "oform.bim_import_ifc"
    bl_label = "Import IFC…"
    bl_description = "Import tessellated IFC4 products"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.ifc;*.ifczip", options={"HIDDEN"})

    def execute(self, context):
        import tempfile
        import zipfile

        path = self.filepath
        if path.lower().endswith(".ifczip"):
            try:
                with zipfile.ZipFile(path) as bundle:
                    name = next(
                        (item for item in bundle.namelist() if item.lower().endswith(".ifc")),
                        None,
                    )
                    if name is None:
                        self.report({"ERROR"}, "IFCZIP has no .ifc member")
                        return {"CANCELLED"}
                    folder = tempfile.mkdtemp(prefix="oform-ifc-")
                    path = bundle.extract(name, folder)
            except (OSError, zipfile.BadZipFile) as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
        ok, message = ifc4.import_ifc(context, path)
        context.scene.oform_status = message[:80]
        if not ok:
            self.report({"ERROR"}, message)
            return {"CANCELLED"}
        self.report({"INFO"}, message)
        return {"FINISHED"}

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


CLASSES = (OFORM_OT_bim_export_ifc, OFORM_OT_bim_import_ifc)


def register():
    for cls in CLASSES:
        if not getattr(cls, "is_registered", False):
            bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        if getattr(cls, "is_registered", False):
            bpy.utils.unregister_class(cls)
