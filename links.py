"""Links: the project finds its media again after files or folders were renamed or moved.

On save, every media file the project uses is remembered inside the .blend (a hidden text block):
its path, Google Drive ID, size and content hash. When a file is not at its path any more:
  1. the path it had when the project was saved (the .blend itself moved)
  2. the Google Drive ID (survives rename and move; Drive keeps it on the Mac, no internet needed)
  3. size + content hash, among the files on Google Drive
  4. button "Search Whole Disk": the same by content in the home folder and on other disks; works without Drive
Steps 1-3 run by themselves when a project opens. A project saved before this tool existed has nothing
remembered: "Find Missing Files" then goes by file name, and only when exactly one file has that name.
The list of files also goes to ~/Library/Application Support/WeSang/Links, where PinShell reads it to warn before a file
in use is renamed, moved or deleted.
Nothing is written into the media files, and the .blend changes only when Eugene saves it.
"""

import ctypes
import glob
import hashlib
import json
import os
import stat
import unicodedata

import bpy

STORE = ".wesang_links"
DRIVE_ID = b"com.google.drivefs.item-id#S"
HEAD, TAIL = 1_048_576, 65_536
MEDIA = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff",
         ".exr", ".wav", ".mp3", ".m4a", ".aac", ".aif", ".aiff", ".flac", ".ogg"}
_report = []      # lines of the last search, shown in the panel
_missing = []     # stored paths that are missing now (kept here: the panel must not touch the disk on redraw)

# ---------- a file's identity ----------

try:
    _libc = ctypes.CDLL(None)
    _libc.getxattr.restype = ctypes.c_ssize_t
    _libc.getxattr.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_int)
except Exception:
    _libc = None


def drive_id(path):
    """Google Drive ID of a synced file, "" when there is none."""
    if _libc is None:
        return ""
    buf = ctypes.create_string_buffer(256)
    n = _libc.getxattr(os.fsencode(path), DRIVE_ID, buf, 256, 0, 0)
    return buf.raw[:n].decode("ascii", "ignore") if n > 0 else ""


def quick_hash(path):
    """The same hash as PinShell's FileFingerprint: size + first 1 MB + last 64 KB."""
    size = os.path.getsize(path)
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(HEAD))
        if size > HEAD + TAIL:
            f.seek(size - TAIL)
            h.update(f.read(TAIL))
    return h.hexdigest()[:32]


