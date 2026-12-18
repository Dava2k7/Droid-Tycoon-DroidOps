"""Resource paths for source, wheel and frozen application installs."""

from pathlib import Path
import sys
from zipimport import zipimporter


def asset_path(name):
    if isinstance(__loader__, zipimporter) and __loader__.archive.lower().endswith(".exe"):
        # The side-by-side launcher uses the installed DroidOps runtime and assets.
        return Path(sys.executable).resolve().parents[1] / "droidops" / "assets" / name
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / "assets" / name
