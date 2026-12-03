# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the single-file karm.exe.
# Build with:  pyinstaller karm.spec --clean --noconfirm

a = Analysis(
    ['automation.py'],
    pathex=['.'],
    binaries=[],
    datas=[],
    hiddenimports=['karm', 'karm.cli', 'karm.config', 'karm.launcher', 'karm.ui'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='karm',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX-packed executables trigger antivirus false positives far more often
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
