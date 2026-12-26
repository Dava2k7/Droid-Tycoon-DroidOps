# OCR localization (private candidate)
 
The selected application language is sent explicitly to the independent Windows
Droid Watch process. That process selects the corresponding bundled Tesseract
model plus English. This recognizes both local characters and ordinary English
island notifications; no runtime network or external service is required.

| Feature | en | es, fr, de, pt-BR, it |
|---|---|---|
| Droid Watch | Existing verified path | Selected-language + English OCR; exact candidate local variants/rarities; local marker and two independently observed frames required |
| Additional RapidOCR | Existing optional enhancement | Disabled (model character support not independently verified) |
| World Mission clock | Existing validated timed numeral path | Unchanged; digits and green globe are language neutral |
| Drop countdown timer | Existing system clock | Unchanged; no game text dependencies |
| Rebirth READY visual detection | Existing visual template | Unchanged English READY! asset; needs localized live HUD samples |
| Credit-target shutdown / lobby recognition | Existing gate | Unchanged English-only text and confidence checks; no guessed translations |
| Playtime Reward text / Auto Scrap | Existing gate | Unchanged English-only text and controls; no guessed translations |

The publicly accessible localized FOAD island and creator pages corroborate
language availability and such terminology as Kyber and droide, but literal
localized spawn notification strings could not be verified from live screens.
Epic's [UEFN localization guide](https://dev.epicgames.com/documentation/fortnite/text-localization-in-unreal-editor-for-fortnite)
explains that projects may automatically localize or leave text untranslated.
The added candidate spellings are not claimed as verified in-game UI text;
Droid Watch's additional localized phrase matches are read-only and delayed for
two independent frames. Real locale-specific Fortnite screenshots must be used
to validate or adjust the phrase list before production release.

Synthetic OCR smoke tests render local text using an installed local test font
and actually load all five new official offline language packs; tests also
verify English notifications while each non-English language is selected. These
tests prove library/model integration, not a game UI translation or live game
results.

New language models are unmodified Apache-2.0 tessdata_fast files pinned to
commit 87416418657359cb625c412a48b6e1d6d41c29bd; provenance and hashes are recorded
in droidops/assets/tessdata/NOTICE.txt. Existing English data is unchanged.
