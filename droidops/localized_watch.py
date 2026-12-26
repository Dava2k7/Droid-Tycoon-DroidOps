"""Read-only droid notification vocabulary for the selected OCR language.

English is always readable. The additional words are deliberately exact, not
fuzzy, and the detected local phrase is never a fast (single-frame) match.
The creator's localized in-game HUD strings have not been verified on live
Fortnite screens. This module does not participate in controller inputs,
shutdown detection, credit reading or any other action gate.
"""

from __future__ import annotations

import re
from pathlib import Path
import unicodedata

from .droid_catalog import VARIANTS, RARITIES
from .locale import current_language, normalize_language, tess_code

# Candidate exact spellings used by the optional locale during read-only
# notification recognition. Names like Kyber and Beskar remain proper nouns.
# The translated island description and FOAD patch notes are available at
# https://www.fortnite.com/@foad/7865-8305-9184 and https://www.fortnite.com/@foad
# but the literal in-game HUD wording still needs localized screenshots.
# Keep each locale isolated and use guarded, two-frame matching rather than
# teaching the existing English fuzzy repairer new spellings.
VARIANT_ALIASES = {
    "es": {
        "básico": "Default",
        "normal": "Default",
        "dorado": "Gold",
        "oro": "Gold",
        "diamante": "Diamond",
        "arcoíris": "Rainbow",
        "galáctico": "Galactic",
        "estelar": "Stellar",
    },
    "fr": {
        "standard": "Default",
        "doré": "Gold",
        "or": "Gold",
        "diamant": "Diamond",
        "galactique": "Galactic",
        "stellaire": "Stellar",
    },
    "de": {
        "standard": "Default",
        "golden": "Gold",
        "goldener": "Gold",
        "diamant": "Diamond",
        "regenbogen": "Rainbow",
        "galaktisch": "Galactic",
        "galaktischer": "Galactic",
        "stellarer": "Stellar",
    },
    "pt-BR": {
        "padrão": "Default",
        "dourado": "Gold",
        "ouro": "Gold",
        "diamante": "Diamond",
        "galáctico": "Galactic",
        "estelar": "Stellar",
    },
    "it": {
        "base": "Default",
        "dorato": "Gold",
        "oro": "Gold",
        "diamante": "Diamond",
        "arcobaleno": "Rainbow",
        "galattico": "Galactic",
        "stellare": "Stellar",
    },
}
RARITY_ALIASES = {
    "es": {
        "común": "Common",
        "raro": "Rare",
        "épico": "Epic",
        "legendario": "Legendary",
        "mítico": "Mythic",
    },
    "fr": {
        "commun": "Common",
        "rare": "Rare",
        "épique": "Epic",
        "légendaire": "Legendary",
        "mythique": "Mythic",
    },
    "de": {
        "gewöhnlich": "Common",
        "gewöhnlicher": "Common",
        "selten": "Rare",
        "seltener": "Rare",
        "episch": "Epic",
        "epischer": "Epic",
        "legendär": "Legendary",
        "legendärer": "Legendary",
        "mythisch": "Mythic",
        "mythischer": "Mythic",
    },
    "pt-BR": {
        "comum": "Common",
        "raro": "Rare",
        "épico": "Epic",
        "lendário": "Legendary",
        "mítico": "Mythic",
    },
    "it": {
        "comune": "Common",
        "raro": "Rare",
        "epico": "Epic",
        "leggendario": "Legendary",
        "mitico": "Mythic",
    },
}
MARKERS = {
    "es": frozenset(("droide", "plano")),
    "fr": frozenset(("droïde", "droide", "plan")),
    "de": frozenset(("droide", "droiden", "bauplan")),
    "pt-BR": frozenset(("droide", "projeto")),
    "it": frozenset(("droide", "progetto")),
}
# Multiple-word translations require contiguous words in the original row, not
# a blind string replacement across arbitrary HUD text.
MULTI_VARIANTS = {"fr": {("arc", "en", "ciel"): "Rainbow"}, "pt-BR": {("arco", "íris"): "Rainbow"}}


