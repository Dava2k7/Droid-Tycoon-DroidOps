"""One GUI-thread playback queue for Droid Watch, timer voices and warning tones."""

from collections import deque
import logging
import time
from pathlib import Path
import pkgutil

from PySide6.QtCore import QDir, QObject, QTemporaryFile, QTimer, QUrl
from PySide6.QtWidgets import QApplication

from .local_voice import resolve_source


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
        self.started = False
        self.generated_clip = None
        self.queued_at = {}
        self.delay = QTimer(self, singleShot=True)
        self.delay.timeout.connect(self.advance)

    def enqueue(self, key, source, valid=lambda: True, error=None):
        item = (key, resolve_source(key, source), valid, error)
        self.queued_at[id(item)] = time.monotonic()
        self.queue.append(item)
        self.advance()

    def cancel(self, key, stop=False):
        self.cancel_matching(lambda candidate: candidate == key, stop)

    def cancel_matching(self, predicate, stop=False):
        for item in self.queue:
            if predicate(item[0]):
                self.queued_at.pop(id(item), None)
        self.queue = deque(item for item in self.queue if not predicate(item[0]))
        if stop and self.current and predicate(self.current[0]):
            self.finish()

    def path(self, name):
        if isinstance(name, bytes):
            clip = QTemporaryFile(str(Path(QDir.tempPath()) / "droidops-group-XXXXXX.wav"), self)
            self.generated_clip = clip
            if not clip.open() or clip.write(name) != len(name):
                raise OSError("Cannot save grouped alert")
            clip.close()
            return clip.fileName()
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
                self.queued_at.pop(id(item), None)
                continue
            self.current = item
            self.started = False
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
        if sound.status() == sound.Status.Ready and not self.started:
            self.started = True
            queued = self.queued_at.pop(id(self.current), time.monotonic())
            logging.getLogger("droid_watch").info(
                "audio_start key=%s clip=%s queue_ms=%.0f",
                self.current[0],
                "grouped-watch.wav"
                if isinstance(self.current[1], bytes)
                else Path(self.current[1]).name,
                1000 * (time.monotonic() - queued),
            )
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
        if self.current:
            self.queued_at.pop(id(self.current), None)
            if self.started:
                logging.getLogger("droid_watch").info("audio_end key=%s", self.current[0])
        self.current = None
        if sound:
            sound.stop()
            sound.deleteLater()
        if self.generated_clip is not None:
            self.generated_clip.deleteLater()
            self.generated_clip = None
        self.delay.start(pause)
