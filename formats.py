"""Formats: a copy of an edit in another aspect ratio (1:1, 4:3, ...), black bars around.

A format scene holds one Scene strip that shows the edit, rendered at a bigger canvas,
then cropped back to the edit's frame. So clips that are scaled up can't show outside it.
"""

import os
import bpy

from .common import (TAG, STRIP_NAME, master_of, edit_scene, format_scenes, out_folder,
                     blend_name, copy_output_settings, render_with_window)

FORMATS = [(1, 1), (4, 3), (3, 4), (4, 5), (9, 16)]


def output_base(edit, a, b):
    """<edit's output folder>/<edit's file name>_<a>x<b>"""
    base = edit.render.filepath
    name = os.path.basename(base) if base and not base.endswith(("/", "\\")) else blend_name(edit.name)
    return os.path.join(out_folder(edit), f"{name}_{a}x{b}")


def build_format(edit, a, b):
    """Create or update the format scene for ratio a:b. Returns the scene."""
    w, h = edit.render.resolution_x, edit.render.resolution_y
    if a * h < b * w:  # target is taller than the edit: bars top and bottom
        cw, ch = w, int(round(w * b / a / 2.0)) * 2
    else:  # target is wider: bars left and right
        cw, ch = int(round(h * a / b / 2.0)) * 2, h
    cx, cy = (cw - w) // 2, (ch - h) // 2
    name = f"{edit.name} {a}x{b}"
    sc = bpy.data.scenes.get(name) or bpy.data.scenes.new(name)
    sc[TAG] = edit.name
    sc["wesang_ratio"] = f"{a}:{b}"
    sc.render.resolution_x, sc.render.resolution_y = cw, ch
    copy_output_settings(edit, sc)
    sc.frame_start, sc.frame_end = edit.frame_start, edit.frame_end
    sc.render.filepath = output_base(edit, a, b)
    se = sc.sequence_editor or sc.sequence_editor_create()
    for st in list(se.strips):
        se.strips.remove(st)
    st = se.strips.new_scene(name=STRIP_NAME, scene=edit, channel=1, frame_start=edit.frame_start)
    st.scene_input = "SEQUENCER"
    st.transform.scale_x = st.transform.scale_y = 1.0
    st.transform.offset_x = st.transform.offset_y = 0
    st.crop.min_x = st.crop.max_x = cx
    st.crop.min_y = st.crop.max_y = cy
    return sc


def sync_format(sc):
    """Light sync of a format scene with its edit: frame range and strip length.
    Returns True if something changed."""
    edit = bpy.data.scenes.get(sc.get(TAG, ""))
    se = sc.sequence_editor
    if edit is None or se is None:
        return False
    changed = False
    if (sc.frame_start, sc.frame_end) != (edit.frame_start, edit.frame_end):
        sc.frame_start, sc.frame_end = edit.frame_start, edit.frame_end
        changed = True
    st = se.strips.get(STRIP_NAME)
    if st is not None:
        want = edit.frame_end - edit.frame_start + 1
        if st.frame_start != edit.frame_start:
            st.frame_start = edit.frame_start
            changed = True
        if st.frame_final_duration != want:
            try:
                st.frame_final_duration = want
                changed = True
            except Exception:
                pass
    return changed



_syncing = False


@bpy.app.handlers.persistent
def _sync_visible_formats(*_):
    """When a format scene is on screen (window scene or timeline scene), match it to its edit.
    Hidden formats are left alone; Render syncs them anyway."""
    global _syncing
    if _syncing:
        return
    _syncing = True
    try:
        wm = bpy.context.window_manager
        seen = set()
        for w in (wm.windows if wm else []):
            for sc in (w.scene, getattr(w.workspace, "sequencer_scene", None)):
                if sc is not None and sc.get(TAG) and sc.name not in seen:
                    seen.add(sc.name)
                    sync_format(sc)
    except Exception as e:
        print("WeSang Tools: sync failed:", e)
    finally:
        _syncing = False


class WESANG_OT_make_format(bpy.types.Operator):
    """Make (or update) a copy of the edit in this aspect ratio, with black bars"""
    bl_idname = "wesang.make_format"
    bl_label = "Make Format"
    bl_options = {"REGISTER", "UNDO"}

    a: bpy.props.IntProperty(name="Width part", default=1, min=1, max=64)
    b: bpy.props.IntProperty(name="Height part", default=1, min=1, max=64)

    def execute(self, context):
        edit = master_of(edit_scene(context))
        if edit is None:
            self.report({"ERROR"}, "Edit scene not found")
            return {"CANCELLED"}
        w, h = edit.render.resolution_x, edit.render.resolution_y
        if self.a * h == self.b * w:
            self.report({"WARNING"}, f"The edit is already {self.a}:{self.b}")
            return {"CANCELLED"}
        sc = build_format(edit, self.a, self.b)
        self.report({"INFO"}, f"Ready: scene '{sc.name}' ({sc.render.resolution_x}×{sc.render.resolution_y})")
        return {"FINISHED"}


class WESANG_OT_render_format(bpy.types.Operator):
    """Update this format from the edit and render it to an MP4 file"""
    bl_idname = "wesang.render_format"
    bl_label = "Render Format"

    scene_name: bpy.props.StringProperty()

    def execute(self, context):
        sc = bpy.data.scenes.get(self.scene_name)
        if sc is None or not sc.get(TAG):
            self.report({"ERROR"}, "Format scene not found")
            return {"CANCELLED"}
        edit = bpy.data.scenes.get(sc[TAG])
        a, b = (int(x) for x in sc["wesang_ratio"].split(":"))
        build_format(edit, a, b)  # sync size, range and output with the edit first
        render_with_window(context, sc)
        self.report({"INFO"}, f"Rendering {sc.name} → {os.path.basename(sc.render.filepath)}.mp4")
        return {"FINISHED"}


class WESANG_PT_formats(bpy.types.Panel):
    bl_label = "Formats"
    bl_space_type = "SEQUENCE_EDITOR"
    bl_region_type = "UI"
    bl_category = "WeSang"

    def draw(self, context):
        layout = self.layout
        edit = master_of(edit_scene(context))
        if edit is None:
            layout.label(text="Edit scene not found", icon="ERROR")
            return
        r = edit.render
        layout.label(text=f"Edit: {edit.name}  {r.resolution_x}×{r.resolution_y}", icon="SEQUENCE")
        layout.label(text="Make a copy with black bars:")
        row = layout.row(align=True)
        for a, b in FORMATS:
            op = row.operator(WESANG_OT_make_format.bl_idname, text=f"{a}:{b}")
            op.a, op.b = a, b
        scenes = format_scenes(edit)
        if scenes:
            layout.separator()
            layout.label(text="Formats of this edit:")
            for sc in scenes:
                row = layout.row(align=True)
                row.label(text=f"{sc.get('wesang_ratio', '?')}  {sc.render.resolution_x}×{sc.render.resolution_y}")
                op = row.operator(WESANG_OT_render_format.bl_idname, text="Render", icon="RENDER_ANIMATION")
                op.scene_name = sc.name
            layout.label(text="Files go next to the edit's output.", icon="INFO")



classes = (WESANG_OT_make_format, WESANG_OT_render_format, WESANG_PT_formats)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    for h in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if _sync_visible_formats not in h:
            h.append(_sync_visible_formats)


def unregister():
    for h in (bpy.app.handlers.depsgraph_update_post, bpy.app.handlers.load_post):
        if _sync_visible_formats in h:
            h.remove(_sync_visible_formats)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