def png_picture(path, header_only=False):
    """(header, hash) of a PNG's picture data alone: stays the same when text (roles, prompts) is written into the file."""
    with open(path, "rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            return "", ""
        header, h = "", hashlib.sha256()
        while len(head := f.read(8)) == 8:
            n, kind = int.from_bytes(head[:4], "big"), head[4:]
            if kind == b"IHDR":
                header = f.read(n).hex()
                if header_only:
                    return header, ""
                f.seek(4, 1)
            elif kind in (b"IDAT", b"PLTE", b"tRNS"):     # pixels, palette, transparency
                h.update(f.read(n))
                f.seek(4, 1)
            elif kind == b"IEND":
                break
            else:
                f.seek(n + 4, 1)
    return header, h.hexdigest()[:32]


def mp4_picture(path, header_only=False):
    """The same for MP4 and MOV: (size, hash) of the picture and sound data alone, whatever notes are written beside it. As quick as quick_hash."""
    sizes, h, end = [], hashlib.sha256(), os.path.getsize(path)
    with open(path, "rb") as f:
        at = 0
        while at + 8 <= end:
            f.seek(at)
            head = f.read(16)
            n, kind, skip = int.from_bytes(head[:4], "big"), head[4:8], 8
            if n == 1:
                n, skip = int.from_bytes(head[8:16], "big"), 16
            elif n == 0:                                   # up to the end of the file
                n = end - at
            if n < skip or at + n > end or (at == 0 and kind not in (b"ftyp", b"wide", b"mdat", b"moov", b"free", b"skip")):
                return "", ""                              # not such a file, or a damaged one
            if kind == b"mdat":
                size = n - skip
                sizes.append(str(size))
                if not header_only:
                    f.seek(at + skip)
                    h.update(f.read(min(size, HEAD)))
                    if size > HEAD + TAIL:
                        f.seek(at + n - TAIL)
                        h.update(f.read(TAIL))
            at += n
    return " ".join(sizes), h.hexdigest()[:32] if sizes and not header_only else ""


PICTURE = {".png": png_picture, ".mp4": mp4_picture, ".mov": mp4_picture, ".m4v": mp4_picture, ".m4a": mp4_picture}


def picture(path, header_only=False):
    """(header, hash) without the texts in the file; ("", "") for a kind of file that has none of its own."""
    read = PICTURE.get(os.path.splitext(path)[1].lower())
    return read(path, header_only) if read else ("", "")


def identity(path, old=None):
    """What we remember about a file; hashed again only when its size or date changed."""
    st = os.stat(path)
    if old and old.get("size") == st.st_size and old.get("mtime") == st.st_mtime and old.get("hash") and "picture" in old:
        rec = dict(old)
    else:
        rec = {"size": st.st_size, "mtime": st.st_mtime, "hash": quick_hash(path), "picture": list(picture(path))}
    rec["abs"], rec["drive"] = path, drive_id(path)
    return rec


def same_content(path, rec):
    try:
        if os.path.getsize(path) == rec["size"] and quick_hash(path) == rec["hash"]:
            return True
        header, content = rec.get("picture") or ("", "")
        return bool(content) and picture(path, True)[0] == header and picture(path)[1] == content
    except OSError:
        pass
    return False


def shared_folder():
    return os.environ.get("WESANG_LINKS") or os.path.expanduser("~/Library/Application Support/WeSang/Links")


def tell(app, project, name, records):
    """Tell PinShell which files this project uses: one small list per project, replaced on every save."""
    if not os.environ.get("WESANG_LINKS") and os.path.realpath(project).startswith(("/private/tmp/", "/private/var/")):
        return                                     # tests and throwaway copies
    files = [{k: r.get(k) for k in ("drive", "size", "hash")} | {"path": r["abs"]} for r in records]
    new = json.dumps({"app": app, "project": project, "name": name, "files": sorted(files, key=lambda f: f["path"])}, ensure_ascii=False, indent=1)
    to = os.path.join(shared_folder(), hashlib.sha256(project.encode()).hexdigest()[:20] + ".json")
    try:
        with open(to, encoding="utf-8") as f:
            if f.read() == new:
                return
    except OSError:
        pass
    os.makedirs(shared_folder(), exist_ok=True)
    with open(to + ".new", "w", encoding="utf-8") as f:
        f.write(new)
    os.replace(to + ".new", to)


# ---------- the files a project uses ----------

def absolute(raw, library=None):
    return os.path.normpath(bpy.path.abspath(raw, library=library))


def _like(old, new):
    """The new path written the way the old one was: relative stays relative."""
    if old.startswith("//") and bpy.data.filepath:
        return bpy.path.relpath(new)
    return new


def _image_strips():
    for sc in bpy.data.scenes:
        for s in (sc.sequence_editor.strips_all if sc.sequence_editor else ()):
            if s.type == "IMAGE":
                yield s


def uses():
    """{stored path: [function(new stored path), ...]} of single files. Image strips are apart: they share one folder."""
    out = {}

    def add(owner, attr):
        raw = getattr(owner, attr)
        if raw:
            out.setdefault(raw, []).append(lambda new: setattr(owner, attr, new))

    for sc in bpy.data.scenes:
        for s in (sc.sequence_editor.strips_all if sc.sequence_editor else ()):
            if s.type == "MOVIE":
                add(s, "filepath")
    for d in bpy.data.sounds:
        if not d.packed_file and not d.library:
            add(d, "filepath")
    for d in bpy.data.images:
        if d.source in {"FILE", "MOVIE"} and not d.packed_file and not d.library:
            add(d, "filepath")
    for d in bpy.data.movieclips:
        if not d.library:
            add(d, "filepath")
    return out


def all_paths():
    out = set(uses())
    for s in _image_strips():
        out.update(os.path.join(s.directory, e.filename) for e in s.elements)
    return out


def load_store():
    t = bpy.data.texts.get(STORE)
    try:
        return json.loads(t.as_string()) if t else {}
    except ValueError:
        return {}


def write_store(store):
    t = bpy.data.texts.get(STORE) or bpy.data.texts.new(STORE)
    t.use_fake_user = True
    t.from_string(json.dumps(store, ensure_ascii=False, indent=1))


def remembered(store, raw):
    path = absolute(raw)
    return store.get(raw) or next((r for r in store.values() if r.get("abs") == path), None)


def remember():
    """Refresh what is known about every file. A missing file keeps what was known, so it can still be found."""
    old, new = load_store(), {}
    for raw in all_paths():
        rec, path = remembered(old, raw), absolute(raw)
        try:
            new[raw] = identity(path, rec) if os.path.isfile(path) else rec
        except OSError:
            new[raw] = rec
        if not new[raw]:
            del new[raw]
    if new or old:
        write_store(new)


def report():
    """The list for PinShell. Files not remembered yet (the project was never saved with this tool) are looked at now."""
    if not bpy.data.filepath:
        return
    store, out = load_store(), {}
    for raw in all_paths():
        path, rec = absolute(raw), remembered(store, raw)
        rec = identity(path, rec) if os.path.isfile(path) else rec
        out[path] = rec or {"abs": path}           # never seen by this tool and missing: at least where it was
    tell("Blender", bpy.data.filepath, os.path.splitext(os.path.basename(bpy.data.filepath))[0], out.values())


def look():
    _missing[:] = sorted(raw for raw in all_paths() if not os.path.isfile(absolute(raw)))
    return _missing


# ---------- the search ----------

def drive_roots():
    home = os.path.expanduser("~")
    return [p for p in glob.glob(home + "/Library/CloudStorage/GoogleDrive-*/*") if os.path.isdir(p) and not os.path.basename(p).startswith(".")]


def disk_roots():
    """Home and other disks. ~/Library holds caches of apps, only the cloud folders in it can hold media."""
    home = os.path.expanduser("~")
    others = [p for p in glob.glob("/Volumes/*") if os.path.isdir(p) and not os.path.islink(p)]
    return [home, *glob.glob(home + "/Library/CloudStorage/*"), *others]


def media_files(roots):
    seen, library = set(), os.path.expanduser("~/Library")
    for root in roots:
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if not x.startswith(".") and os.path.join(d, x) != library]
            for f in files:
                if os.path.splitext(f)[1].lower() in MEDIA:
                    p = os.path.join(d, f)
                    if p not in seen:
                        seen.add(p)
                        yield p


