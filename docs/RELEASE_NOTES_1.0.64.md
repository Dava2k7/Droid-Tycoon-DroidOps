# DroidOps 1.0.64

- Droid Watch uses DXcam for primary-display capture, with MSS fallback for unsupported display layouts or capture failures.
- More responsive detection, adaptive capture pacing, recovery from temporary capture errors, and protection against duplicate app instances and overlapping alert starts.
- Emma replaces all 47 existing spoken alerts; the original alert chimes and repeat behaviour remain unchanged.
- Optional voice warning when Droid Watch can’t see the notification area; plays once per visibility-loss period and re-arms when visibility returns.
- Retains the 1.0.63 cancellable forced shutdown and the SRB Path/Fusion guide viewer.

Droid Watch still needs the watched game area to be visible. Faster capture alone does not guarantee higher game FPS or perfect OCR accuracy. Forced shutdown can discard unsaved work.
