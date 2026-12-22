"""Run the live scanner loop on an in-memory rendered notification."""

import threading
import time
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont
import pytest

from droidops import droid_alert as scanner


def test_watch_loop_emits_exactly_one_fast_alert_and_records_evidence(monkeypatch):
    pytest.importorskip("tesserocr")
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if not font.exists():
        pytest.skip("Test font not installed")
    im = Image.new("RGB", (1280, 120), (8, 12, 20))
    ImageDraw.Draw(im).text(
        (12, 30),
        "Kyber Droid Mythic has spawned at the Sandcrawler",
        font=ImageFont.truetype(str(font), 30),
        fill=(255, 171, 220),
        stroke_width=1,
        stroke_fill="black",
    )
    pixels = im.tobytes("raw", "BGRX")
    frame = SimpleNamespace(size=im.size, bgra=pixels, raw=pixels)
    found, failures, evidence = [], [], []
    cancelled = threading.Event()

    class Evidence:
        def __init__(self, **kwargs):
            pass

        def submit(self, image, kind, label, captured_at, *, gap):
            evidence.append((kind, label, captured_at))

        def stop(self):
            pass

    def capture(region, stop, finished, publish, has_backlog):
        publish((time.monotonic(), (1, 42, region), frame))
        # Give the full detection path time to finish before stopping.
        if not finished.wait(1.0):
            stop.set()

    monkeypatch.setattr(scanner, "EvidenceWriter", Evidence)
    monkeypatch.setattr(
        scanner,
        "VisualLabelBank",
        lambda **kw: SimpleNamespace(templates={}, learn=lambda *a: None),
    )
    host = SimpleNamespace(
        capture_frames=capture,
        resource=scanner.asset_path,
        secondary_ocr=False,
        save_evidence=True,
        found=SimpleNamespace(emit=lambda _, pair: found.append(pair)),
        failed=SimpleNamespace(emit=lambda _, error: failures.append(error)),
        health_changed=SimpleNamespace(emit=lambda *a: None),
    )
    scanner.DroidAlert.watch(host, (0, 0, 1280, 120), cancelled)
    assert not failures
    assert found == ["Kyber Mythic"]
    assert [(kind, label) for kind, label, _ in evidence] == [("confirmed", "Kyber Mythic")]