def _in(path, *folders):
    return any(x in folders for x in path.split(os.sep))


def _plain(name):
    return unicodedata.normalize("NFC", name).lower()


def find(wanted, roots, by_name=False):
    """wanted: {stored path: what is remembered or None} -> ({stored path: (file, how)}, {stored path: file in a Trash})."""
    found, trashed, left = {}, {}, {}
    for raw, rec in wanted.items():
        if rec and os.path.isfile(rec["abs"]) and same_content(rec["abs"], rec):
            found[raw] = (rec["abs"], "old place")
        else:
            left[raw] = rec
    if not left:
        return found, trashed
    known = {raw: r for raw, r in left.items() if r}
    ids = {r["drive"] for r in known.values() if r["drive"]}
    sizes = {r["size"] for r in known.values()}
    headers = {r["picture"][0] for r in known.values() if r.get("picture") and r["picture"][1]}
    names = {_plain(os.path.basename(raw)) for raw in left}
    by_id, by_size, by_head, same_name = {}, {}, {}, {}
    for p in media_files(roots):
        try:
            st = os.stat(p)
        except OSError:
            continue
        if ids and (i := drive_id(p)) in ids:
            by_id.setdefault(i, []).append(p)
        if st.st_size in sizes:
            by_size.setdefault(st.st_size, []).append(p)
        if headers and os.path.splitext(p)[1].lower() in PICTURE and not getattr(st, "st_flags", 0) & getattr(stat, "SF_DATALESS", 0x40000000):
            try:                                   # (a file that is only in the cloud is not downloaded for this)
                h = picture(p, True)[0]
            except OSError:
                h = ""
            if h in headers:
                by_head.setdefault(h, []).append(p)
        if _plain(os.path.basename(p)) in names:
            same_name.setdefault(_plain(os.path.basename(p)), []).append(p)

    for raw, rec in left.items():
        name = _plain(os.path.basename(raw))
        best = lambda ps: sorted(ps, key=lambda p: (_in(p, "_to_delete"), _plain(os.path.basename(p)) != name, len(p), p))
        hits, how = [], ""
        if rec:
            mine = by_id.get(rec["drive"], []) if rec["drive"] else []
            same = [p for p in mine if same_content(p, rec)]        # a copy can carry the ID of its original
            if same:
                hits, how = same, "Drive ID"
            if not [p for p in hits if not _in(p, "_Trash", ".Trash")]:
                more = by_size.get(rec["size"], []) + (by_head.get(rec["picture"][0], []) if rec.get("picture") else [])
                same = [p for p in dict.fromkeys(more) if same_content(p, rec)]
                if same:
                    hits, how = hits + same, "content"
            if not hits and len(mine) == 1:
                hits, how = mine, "Drive ID, content changed"
        elif by_name:
            hits, how = same_name.get(name, []), "name"
        live = [p for p in hits if not _in(p, "_Trash", ".Trash")]
        if how == "name" and len(live) > 1:
            continue                               # which of them it was is not for us to guess
        if live:
            found[raw] = (best(live)[0], how)
        elif hits:
            trashed[raw] = hits[0]
    return found, trashed


