# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Holoo Assistant (دستیار هلو), Windows onedir.

Build via packaging/build_exe.bat (preferred) or:
    pyinstaller --noconfirm installer/holoo_assistant.spec
"""
import os

# SPECPATH is injected by PyInstaller = directory holding this spec file.
_sp = globals().get("SPECPATH")
ROOT = os.path.abspath(os.path.join(_sp, "..")) if _sp else os.getcwd()

datas = [
    (os.path.join(ROOT, "templates"), "templates"),
    (os.path.join(ROOT, "static"), "static"),
    # Vazirmatn fonts are shared with the main program (../برنامه/...).
    (os.path.join(ROOT, "..", "برنامه", "static", "fonts"), "fonts"),
]
hidden = ["pyodbc"]
# NOTE: the asyncio-compat helper module was removed in waitress 3.x;
# listing it as a hidden import makes PyInstaller print a harmless ERROR.
for extra in ("waitress", "waitress.adjustments"):
    hidden.append(extra)

a = Analysis(
    [os.path.join(ROOT, "run_app.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HolooAssistant",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,               # windowed app — no black console on start
    disable_windowed_traceback=False,
    icon=os.path.join(ROOT, "installer", "app_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="HolooAssistant",
)
