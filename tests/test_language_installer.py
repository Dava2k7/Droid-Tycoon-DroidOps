"""Guard setup-only language choice and persistence across packaging changes."""

from pathlib import Path
import re

from droidops.locale import LANGUAGES

PACKAGING = Path(__file__).resolve().parents[1] / "packaging"


def test_installer_language_codes_match_app():
    text = (PACKAGING / "DroidOps-Languages.nsh").read_text()
    values = set(re.findall(r'StrCpy \$R8 "([^"]+)"', text))
    assert values == set(LANGUAGES)
    assert 'FileOpen $R9 "$INSTDIR\\installed-language.txt" w' in text
    assert 'FileWrite $R9 "$R8' in text


def test_setup_invokes_language_dialog_and_persists_selection():
    for name in ("DroidOps-Language-Test.nsi", "DroidOps-Offline.nsi"):
        text = (PACKAGING / name).read_text()
        assert "!insertmacro DROIDOPS_INSTALL_LANGUAGES" in text
        assert "!insertmacro MUI_LANGDLL_DISPLAY" in text
        assert "!insertmacro DROIDOPS_WRITE_LANGUAGE" in text
        assert text.index("DROIDOPS_WRITE_LANGUAGE") > text.index("File /r")