def heal(roots, by_name=False):
    """Find the missing files and point the project at them. Returns the number of files put right."""
    store, lost = load_store(), list(look())
    _report.clear()
    if not lost:
        return 0
    found, trashed = find({raw: remembered(store, raw) for raw in lost}, roots, by_name)
    fixed = {}
    for raw, setters in uses().items():
        if raw in found:
            new = _like(raw, found[raw][0])
            for put in setters:
                put(new)
            fixed[raw] = new
    for s in _image_strips():
        old = [os.path.join(s.directory, e.filename) for e in s.elements]
        if not any(r in found for r in old):
            continue
        now = [found[r][0] if r in found else absolute(r) for r in old]
        if len({os.path.dirname(p) for p in now}) > 1:
            _report.append(f"{s.name}: its pictures are in different folders now")
            continue
        s.directory = _like(s.directory, os.path.dirname(now[0])).rstrip("/") + "/"
        for e, p in zip(s.elements, now):
            e.filename = os.path.basename(p)
        fixed.update((r, os.path.join(s.directory, os.path.basename(p))) for r, p in zip(old, now) if r in found)
    for raw, new in fixed.items():
        if rec := remembered(store, raw):
            store[new] = {**rec, "abs": found[raw][0]}
        _report.append(f"Found by {found[raw][1]}: {os.path.basename(found[raw][0])}")
    for raw, p in trashed.items():
        _report.append(f"In the Trash, put it back: {os.path.basename(p)}")
    if fixed:
        write_store(store)
    look()
    for line in _report:
        print("WeSang Links:", line)
    return len(fixed)


# ---------- Blender ----------

def _tell(fixed):
    if bpy.app.background:
        return

    def draw(self, _):
        if fixed:
            self.layout.label(text=f"{fixed} moved or renamed files found again. Save the project to keep it.")
        if _missing:
            self.layout.label(text=f"{len(_missing)} files are still missing: Sequencer > N > WeSang > Links")

    def later():
        if bpy.context.window_manager.windows:
            with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
                bpy.context.window_manager.popup_menu(draw, title="WeSang Links", icon="LINKED")

    bpy.app.timers.register(later, first_interval=0.5)


@bpy.app.handlers.persistent
def _on_save(*_):
    try:
        remember()
    except Exception as e:      # never stand in the way of saving
        print("WeSang Links: could not remember the files:", e)


@bpy.app.handlers.persistent
def _on_load(*_):
    try:
        _report.clear()
        if look():
            _tell(heal(drive_roots()))
    except Exception as e:
        print("WeSang Links: search failed:", e)


@bpy.app.handlers.persistent
def _tell_pinshell(*_):
    try:
        report()
    except Exception as e:
        print("WeSang Links: could not write the list for PinShell:", e)


class WESANG_OT_links_find(bpy.types.Operator):
    bl_idname = "wesang.links_find"
    bl_label = "Find Missing Files"
    bl_description = "Look for renamed or moved files on Google Drive"
    bl_options = {"REGISTER", "UNDO"}
    whole_disk: bpy.props.BoolProperty(options={"HIDDEN", "SKIP_SAVE"})

    @classmethod
    def description(cls, _context, props):
        return ("Compare files by content in the home folder and on other disks. Slow; works without Google Drive"
                if props.whole_disk else cls.bl_description)

    def execute(self, context):
        context.window.cursor_set("WAIT")
        try:
            n = heal(disk_roots() if self.whole_disk else drive_roots(), by_name=True)
        finally:
            context.window.cursor_set("DEFAULT")
        self.report({"WARNING"} if _missing else {"INFO"}, f"Found {n}, still missing {len(_missing)}")
        return {"FINISHED"}


class WESANG_PT_links(bpy.types.Panel):
    bl_label = "Links"
    bl_idname = "WESANG_PT_links"
    bl_space_type = "SEQUENCE_EDITOR"
    bl_region_type = "UI"
    bl_category = "WeSang"

    def draw(self, _context):
        col = self.layout.column(align=True)
        if _missing:
            col.label(text=f"{len(_missing)} files missing", icon="ERROR")
            for raw in _missing[:8]:
                col.label(text=os.path.basename(raw))
        else:
            col.label(text="All files in place", icon="CHECKMARK")
        self.layout.operator("wesang.links_find")
        self.layout.operator("wesang.links_find", text="Search Whole Disk").whole_disk = True
        if _report:
            col = self.layout.column(align=True)
            for line in _report[:12]:
                col.label(text=line)


CLASSES = (WESANG_OT_links_find, WESANG_PT_links)
HANDLERS = ((bpy.app.handlers.save_pre, _on_save), (bpy.app.handlers.load_post, _on_load),
            (bpy.app.handlers.save_post, _tell_pinshell), (bpy.app.handlers.load_post, _tell_pinshell))


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    for where, fn in HANDLERS:
        if fn not in where:
            where.append(fn)


def unregister():
    for where, fn in HANDLERS:
        if fn in where:
            where.remove(fn)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
