"""Shared helpers for WeSang Tools: scene lookup, output names, rendering."""

import os
import re
import bpy

TAG = "wesang_format_of"           # on a format scene: name of the edit it shows
VARIANT_TAG = "wesang_variant_of"  # on a variant scene: name of its master edit
STRIP_NAME = "Master edit"


def master_of(scene):
    """Edit scene for the given scene (a format scene points to its edit)."""
    name = scene.get(TAG)
    if name:
        return bpy.data.scenes.get(name)
    return scene


def edit_scene(context):
    """The scene shown in the timeline (Blender 5: workspace sequencer scene), else the window scene."""
    ws = getattr(context, "workspace", None)
    sc = getattr(ws, "sequencer_scene", None) if ws else None
    return sc or context.scene


def show_in_timeline(context, scene):
    ws = getattr(context, "workspace", None)
    if ws is not None and hasattr(ws, "sequencer_scene"):
        ws.sequencer_scene = scene
    context.window.scene = scene


def format_scenes(edit):
    return [s for s in bpy.data.scenes if s.get(TAG) == edit.name]


def is_master_candidate(scene):
    return not scene.get(TAG) and not scene.get(VARIANT_TAG) and scene.sequence_editor is not None


def safe(text):
    return re.sub(r"[^A-Za-z0-9 ._-]+", "", text).strip().replace(" ", "_") or "variant"


def out_folder(scene):
    fp = scene.render.filepath
    folder = os.path.dirname(bpy.path.abspath(fp)) if fp else ""
    if not folder:
        folder = bpy.path.abspath("//") or os.path.expanduser("~/Documents")
    return folder


def blend_name(fallback):
    return os.path.splitext(os.path.basename(bpy.data.filepath))[0] or fallback


def copy_output_settings(src, dst):
    s, d = src.render, dst.render
    d.fps, d.fps_base = s.fps, s.fps_base
    d.resolution_percentage = 100
    d.image_settings.media_type = "VIDEO"
    d.image_settings.file_format = "FFMPEG"
    for attr in ("format", "codec", "constant_rate_factor", "ffmpeg_preset", "gopsize",
                 "audio_codec", "audio_bitrate", "audio_channels", "audio_mixrate", "video_bitrate"):
        try:
            setattr(d.ffmpeg, attr, getattr(s.ffmpeg, attr))
        except Exception:
            pass
    if d.ffmpeg.audio_codec == "NONE":
        d.ffmpeg.audio_codec = "AAC"
    dst.view_settings.view_transform = src.view_settings.view_transform
    dst.view_settings.look = src.view_settings.look
    dst.display_settings.display_device = src.display_settings.display_device


def render_with_window(context, sc):
    """Blender's normal render job: a render window shows each frame, a progress bar runs,
    Blender stays usable, the window keeps the last frame. The render window shows the
    render of ITS window's scene, so open it while `sc` is active, then switch back."""
    win = context.window
    prev = win.scene
    win.scene = sc
    try:
        bpy.ops.render.render("INVOKE_DEFAULT", animation=True, scene=sc.name)
    finally:
        win.scene = prev


@bpy.app.handlers.persistent
def _clean_file_name(scene, *_):
    """Blender adds the frame range to video names (name0000-1677.mp4).
    After a render of a format or variant, rename the file to name.mp4 (replaces an older one)."""
    if not (scene.get(TAG) or scene.get(VARIANT_TAG)):
        return
    try:
        made = scene.render.frame_path(frame=scene.frame_start)
        base = bpy.path.abspath(scene.render.filepath)
        clean = base + os.path.splitext(made)[1]
        if made != clean and os.path.exists(made):
            os.replace(made, clean)
    except Exception as e:
        print("WeSang Tools: rename failed:", e)



def register():
    if _clean_file_name not in bpy.app.handlers.render_complete:
        bpy.app.handlers.render_complete.append(_clean_file_name)


def unregister():
    if _clean_file_name in bpy.app.handlers.render_complete:
        bpy.app.handlers.render_complete.remove(_clean_file_name)
