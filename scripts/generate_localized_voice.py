"""Render offline release speech using Piper; only finished WAVs ship.

Build-time usage: python scripts/generate_localized_voice.py MODEL_FOLDER [LANGUAGE...]
Model folder contains the .onnx and companion .onnx.json downloaded from the
rhasspy/piper-voices model repository, as documented in ATTRIBUTION.txt.
Runtime needs neither Piper nor a speech engine.
"""

from __future__ import annotations
import sys
import wave
from pathlib import Path
import json
import numpy as np
import onnxruntime
from piper_tts import PiperVoice, SynthesisConfig
from piper_tts.config import PiperConfig

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from droidops.droid_catalog import VARIANT_NAMES, RARITY_NAMES

MODELS = {
    "es": ("es_ES-sharvard-medium", 1),
    "fr": ("fr_FR-siwis-medium", 0),
    "de": ("de_DE-thorsten-medium", 0),
    "pt-BR": ("pt_BR-faber-medium", 0),
    "it": ("it_IT-paola-medium", 0),
}
# Gender and number are linguistically inflected. Keep fictional variant names.
VARIANTS = {
    "es": (
        "básico|básicos",
        "dorado|dorados",
        "de diamante",
        "arcoíris",
        "Beskar",
        "galáctico|galácticos",
        "Stellar",
        "Kyber",
        "Scourge",
    ),
    "fr": (
        "standard|standards",
        "doré|dorés",
        "de diamant",
        "arc-en-ciel",
        "Beskar",
        "galactique|galactiques",
        "Stellar",
        "Kyber",
        "Scourge",
    ),
    "de": (
        "Standard",
        "Gold",
        "Diamant",
        "Regenbogen",
        "Beskar",
        "Galaxis",
        "Stellar",
        "Kyber",
        "Scourge",
    ),
    "pt-BR": (
        "padrão|padrão",
        "dourado|dourados",
        "de diamante",
        "arco-íris",
        "Beskar",
        "galáctico|galácticos",
        "Stellar",
        "Kyber",
        "Scourge",
    ),
    "it": (
        "base",
        "dorato|dorati",
        "di diamante",
        "arcobaleno",
        "Beskar",
        "galattico|galattici",
        "Stellar",
        "Kyber",
        "Scourge",
    ),
}
RARITIES = {
    "es": (
        "común|comunes",
        "raro|raros",
        "épico|épicos",
        "legendario|legendarios",
        "mítico|míticos",
    ),
    "fr": (
        "commun|communs",
        "rare|rares",
        "épique|épiques",
        "légendaire|légendaires",
        "mythique|mythiques",
    ),
    "de": (
        "gewöhnlicher|gewöhnliche",
        "seltener|seltene",
        "epischer|epische",
        "legendärer|legendäre",
        "mythischer|mythische",
    ),
    "pt-BR": ("comum|comuns", "raro|raros", "épico|épicos", "lendário|lendários", "mítico|míticos"),
    "it": ("comune|comuni", "raro|rari", "epico|epici", "leggendario|leggendari", "mitico|mitici"),
}
NOUNS = {
    "es": ("droide", "droides"),
    "fr": ("droïde", "droïdes"),
    "de": ("Droide", "Droiden"),
    "pt-BR": ("droide", "droides"),
    "it": ("droide", "droidi"),
}
# A standalone string is synthesized naturally as a spoken fragment.
FIXED = {
    "es": {
        "and": "y",
        "detected_singular": "detectado",
        "detected_plural": "detectados",
        "watch_area_unseen": "Droid Watch no puede ver el área de notificaciones.",
        "drop_reminder_kyber": "La aparición de Kyber es en un minuto.",
        "drop_reminder_mythic": "La aparición mítica es en un minuto.",
        "drop_reminder_stellar": "La aparición de Stellar es en un minuto.",
        "lobby_recognised": "Menú de la sala reconocido. Iniciando el apagado.",
        "lobby_not_detected": "No se ha detectado el menú de la sala.",
        "world_mission": "Alerta de misión mundial.",
        "rebirth": "Tu base está lista para renacer.",
    },
    "fr": {
        "and": "et",
        "detected_singular": "détecté",
        "detected_plural": "détectés",
        "watch_area_unseen": "Droid Watch ne voit pas la zone de notification.",
        "drop_reminder_kyber": "Apparition de Kyber dans une minute.",
        "drop_reminder_mythic": "Apparition mythique dans une minute.",
        "drop_reminder_stellar": "Apparition de Stellar dans une minute.",
        "lobby_recognised": "Menu du salon reconnu. Arrêt de l’ordinateur en cours.",
        "lobby_not_detected": "Menu du salon non détecté.",
        "world_mission": "Alerte de mission mondiale.",
        "rebirth": "Ta base est prête à renaître.",
    },
    "de": {
        "and": "und",
        "detected_singular": "erkannt",
        "detected_plural": "erkannt",
        "watch_area_unseen": "Droid Watch kann den Benachrichtigungsbereich nicht sehen.",
        "drop_reminder_kyber": "Kyber erscheint in einer Minute.",
        "drop_reminder_mythic": "Mythischer Drop in einer Minute.",
        "drop_reminder_stellar": "Stellar erscheint in einer Minute.",
        "lobby_recognised": "Lobbymenü erkannt. Der Computer wird heruntergefahren.",
        "lobby_not_detected": "Lobbymenü nicht erkannt.",
        "world_mission": "Weltmissionsalarm.",
        "rebirth": "Deine Basis ist bereit für die Wiedergeburt.",
    },
    "pt-BR": {
        "and": "e",
        "detected_singular": "detectado",
        "detected_plural": "detectados",
        "watch_area_unseen": "Droid Watch não consegue ver a área de notificações.",
        "drop_reminder_kyber": "Kyber chega em um minuto.",
        "drop_reminder_mythic": "O mítico chega em um minuto.",
        "drop_reminder_stellar": "Stellar chega em um minuto.",
        "lobby_recognised": "Menu do lobby reconhecido. Iniciando o desligamento.",
        "lobby_not_detected": "Menu do lobby não detectado.",
        "world_mission": "Alerta de missão mundial.",
        "rebirth": "Sua base está pronta para renascer.",
    },
    "it": {
        "and": "e",
        "detected_singular": "rilevato",
        "detected_plural": "rilevati",
        "watch_area_unseen": "Droid Watch non riesce a vedere l’area delle notifiche.",
        "drop_reminder_kyber": "Kyber arriva tra un minuto.",
        "drop_reminder_mythic": "L’arrivo mitico è tra un minuto.",
        "drop_reminder_stellar": "Stellar arriva tra un minuto.",
        "lobby_recognised": "Menu della lobby riconosciuto. Avvio dello spegnimento.",
        "lobby_not_detected": "Menu della lobby non rilevato.",
        "world_mission": "Allarme missione mondiale.",
        "rebirth": "La tua base è pronta per rinascere.",
    },
}


