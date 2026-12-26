"""Common locale contract, tested independently of Windows or audio hardware."""

import pytest
from droidops.locale import LANGUAGES, current_language, normalize_language, set_language, tess_code


@pytest.mark.parametrize(
    "given,expected,tess",
    [
        (None, "en", "eng"),
        ("unknown", "en", "eng"),
        ("en-GB", "en", "eng"),
        ("es-MX", "es", "spa"),
        ("fr_FR", "fr", "fra"),
        ("DE", "de", "deu"),
        ("pt_BR", "pt-BR", "por"),
        ("it-IT", "it", "ita"),
    ],
)
def test_locale_normalisation(given, expected, tess):
    assert normalize_language(given) == expected
    assert tess_code(expected) == tess


def test_locale_switch_and_back():
    try:
        for key in LANGUAGES:
            assert set_language(key) == key
            assert current_language() == key
            assert tess_code() == tess_code(key)
    finally:
        set_language("en")
    assert current_language() == "en"
