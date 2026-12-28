# -*- coding: utf-8 -*-
"""PyInstaller spec for the Windows desktop build (ticket #9, onedir).

PyInstaller compiles this file from its bytes, so the PEP 263 coding line above
must stay: the app name has to be Chinese. Build steps live in
packaging/windows/README.md; output is build/dist/<app name>/<app name>.exe.
SPECPATH is injected by PyInstaller and points at this file's directory.
"""

from pathlib import Path

APP_NAME = "帧记"

ROOT = Path(SPECPATH).parents[1]
HERE = Path(SPECPATH)
ICON = HERE / "帧记.ico"

a = Analysis(
    [str(HERE / "entry.py")],
    pathex=[str(ROOT)],
    binaries=[],
    # Only the web assets ship with the app. Project data, media and .env live
    # in the user data directory, which is never part of the build tree.
    datas=[(str(ROOT / "note_transcription" / "web"), "note_transcription/web")],
    hiddenimports=[],
    # Stdlib corners the desktop app never imports; keeps the bundle honest.
    excludes=["tkinter", "unittest", "doctest", "pydoc", "test"],
    runtime_hooks=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    strip=False,
    upx=False,
    # Double-clicking must not open a console; output goes to desktop.log.
    console=False,
    icon=str(ICON) if ICON.is_file() else None,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP_NAME)
