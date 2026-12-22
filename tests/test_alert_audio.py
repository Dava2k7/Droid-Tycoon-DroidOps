from pathlib import Path
from types import SimpleNamespace

from droidops.alert_audio import AlertAudio


def test_ready_notification_only_starts_one_voice():
    calls = []
    sound = SimpleNamespace(
        Status=SimpleNamespace(Ready=1, Error=2),
        status=lambda: 1,
        play=lambda: calls.append("play"),
    )
    player = SimpleNamespace(
        sound=sound,
        sender=lambda: sound,
        started=False,
        queued_at={},
        current=(("watch", "Rainbow Epic"), Path("rainbow_epic.wav"), None, None),
        failed=lambda: calls.append("error"),
    )
    AlertAudio.loaded(player)
    AlertAudio.loaded(player)
    assert calls == ["play"]
