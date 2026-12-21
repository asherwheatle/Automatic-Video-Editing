# PyInstaller recipe. Run from the project folder: pyinstaller packaging/sermon-editor.spec
# The result is in dist/: "Sermon Editor" (Windows folder or macOS app).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
MAC = sys.platform == "darwin"
ICON = str(ROOT / "packaging" / ("icon.icns" if MAC else "icon.ico"))

datas = [
    (str(ROOT / "sermon_editor" / "static"), "sermon_editor/static"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "data" / "bibles" / "bsb.txt"), "data/bibles"),     # never the private folder
    *collect_data_files("faster_whisper"),      # the voice activity model
    *collect_data_files("imageio_ffmpeg"),      # FFmpeg
]
binaries = [*collect_dynamic_libs("ctranslate2"), *collect_dynamic_libs("onnxruntime")]

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=["uvicorn.lifespan.on", "uvicorn.protocols.http.h11_impl", "uvicorn.loops.asyncio",
                   "uvicorn.protocols.websockets.auto", "tkinter", "tkinter.filedialog"],
    excludes=["pytest", "_pytest", "matplotlib", "IPython", "nvidia", "torch", "pandas"],
)
pyz = PYZ(a.pure)

# A window program for the users, and a console program for the commands and the file dialog.
app = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Sermon Editor", console=False, icon=ICON,
          upx=False, argv_emulation=False)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="sermon-editor", console=True, icon=ICON, upx=False)
folder = COLLECT(app, cli, a.binaries, a.datas, name="Sermon Editor", upx=False)

if MAC:
    BUNDLE(folder, name="Sermon Editor.app", icon=ICON, bundle_identifier="org.sermon-editor.app",
           info_plist={"CFBundleShortVersionString": "0.4.0", "LSMinimumSystemVersion": "12.0",
                       "NSHighResolutionCapable": True})
