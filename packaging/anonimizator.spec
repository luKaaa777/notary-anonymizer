# PyInstaller recipe for Anonimizator.exe. Run from the project folder:
#   pyinstaller --noconfirm --distpath dist --workpath build/pyinstaller packaging/anonimizator.spec
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(SPECPATH, "launcher.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "app", "static"), os.path.join("app", "static"))]
    + collect_data_files("docx"),
    binaries=collect_dynamic_libs("pymupdf"),
    hiddenimports=collect_submodules("uvicorn") + collect_submodules("app"),
    excludes=["tkinter", "pytest", "_pytest", "PIL"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Anonimizator",
    icon=os.path.join(ROOT, "build", "icon.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Anonimizator", upx=False)
