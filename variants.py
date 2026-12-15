"""Variants: quick copies of the master edit (e.g. test cuts for Suno).

Make one from the master, cut it, render it, throw it away, make the next one.
"""

import os
import bpy

from .common import (TAG, VARIANT_TAG, edit_scene, show_in_timeline, format_scenes,
                     is_master_candidate, safe, out_folder, blend_name, render_with_window)


def master_edit(context):
    """The master edit chosen in the Variants panel (default: first plain edit scene)."""
    wm = context.window_manager
    sc = bpy.data.scenes.get(wm.wesang_master) if wm.wesang_master else None
    if sc and is_master_candidate(sc):
        return sc
    cur = edit_scene(context)
    if cur.get(VARIANT_TAG):
        sc = bpy.data.scenes.get(cur[VARIANT_TAG])
        if sc:
            return sc
    if is_master_candidate(cur):
        return cur
    for s in bpy.data.scenes:
        if is_master_candidate(s):
            return s
    return None


def variants_of(master):
    return [s for s in bpy.data.scenes if s.get(VARIANT_TAG) == master.name]


class WESANG_OT_new_variant(bpy.types.Operator):
    """Make a full copy of the master edit with this name and open it in the timeline"""
    bl_idname = "wesang.new_variant"
    bl_label = "New Variant"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        master = master_edit(context)
        if master is None:
            self.report({"ERROR"}, "No master edit found")
            return {"CANCELLED"}
        want = context.window_manager.wesang_variant_name.strip() or "Suno"
        name, n = want, 2
        while name in bpy.data.scenes:
            name = f"{want} {n}"
            n += 1
        win = context.window
        before = set(bpy.data.scenes.keys())
        win.scene = master
        bpy.ops.scene.new(type="FULL_COPY")
        new = next(s for s in bpy.data.scenes if s.name not in before)
        new.name = name
        for k in (TAG, "wesang_ratio"):
            if k in new:
                del new[k]
        new[VARIANT_TAG] = master.name
        new.render.filepath = os.path.join(out_folder(master), f"{blend_name(master.name)}_{safe(name)}")
        show_in_timeline(context, new)
        self.report({"INFO"}, f"Variant '{name}' made from '{master.name}'. Cut it and render.")
        return {"FINISHED"}


class WESANG_OT_open_scene(bpy.types.Operator):
    """Show this scene in the timeline"""
    bl_idname = "wesang.open_scene"
    bl_label = "Open"

    scene_name: bpy.props.StringProperty()

    def execute(self, context):
        sc = bpy.data.scenes.get(self.scene_name)
        if sc is None:
            return {"CANCELLED"}
        show_in_timeline(context, sc)
        return {"FINISHED"}


class WESANG_OT_render_variant(bpy.types.Operator):
    """Render this variant (16:9) to an MP4 file"""
    bl_idname = "wesang.render_variant"
    bl_label = "Render Variant"

    scene_name: bpy.props.StringProperty()

    def execute(self, context):
        sc = bpy.data.scenes.get(self.scene_name)
        if sc is None:
            return {"CANCELLED"}
        render_with_window(context, sc)
        self.report({"INFO"}, f"Rendering {sc.name} → {os.path.basename(sc.render.filepath)}.mp4")
        return {"FINISHED"}


class WESANG_OT_delete_variant(bpy.types.Operator):
    """Delete this variant and its formats (the rendered files stay). Cmd+Z brings it back"""
    bl_idname = "wesang.delete_variant"
    bl_label = "Delete Variant"
    bl_options = {"REGISTER", "UNDO"}

    scene_name: bpy.props.StringProperty()

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title=f"Delete '{self.scene_name}'?",
            message="The variant and its formats go away. Rendered files stay.", confirm_text="Delete")

    def execute(self, context):
        sc = bpy.data.scenes.get(self.scene_name)
        if sc is None or not sc.get(VARIANT_TAG):
            self.report({"ERROR"}, "Not a variant")
            return {"CANCELLED"}
        master = bpy.data.scenes.get(sc[VARIANT_TAG]) or master_edit(context)
        doomed = [sc] + format_scenes(sc)
        if edit_scene(context) in doomed or context.window.scene in doomed:
            show_in_timeline(context, master)
        for w in context.window_manager.windows:
            if w.scene in doomed:
                w.scene = master
        for s in doomed:
            bpy.data.scenes.remove(s)
        self.report({"INFO"}, f"Deleted '{self.scene_name}'")
        return {"FINISHED"}


def _master_items(self, context):
    items = [(s.name, s.name, "") for s in bpy.data.scenes if is_master_candidate(s)]
    return items or [("", "(no edit)", "")]


class WESANG_PT_variants(bpy.types.Panel):
    bl_label = "Variants"
    bl_space_type = "SEQUENCE_EDITOR"
    bl_region_type = "UI"
    bl_category = "WeSang"

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager
        master = master_edit(context)
        row = layout.row(align=True)
        row.label(text="Master:")
        row.prop(wm, "wesang_master", text="")
        if master is None:
            layout.label(text="No master edit found", icon="ERROR")
            return
        row = layout.row(align=True)
        row.prop(wm, "wesang_variant_name", text="")
        row.operator(WESANG_OT_new_variant.bl_idname, text="New", icon="DUPLICATE")
        current = edit_scene(context)
        if current != master:
            op = layout.operator(WESANG_OT_open_scene.bl_idname, text=f"Back to {master.name}", icon="LOOP_BACK")
            op.scene_name = master.name
        variants = variants_of(master)
        if variants:
            col = layout.column(align=True)
            for sc in variants:
                row = col.row(align=True)
                op = row.operator(WESANG_OT_open_scene.bl_idname, text=sc.name,
                                  icon="RADIOBUT_ON" if sc == current else "RADIOBUT_OFF", depress=(sc == current))
                op.scene_name = sc.name
                op = row.operator(WESANG_OT_render_variant.bl_idname, text="", icon="RENDER_ANIMATION")
                op.scene_name = sc.name
                op = row.operator(WESANG_OT_delete_variant.bl_idname, text="", icon="TRASH")
                op.scene_name = sc.name



classes = (WESANG_OT_new_variant, WESANG_OT_open_scene, WESANG_OT_render_variant,
           WESANG_OT_delete_variant, WESANG_PT_variants)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.WindowManager.wesang_master = bpy.props.EnumProperty(name="Master", items=_master_items)
    bpy.types.WindowManager.wesang_variant_name = bpy.props.StringProperty(name="Name", default="Suno")


def unregister():
    del bpy.types.WindowManager.wesang_master
    del bpy.types.WindowManager.wesang_variant_name
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
