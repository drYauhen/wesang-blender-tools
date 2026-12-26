# Changelog

## 0.6.0 — 2026-12-26
- Links: an MP4, MOV or M4A is also known by its picture and sound alone, as a PNG was before, so a note written into the file may change.

## 0.5.0 — 2026-12-25
- Links: tells PinShell which files a project uses (one small list per project, replaced on open and save), so PinShell can warn before one is renamed, moved or deleted.

## 0.4.0 — 2026-12-25
- Links: media renamed or moved outside Blender is found again when the project opens (Google Drive ID, then size + content hash). Buttons: Find Missing Files, Search Whole Disk. A PNG is compared by its picture data, so service text inside it may change.

## 0.3.0 — 2026-12-14
- Moved to its own repo; code split into modules (`common`, `variants`, `formats`). Installed through a symlink.

## 0.2.1 — 2026-12-14
- A format's length follows its edit when the format is on screen (and on Render).

## 0.2.0 — 2026-12-14
- Variants panel: New from master (auto numbering), open, render 16:9, delete (with its formats, confirm).

## 0.1.4 — 2026-12-14
- Render window shows the frames (opened with the format scene active).

## 0.1.3 — 2026-12-14
- Clean output names (`name_1x1.mp4`, no frame numbers).

## 0.1.2 — 2026-12-14
- Render runs as a normal render job with the render window, Blender stays usable.

## 0.1.1 — 2026-12-14
- Formats work on the edit shown in the timeline (workspace sequencer scene).

## 0.1.0 — 2026-12-14
- First version: Formats 1:1, 4:3, 3:4, 4:5, 9:16 with black bars.
