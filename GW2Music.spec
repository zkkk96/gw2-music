# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build spec for GW2 Music (one-file GUI executable)."""

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

# mido uses MIDI file parsing only; exclude optional MIDI device backends.
hiddenimports = [
    module
    for module in collect_submodules("mido")
    if ".backends" not in module
]

datas = [
    ("profiles/instruments.json", "profiles"),
    ("examples/demo_scale.mid", "examples"),
    ("examples/demo_twinkle.mid", "examples"),
]
datas += copy_metadata("mido")

a = Analysis(
    ["ui/app.py"],
    pathex=[SPECPATH],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="GW2Music",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)