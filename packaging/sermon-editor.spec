# PyInstaller recipe. Run from the project folder: pyinstaller packaging/sermon-editor.spec
# The result is in dist/: "Sermon Editor" (Windows folder or macOS app).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
MAC = sys.platform == "darwin"
ICON = str(ROOT / "packaging" / ("icon.icns" if MAC else "icon.ico"))

sys.path.insert(0, str(ROOT / "packaging"))
from notices import write as write_notices  # noqa: E402

datas = [
    (str(write_notices(ROOT, ROOT / "build" / "THIRD-PARTY-NOTICES.txt")), "."),
    (str(ROOT / "sermon_editor" / "static"), "sermon_editor/static"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "data" / "bibles" / "bsb.txt"), "data/bibles"),     # never the private folder
    *collect_data_files("faster_whisper"),      # the voice activity model
]
import imageio_ffmpeg  # noqa: E402

# FFmpeg is a program, not data: a binary keeps its permission to run on macOS.
ffmpeg = Path(imageio_ffmpeg.__file__).parent / "binaries"
binaries = [*collect_dynamic_libs("ctranslate2"), *collect_dynamic_libs("onnxruntime"),
            *[(str(f), "imageio_ffmpeg/binaries") for f in ffmpeg.iterdir() if f.name.startswith("ffmpeg")]]

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=["uvicorn.lifespan.on", "uvicorn.protocols.http.h11_impl", "uvicorn.loops.asyncio",
                   "uvicorn.protocols.websockets.auto", "tkinter", "tkinter.filedialog",
                   "imageio_ffmpeg.binaries"],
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
                       "NSHighResolutionCapable": True,
                       "LSUIElement": True})    # no Dock icon: the application has no window of its own
