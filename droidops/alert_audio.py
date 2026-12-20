"""One GUI-thread playback queue for Droid Watch, timer voices and warning tones."""

from collections import deque
from pathlib import Path
import pkgutil

from PySide6.QtCore import QDir, QObject, QTemporaryFile, QTimer, QUrl
from PySide6.QtWidgets import QApplication


def audio():
    app = QApplication.instance()
    if not hasattr(app, "_alert_audio"):
        app._alert_audio = AlertAudio(app)
    return app._alert_audio


class AlertAudio(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.queue = deque()
        self.files = {}
        self.current = self.sound = None
        self.delay = QTimer(self, singleShot=True)
        self.delay.timeout.connect(self.advance)

    def enqueue(self, key, source, valid=lambda: True, error=None):
        self.queue.append((key, source, valid, error))
        self.advance()

    def cancel(self, key, stop=False):
        self.queue = deque(item for item in self.queue if item[0] != key)
        if stop and self.current and self.current[0] == key:
            self.finish()

    def path(self, name):
        if isinstance(name, Path):
            return str(name)
        if name not in self.files:
            clip = QTemporaryFile(str(Path(QDir.tempPath()) / "droidops-alert-XXXXXX.wav"), self)
            data = pkgutil.get_data("droidops", name)
            if not data or not clip.open() or clip.write(data) != len(data):
                raise OSError("Cannot read alert recording")
            clip.close()
            self.files[name] = clip
        return self.files[name].fileName()

    def advance(self):
        if self.current or self.delay.isActive():
            return
        while self.queue:
            item = self.queue.popleft()
            if not item[2]():
                continue
            self.current = item
            if item[1] is None:
                QApplication.beep()
                self.finish(1000)
                return
            try:
                from PySide6.QtMultimedia import QSoundEffect

                path = self.path(item[1])
                sound = self.sound = QSoundEffect(self)
                sound.playingChanged.connect(self.changed)
                sound.statusChanged.connect(self.loaded)
                sound.setSource(QUrl.fromLocalFile(path))
            except (ImportError, RuntimeError, OSError):
                self.failed()
            return

    def loaded(self):
        sound = self.sound
        if sound is None or self.sender() is not sound:
            return
        if sound.status() == sound.Status.Ready:
            sound.play()
        elif sound.status() == sound.Status.Error:
            self.failed()

    def changed(self):
        if self.sound and self.sender() is self.sound and not self.sound.isPlaying():
            self.finish()

    def failed(self):
        callback = self.current[3]
        self.finish(1000)
        QApplication.beep()
        if callback:
            callback()

    def finish(self, pause=150):
        sound, self.sound = self.sound, None
        self.current = None
        if sound:
            sound.stop()
            sound.deleteLater()
        self.delay.start(pause)
