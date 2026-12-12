# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

_tessdata_dir = os.environ.get("TESSDATA_BUNDLE_DIR", "")
_tessdatas = []
if _tessdata_dir:
    _td = Path(_tessdata_dir)
    for _name in ("eng.traineddata", "spa.traineddata"):
        _p = _td / _name
        if _p.is_file():
            _tessdatas.append((str(_p), "tesseract/tessdata"))

_src_hidden = collect_submodules("src")
# ensure critical modules are included even when collect_submodules is incomplete
for _m in ["src.runtime_env", "src.cli", "src.converter", "src.cleanup", "src.detect", "src.htmlutil", "src.gui", "src.__main__"]:
    if _m not in _src_hidden:
        _src_hidden.append(_m)

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=_tessdatas,
    hiddenimports=_src_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='pdf2epub-kobo',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

cli_a = Analysis(
    ['cli_main.py'],
    pathex=['.'],
    binaries=[],
    datas=_tessdatas,
    hiddenimports=_src_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
cli_pyz = PYZ(cli_a.pure)
cli_exe = EXE(
    cli_pyz,
    cli_a.scripts,
    [],
    exclude_binaries=True,
    name='pdf2epub-kobo-cli',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    cli_exe,
    a.binaries,
    a.datas,
    cli_a.binaries,
    cli_a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='pdf2epub-kobo',
)
