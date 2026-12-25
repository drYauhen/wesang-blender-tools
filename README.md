# WeSang Tools (Blender extension)

Eugene's helpers for the Blender video editor (VSE). Blender 5.3.

In Blender: Sequencer ▸ `N` ▸ tab **WeSang**.

| Module | Panel | What it does |
|---|---|---|
| `variants.py` | Variants | Quick full copies of the master edit (test cuts for Suno): New / open / render / delete |
| `formats.py` | Formats | The edit in 1:1, 4:3, 3:4, 4:5, 9:16 with black bars; one-click render with the render window |
| `links.py` | Links | Remembers each media file (Drive ID, size, content hash) on save; finds renamed or moved files when the project opens |
| `common.py` | — | Shared helpers: scene lookup, output names, render with window, clean file names |

User docs: Obsidian vault `WeVault/Tools/Blender/WeSang Tools Addon.md`.

## Install (dev)
The installed extension is a **symlink** to this folder:
`~/Library/Application Support/Blender/5.3/extensions/user_default/wesang_tools → ~/Projects/wesang-blender-tools`

After a code change: in Blender run `bpy.ops.preferences.addon_disable(module="bl_ext.user_default.wesang_tools")`, then `addon_enable(...)` (or restart Blender).

## Rules
- A new tool = a new module with `register()` / `unregister()`, added to `MODULES` in `__init__.py` (panel order = list order).
- Bump `version` in `blender_manifest.toml` and add a line to `CHANGELOG.md` with every change. Commit with a clear message.
- Test in Blender before committing. Never save Eugene's open `.blend` from code.