def inflect(word, plural):
    vals = word.split("|")
    return vals[-1] if plural else vals[0]


def phrases(lang):
    p = dict(FIXED[lang])
    for vi, variant in enumerate(VARIANT_NAMES):
        for ri, rarity in enumerate(RARITY_NAMES):
            for plural in (False, True):
                v = inflect(VARIANTS[lang][vi], plural)
                r = inflect(RARITIES[lang][ri], plural)
                n = NOUNS[lang][int(plural)]
                text = f"{r} {v}-{n}" if lang == "de" else f"{n} {v} {r}"
                p[f"{variant.lower()}_{rarity.lower()}_{'plural' if plural else 'singular'}"] = text
    # Counts below 100 are a single natural recording. Much larger counts can
    # still be announced exactly by speaking localized digits one by one.
    p.update({f"number_{i}": str(i) for i in range(100)})
    return p


RATE = 24000


def read(path):
    with wave.open(str(path), "rb") as clip:
        assert (clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) == (RATE, 1, 2)
        return clip.readframes(clip.getnframes())


def silence(seconds):
    return bytes(round(seconds * RATE) * 2)


def write(path, pcm):
    with wave.open(str(path), "wb") as clip:
        clip.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        clip.writeframes(pcm)


def render(voice, text, speaker):
    chunks = list(voice.synthesize(text, SynthesisConfig(speaker_id=speaker, volume=0.64)))
    if not chunks:
        raise RuntimeError("No speech for " + text)
    raw = np.concatenate([chunk.audio_float_array for chunk in chunks])
    source_rate = chunks[0].sample_rate
    # Keep the full spoken words, trim long synthetic silences to make a
    # composed multi-fragment phrase fluid. Preserve 45ms at either edge.
    peak = np.max(np.abs(raw))
    if peak < 0.01:
        raise RuntimeError("Silent speech for " + text)
    idx = np.flatnonzero(np.abs(raw) > 0.002)
    pad = round(0.045 * source_rate)
    raw = raw[max(idx[0] - pad, 0) : min(idx[-1] + pad + 1, len(raw))]
    # High quality bandlimited resampling using FFmpeg's standard swresample.
    import subprocess

    res = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(source_rate),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-ar",
            str(RATE),
            "-f",
            "s16le",
            "pipe:1",
        ],
        check=True,
        input=raw.astype("<f4").tobytes(),
        capture_output=True,
    )
    return res.stdout


def generate(lang, model_folder):
    model, speaker = MODELS[lang]
    model_path = model_folder / (model + ".onnx")
    config_path = model_folder / (model + ".onnx.json")
    opts = onnxruntime.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    voice = PiperVoice(
        onnxruntime.InferenceSession(
            str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
        ),
        PiperConfig.from_dict(json.loads(config_path.read_text())),
    )
    dest = ROOT / "droidops" / "assets" / "voices" / lang
    dest.mkdir(parents=True, exist_ok=True)
    rebirth_pcm = read(ROOT / "droidops" / "rebirth.wav")
    mission_pcm = read(ROOT / "droidops" / "world_mission.wav")
    # The identical, dedicated 1.7975s alert chime is present at 0s in the
    # rebirth recording and at 2.7s in the mission recording; preserve the
    # exact PCM samples and their existing 1.8s slot.
    chime = rebirth_pcm[: round(1.7975 * RATE) * 2] + silence(0.0025)
    if (
        rebirth_pcm[: round(1.7975 * RATE) * 2]
        != mission_pcm[round(2.7 * RATE) * 2 : round(4.4975 * RATE) * 2]
    ):
        raise RuntimeError("Legacy alert chime was modified; reassess source")
    texts = phrases(lang)
    for idx, (key, text) in enumerate(texts.items(), 1):
        path = dest / (key + ".wav")
        if path.exists():
            continue
        pcm = render(voice, text, speaker)
        if key == "world_mission":
            # Original: voice -> 0.9s pause -> dedicated chime -> repeat.
            pcm = pcm + silence(0.9) + chime + pcm + silence(0.3)
        elif key == "rebirth":
            pcm = chime + pcm + silence(1.0)
        write(path, pcm)
        if idx % 30 == 0 or idx == len(texts):
            print(lang, idx, "/", len(texts), flush=True)
    (dest / "phrases.json").write_text(
        json.dumps(texts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(lang, "complete", flush=True)


if __name__ == "__main__":
    model_folder = Path(sys.argv[1])
    for lang in sys.argv[2:] or MODELS:
        generate(lang, model_folder)
