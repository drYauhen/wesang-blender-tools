"""WeSang Tools — Eugene's helpers for the Blender video editor.

Sequencer > N > tab "WeSang". Each tool is its own module with its own panel:
- variants.py — quick copies of the master edit (Suno test cuts)
- formats.py  — the edit in other aspect ratios with black bars
- links.py    — finds renamed or moved media again
Add a new tool: make a module with register()/unregister() and add it to MODULES.
Panels show in the order of MODULES.
"""

from . import common, variants, formats, links

MODULES = (common, variants, formats, links)


def register():
    for m in MODULES:
        m.register()


def unregister():
    for m in reversed(MODULES):
        m.unregister()
