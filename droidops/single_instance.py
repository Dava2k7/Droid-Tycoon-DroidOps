"""Keep the normal GUI to one running instance per Windows user."""

from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths


def acquire_gui_lock(directory=None):
    if directory is None:
        directory = (
            Path(
                QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
            )
            / "DroidTycoonAutoClicker"
        )
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(directory / "droidops-gui.lock"))
    # Long-running GUI lock; Qt can still detect a dead owning process.
    lock.setStaleLockTime(0)
    return lock if lock.tryLock(0) else None