def word_spans(text, language=None):
    """Return lowercase tokens with character offsets, preserving accents."""
    language = normalize_language(language or current_language())
    folded = unicodedata.normalize("NFC", text.casefold())
    pattern = r"[a-z]+" if language == "en" else r"[^\W\d_]+"
    return folded, tuple(re.finditer(pattern, folded))


def tess_language(tessdata, language=None):
    """Prefer the chosen offline language, with English as a secondary model.

    English is intentional: creator localization is optional and a user's
    Fortnite language may differ from their app language.
    """
    code = tess_code(language)
    if code == "eng" or not (Path(tessdata) / f"{code}.traineddata").is_file():
        return "eng"
    return f"{code}+eng"


def _same_row(a, b):
    _, at, _, ab = a.box
    _, bt, _, bb = b.box
    return abs(at + ab - bt - bb) <= max(ab - at, bb - bt)


def _adjacent(a, b):
    if not _same_row(a, b):
        return False
    height = max(a.box[3] - a.box[1], b.box[3] - b.box[1])
    gap = b.box[0] - a.box[2]
    return -0.20 * height <= gap <= 1.5 * height


def local_matches(words, Word, DroidMatch, language=None):
    """Recognise an exact local 3-part phrase; request a second frame.

    A local droid/blueprint marker is required along with a variant and rarity.
    Accept the common noun-before-adjective and adjective-before-noun orders,
    but require all three elements to be consecutive and tightly aligned.
    Results are always approximate (two-frame confirmation; no visual learning).
    """
    language = normalize_language(language or current_language())
    if language == "en":
        return []
    variants = {**VARIANTS, **VARIANT_ALIASES[language]}
    rarities = {**RARITIES, **RARITY_ALIASES[language]}
    markers = MARKERS[language]
    ordered = sorted((w for w in words if not w.approximate), key=lambda w: (w.box[0], w.box[1]))
    result = []
    for first in ordered:
        # Other notifications on different rows must not interrupt this row.
        row = [w for w in ordered if w.box[0] >= first.box[0] and _same_row(first, w)]
        if not row or row[0] is not first:
            continue
        # Build up to five adjacent tokens (multiword Rainbow labels).
        cluster = [first]
        for next_word in row[1:5]:
            if not _adjacent(cluster[-1], next_word):
                break
            cluster.append(next_word)
        for count in (3, 4, 5):
            if count > len(cluster):
                continue
            parts = cluster[:count]
            tokens = tuple(w.text for w in parts)
            # A localized marker is mandatory for local recognition even if
            # all other words use the original English spelling.
            marker_indices = [i for i, t in enumerate(tokens) if t in markers]
            rarity_indices = [i for i, t in enumerate(tokens) if t in rarities]
            if len(marker_indices) != 1 or len(rarity_indices) != 1:
                continue
            ri, mi = rarity_indices[0], marker_indices[0]
            vi = [i for i in range(count) if i not in (ri, mi)]
            # Respect common language-specific noun/adjective orders. Do not
            # borrow a marker following an unrelated variant/rarity pair.
            order = tuple(k for _, k in sorted(((ri, "r"), (mi, "m"), (vi[0], "v"))))
            allowed = {("m", "v", "r"), ("v", "m", "r")}
            if language == "de":
                allowed.add(("r", "v", "m"))
            else:
                allowed.add(("m", "r", "v"))
            if order not in allowed:
                continue
            if len(vi) == 1:
                variant = variants.get(tokens[vi[0]])
            elif vi == list(range(vi[0], vi[-1] + 1)):
                variant = MULTI_VARIANTS.get(language, {}).get(tuple(tokens[i] for i in vi))
            else:
                variant = None
            if variant is None:
                continue
            rarity = rarities[tokens[ri]]
            vr = tuple(parts[i] for i in vi)

            def union(items):
                return (
                    min(p.box[0] for p in items),
                    min(p.box[1] for p in items),
                    max(p.box[2] for p in items),
                    max(p.box[3] for p in items),
                )

            # Keep label identities canonical regardless of display order. They
            # remain explicitly approximate so this is never a fast alert.
            match = DroidMatch(
                f"{variant} {rarity}",
                union(parts),
                (Word(variant.lower(), union(vr), True), Word(rarity.lower(), parts[ri].box, True)),
            )
            if not any(old.pair == match.pair and old.box == match.box for old in result):
                result.append(match)
    return result
