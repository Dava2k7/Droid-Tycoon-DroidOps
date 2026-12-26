"""Synthetic multilingual OCR smoke tests, not evidence of actual game HUD text."""

from pathlib import Path
import os

import pytest
from PIL import Image, ImageDraw, ImageFont

from droidops.locale import LANGUAGES, current_language, set_language, tess_code
from droidops.localized_watch import local_matches, tess_language, word_spans
from droidops.droid_alert import Word, DroidMatch, UncertainMatchConfirmation, recognise
from droidops.resources import asset_path


@pytest.fixture(autouse=True)
def restore_locale():
    previous = current_language()
    yield
    set_language(previous)


def synthetic_words(line):
    x = 10
    result = []
    for token in line.split():
        width = len(token) * 10
        result.append(Word(token, (x, 15, x + width, 35)))
        x += width + 8
    return result


@pytest.mark.parametrize(
    ("language", "line"),
    [
        ("es", "droide kyber mítico"),
        ("fr", "droïde kyber mythique"),
        ("de", "mythischer kyber droide"),
        ("pt-BR", "droide kyber mítico"),
        ("it", "droide kyber mitico"),
    ],
)
def test_exact_local_phrase_requires_two_frames(language, line):
    set_language(language)
    results = local_matches(synthetic_words(line), Word, DroidMatch)
    assert len(results) == 1
    assert results[0].pair == "Kyber Mythic"
    assert all(w.approximate for w in results[0].labels)
    gate = UncertainMatchConfirmation()
    assert gate.confirm(results, 10.0) == []
    assert gate.confirm(results, 10.0) == []
    assert gate.confirm(results, 10.2) == results


@pytest.mark.parametrize(
    ("language", "line"),
    [
        ("fr", "droïde arc en ciel légendaire"),
        ("pt-BR", "droide arco íris lendário"),
    ],
)
def test_multiword_variants(language, line):
    results = local_matches(synthetic_words(line), Word, DroidMatch, language)
    assert [r.pair for r in results] == ["Rainbow Legendary"]


def test_marker_and_same_row_required():
    set_language("es")
    for line in ("kyber mítico", "droide kyber cristales mítico", "droide kyber mítiço"):
        assert not local_matches(synthetic_words(line), Word, DroidMatch)
    words = synthetic_words("droide kyber mítico")
    words[2] = Word(words[2].text, (words[2].box[0], 65, words[2].box[2], 85))
    assert not local_matches(words, Word, DroidMatch)


def test_locale_isolation_and_accent_preservation():
    _, parts = word_spans("DORÉ DROÏDE LÉGENDAIRE", "fr")
    assert [p.group() for p in parts] == ["doré", "droïde", "légendaire"]
    assert not local_matches(synthetic_words("droïde kyber mythique"), Word, DroidMatch, "es")
    assert not local_matches(synthetic_words("droide kyber mítico"), Word, DroidMatch, "en")


def test_model_files_and_explicit_fallback(tmp_path):
    for language in LANGUAGES:
        code = tess_code(language)
        assert (asset_path("tessdata") / f"{code}.traineddata").is_file()
        assert tess_language(asset_path("tessdata"), language) == (
            "eng" if code == "eng" else f"{code}+eng"
        )
        assert tess_language(tmp_path, language) == "eng"


@pytest.mark.parametrize(
    ("language", "line"),
    [
        ("es", "Droide Kyber mítico"),
        ("fr", "Droïde Kyber mythique"),
        ("de", "Mythischer Kyber Droide"),
        ("pt-BR", "Droide Kyber mítico"),
        ("it", "Droide Kyber mitico"),
    ],
)
def test_real_tesseract_model_with_synthetic_notification(language, line):
    native = pytest.importorskip("tesserocr")
    font_path = (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf"
        if os.name == "nt"
        else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    )
    if not font_path.is_file():
        pytest.skip("Synthetic notification regression font unavailable")
    set_language(language)
    image = Image.new("RGB", (1100, 135), (8, 12, 20))
    ImageDraw.Draw(image).text(
        (15, 38),
        line,
        font=ImageFont.truetype(str(font_path), 32),
        fill=(255, 200, 230),
    )
    with native.PyTessBaseAPI(
        path=str(asset_path("tessdata")),
        lang=tess_language(asset_path("tessdata")),
        oem=native.OEM.LSTM_ONLY,
        psm=native.PSM.SPARSE_TEXT,
    ) as engine:
        fast, pending = recognise(engine, None, (0, 0), image=image, return_uncertain=True)
    assert not fast
    assert "Kyber Mythic" in {match.pair for match in pending}


@pytest.mark.parametrize("language", [l for l in LANGUAGES if l != "en"])
def test_english_notification_still_recognised_when_other_app_language_selected(language):
    native = pytest.importorskip("tesserocr")
    font_path = (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf"
        if os.name == "nt"
        else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    )
    if not font_path.is_file():
        pytest.skip("Synthetic notification regression font unavailable")
    set_language(language)
    image = Image.new("RGB", (1100, 135), (8, 12, 20))
    ImageDraw.Draw(image).text(
        (15, 38),
        "Kyber Droid Mythic has spawned at the Sandcrawler",
        font=ImageFont.truetype(str(font_path), 30),
        fill=(255, 200, 230),
    )
    with native.PyTessBaseAPI(
        path=str(asset_path("tessdata")),
        lang=tess_language(asset_path("tessdata")),
        oem=native.OEM.LSTM_ONLY,
        psm=native.PSM.SPARSE_TEXT,
    ) as engine:
        fast, pending = recognise(engine, None, (0, 0), image=image, return_uncertain=True)
    assert "Kyber Mythic" in {match.pair for match in fast}
