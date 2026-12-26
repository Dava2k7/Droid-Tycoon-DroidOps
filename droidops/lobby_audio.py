"""Generate fixed shutdown alert phrases offline using Windows speech.
The existing four-second user-provided DroidOps chime is reused for 30 seconds.
"""

from io import BytesIO
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import wave
from .grouped_watch_audio import RATE, SAMPLE_WIDTH, CHANNELS, _read_pcm, _silence
from .resources import asset_path
from .locale import current_language
from .local_voice import voice_asset, fallback_warning

PHRASES = {
    "recognised": "Lobby menu recognised, shutdown commencing.",
    "not_detected": "Lobby menu not detected.",
}


def compose_alert(event, speech=b"", resource=asset_path):
    if event not in PHRASES:
        raise ValueError("Unknown lobby alert")
    data = speech
    if event == "not_detected":
        chime = _read_pcm(resource("droid_watch_group/chime.wav"))
        length = 30 * RATE * SAMPLE_WIDTH
        if not chime:
            raise ValueError("Missing chime")
        data += _silence(0.15) + (chime * (length // len(chime) + 1))[:length]
    if not data:
        return None
    stream = BytesIO()
    with wave.open(stream, "wb") as clip:
        clip.setparams((CHANNELS, SAMPLE_WIDTH, RATE, 0, "NONE", "not compressed"))
        clip.writeframes(data)
    return stream.getvalue()


def render_alert(event):
    speech = b""
    if event not in PHRASES:
        raise ValueError("Unknown lobby alert")
    language = current_language()
    if language != "en":
        translated = voice_asset(f"lobby_{event}.wav", resource=asset_path, language=language)
        if translated is not None:
            try:
                return compose_alert(event, _read_pcm(translated))
            except (OSError, ValueError, EOFError):
                fallback_warning(language, f"lobby_{event}.wav")
    # Only a fixed local phrase leaves this function. No network, no user text.
    if os.name == "nt" and not os.environ.get("DROIDOPS_HEALTH_CHECK"):
        try:
            with tempfile.TemporaryDirectory(prefix="droidops-lobby-") as folder:
                path = Path(folder) / "voice.wav"
                script = """
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
  $courtney = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Name -match 'Courtney' } | Select-Object -First 1
  if ($courtney) { $s.SelectVoice($courtney.VoiceInfo.Name) }
  else {
    try { $s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::Female, [System.Speech.Synthesis.VoiceAge]::Adult, 0, [System.Globalization.CultureInfo]::GetCultureInfo('en-GB')) } catch {}
  }
  $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(24000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
  $s.SetOutputToWaveFile($env:DROIDOPS_LOBBY_WAV, $format)
  $s.Speak($env:DROIDOPS_LOBBY_PHRASE)
  $s.SetOutputToNull()
} finally { $s.Dispose() }
"""
                exe = (
                    Path(os.environ["SystemRoot"])
                    / "System32/WindowsPowerShell/v1.0/powershell.exe"
                )
                env = dict(
                    os.environ, DROIDOPS_LOBBY_WAV=str(path), DROIDOPS_LOBBY_PHRASE=PHRASES[event]
                )
                subprocess.run(
                    [str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
                    env=env,
                    check=True,
                    timeout=12,
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                speech = _read_pcm(path)
        except (OSError, ValueError, subprocess.SubprocessError, KeyError):
            logging.getLogger("droid_watch").warning("Lobby voice unavailable", exc_info=True)
    if not speech:
        speech = _read_pcm(asset_path(f"lobby_{event}.wav"))
    return compose_alert(event, speech)
