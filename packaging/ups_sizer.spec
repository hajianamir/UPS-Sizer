# Build on Windows using: pyinstaller packaging/ups_sizer.spec
# This specification has not been verified on Windows.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
catalogs = [(str(root / 'ups_sizer' / 'catalogs'), 'ups_sizer/catalogs')]
a = Analysis([str(root / 'run_app.py')], pathex=[str(root)], binaries=[],
             datas=catalogs + collect_data_files('matplotlib'), hiddenimports=[],
             hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='UPSSizer', debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False, console=False,
          icon=str(root / 'assets' / 'app.ico'))
