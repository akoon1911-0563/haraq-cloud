# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/New folder/main.py'],
    pathex=['C:/New folder'],
    binaries=[],
    datas=[('C:/New folder/blocked_walls', 'blocked_walls')],
    hiddenimports=['tracker', 'controller_engine', 'auth'],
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
    a.binaries,
    a.datas,
    [],
    name='AL_qowa_mod_Control_MW3_buda',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/New folder/app_icon.ico'],
)
