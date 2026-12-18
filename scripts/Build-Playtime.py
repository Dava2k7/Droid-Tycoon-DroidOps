"""Build a side-by-side Windows launcher using the installed DroidOps 1.0.54 runtime."""

import io
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAIN = """import ctypes
from multiprocessing import freeze_support

if __name__ == "__main__":
    freeze_support()
    try:
        from droidops.launcher import main
        result = main()
    except (Exception, SystemExit) as error:
        if not isinstance(error, SystemExit) or error.code not in (0, None):
            ctypes.windll.user32.MessageBoxW(None, str(error), "DroidOps - Playtime Reward", 16)
        raise
    raise SystemExit(result)
"""


def build(destination):
    runtime = Path(sys.executable).resolve().parent
    if not (runtime.parent / "droidops/assets/tessdata/eng.traineddata").is_file():
        raise SystemExit("Build with the python.exe from the installed DroidOps runtime folder.")
    distlib = runtime / "Lib/site-packages/pip/_vendor/distlib"
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("__main__.py", MAIN)
        for module in sorted((ROOT / "droidops").glob("*.py")):
            archive.write(module, module.relative_to(ROOT))
        for name in ("LICENSE", "PRIVACY.md", "THIRD_PARTY_NOTICES.md", "docs/USER_GUIDE.md"):
            archive.write(ROOT / name, name)
        archive.write(distlib / "LICENSE.txt", "distlib-LICENSE.txt")
    stub = (distlib / "w64.exe").read_bytes()
    command = f'#!"{runtime / "pythonw.exe"}" -I -B\r\n'.encode("utf-8")
    destination.write_bytes(stub + command + payload.getvalue())


if __name__ == "__main__":
    build(Path(sys.argv[1]))
