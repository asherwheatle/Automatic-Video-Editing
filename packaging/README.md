# Build the installers

GitHub makes the installers automatically (`.github/workflows/build.yml`).
At each push, it builds the Windows and macOS versions and tests them on clean computers without a GPU.
The installers are in the **Artifacts** of the run.

## Publish a version

1. Change the version in `sermon_editor/__init__.py` and in `packaging/sermon-editor.spec` (`CFBundleShortVersionString`).
2. Merge the change into `main`.
3. Push a tag with the same version:

   ```
   git tag v0.4.0
   git push origin v0.4.0
   ```

4. GitHub makes a **draft** release with the two installers. Examine it, then click **Publish release**.
   After that, the start page of earlier versions shows that the new version is available, with a link to it.
   A draft or a pre-release does not cause this notice. The version in step 1 must be the same as the tag, or the new version also shows the notice.

## Build on your own computer

Windows:

```
uv sync --group build
uv run --no-sync pyinstaller --noconfirm --clean packaging/sermon-editor.spec
iscc /DVersion=0.4.0 packaging\windows.iss
```

`iscc` comes from [Inno Setup](https://jrsoftware.org/isinfo.php) (free). The first two commands make `dist/Sermon Editor`, which operates without the installer.
On macOS, the same `pyinstaller` command makes `dist/Sermon Editor.app`.

To test a build: `python packaging/smoke_test.py "dist/Sermon Editor"`.
The test makes a short video with synthesized speech, analyzes it, exports it and starts the server.
It downloads the speech model (1.6 GB) to a temporary folder. To keep the model for a second test, set `SMOKE_DATA` to a folder.

## Parts

| File | Function |
|---|---|
| `sermon-editor.spec` | PyInstaller recipe. It makes two programs: `Sermon Editor` (no console window) and `sermon-editor` (commands and the file dialog). |
| `windows.iss` | Inno Setup recipe for the Windows installer. It installs for the current user, without administrator permission. |
| `notices.py` | Writes `THIRD-PARTY-NOTICES.txt` with the licenses of all the parts. The build includes it. |
| `smoke_test.py` | Test of a built program |
| `make_icon.py` | Draws the icon files |

The installers do not include the speech model or the NVIDIA libraries.
The application downloads the model at the first analysis. The NVIDIA libraries are an option in **Settings**.

FFmpeg in the installers has the GPL version 3 license. The notices file includes its license text and the location of its source code.
