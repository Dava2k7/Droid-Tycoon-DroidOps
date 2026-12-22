from pathlib import Path
from types import SimpleNamespace

from droidops import droid_alert as scanner


class Timer:
    def __init__(self):
        self.active = False
        self.starts = 0

    def isActive(self):
        return self.active

    def start(self):
        self.active = True
        self.starts += 1

    def stop(self):
        self.active = False


def test_blocked_warning_is_once_per_episode_and_cancels_stale_queue(monkeypatch):
    queued, cancelled, state = [], [], []
    monkeypatch.setattr(
        scanner,
        "audio",
        lambda: SimpleNamespace(
            enqueue=lambda key, path, valid: queued.append((key, path, valid)),
            cancel=lambda key, **kwargs: cancelled.append((key, kwargs)),
        ),
    )
    token = object()
    host = SimpleNamespace(
        active=True,
        cancel=token,
        watch_visible=True,
        blocked_warned=False,
        blocked_warning_timer=Timer(),
        settings=SimpleNamespace(value=lambda *a, **k: True),
        resource=lambda name: Path(name),
        set_state=state.append,
        last_match="",
        health_degraded=False,
    )
    for _ in range(3):
        scanner.DroidAlert.on_visibility_changed(host, token, False)
    assert host.blocked_warning_timer.starts == 1
    host.blocked_warning_timer.active = False
    scanner.DroidAlert.announce_blocked_area(host)
    scanner.DroidAlert.announce_blocked_area(host)
    assert len(queued) == 1
    assert queued[0][0] == scanner.BLOCKED_WARNING_KEY
    assert queued[0][1].name == "watch_area_unseen.wav"
    assert queued[0][2]()
    scanner.DroidAlert.on_visibility_changed(host, token, True)
    assert not queued[0][2]()
    assert cancelled[0][0] == scanner.BLOCKED_WARNING_KEY
    scanner.DroidAlert.on_visibility_changed(host, token, False)
    assert host.blocked_warning_timer.starts == 2
    scanner.DroidAlert.announce_blocked_area(host)
    assert len(queued) == 2


def test_recovered_area_and_disabled_voice_dont_announce(monkeypatch):
    calls = []
    monkeypatch.setattr(
        scanner, "audio", lambda: SimpleNamespace(enqueue=lambda *a, **k: calls.append(a))
    )
    host = SimpleNamespace(
        active=True,
        cancel=object(),
        watch_visible=True,
        blocked_warned=False,
        settings=SimpleNamespace(value=lambda *a, **k: False),
    )
    scanner.DroidAlert.announce_blocked_area(host)
    host.watch_visible = False
    scanner.DroidAlert.announce_blocked_area(host)
    assert not calls
