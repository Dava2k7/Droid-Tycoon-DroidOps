# Changelog

## 1.0.73

- Updated English Playtime Reward layout recognition for blue countdown and grey PLAYER INACTIVE panels.
- Retained Claim, unreadable-panel and missing-panel safeguards; no changes to other features.

## 1.0.72

- Live credit earning rate, remaining time and 12-hour estimated arrival; alert-only target mode and wider Qa/Qt credit reader.
- Credit Target countdown docks beneath the drop timers or returns to the top centre when they are disabled.
- Session-only timed shutdown with confirmed lobby protection and cancellable warning; countdown shown while armed.
- Resolution-proportional overlay and refreshed dashboard layout.

## 1.0.71

- Select English, Spanish, French, German, Brazilian Portuguese or Italian during installation.
- Localised dashboard, settings, timers, overlays and bundled offline spoken alerts; original English recordings retained.
- Experimental multilingual Droid Watch OCR with five additional offline language models. Live non-English game recognition remains unverified; Rebirth, credit, lobby and Playtime Reward HUD checks validated for English only. Reference guide images remain English.
- Long translated labels and scrolling settings layouts accommodate smaller or high-DPI displays.

## 1.0.70

- F7 or Alt-Tab switches between gameplay and interactive overlay controls; the overlay is click-through while the game has focus.
- Adaptive dashboard and overlay scaling for smaller displays and differing DPI.
- Cautious hotbar-based pickaxe recovery for the default Right Trigger Auto Scrap loop and default Xbox Y control.

## 1.0.69

- Adjustable translucent in-game quick-access overlays with adjacent pop-ups and red active states.
- Armed Credit Target recognises a return to the Droid Tycoon lobby after a server reset and presents a cancellable shutdown warning. Unverified lobby states produce an alert instead.

## 1.0.67

- All 45 Droid Watch alerts now announce the detected droid first, play a four-second chime, repeat the full announcement and play a final four-second chime before stopping.
- Improved duplicate-alert tracking across brief recognition misses and visibility interruptions.

## 1.0.66

- **Timers/Alerts:** Green and grey switches show which tools are enabled. Click a switch to turn its tool on or off, or click the rest of the row to open its settings.
- **Droid Drop Timer:** Choose individual one-minute voice reminders for Kyber, Mythic and Stellar. The three new Courtney voice clips have no chimes. They follow the saved UTC schedule and timing adjustment, and do not require Fortnite to be in focus or its notifications to be visible.
- The reminders are optional and off by default. Enable Droid Drop Timer, tick the reminders you want and save. Switching Droid Drop Timer off also disables its reminders.

## 1.0.64

- Faster Droid Watch capture via DXcam on supported primary displays, with MSS fallback, unchanged-frame filtering and retry of transient capture errors.
- Earlier complete-match alerts and duplicate-alert protection.
- Emma voice across all 45 variant/rarity alerts, World Mission and Rebirth; original chimes and repeats unchanged.
- Optional one-time notification-area visibility warning and updated footer status.
- Single-instance guard to prevent overlapping app sessions.

## 1.0.63

- Credit Target requests forced Windows shutdown after its existing cancellable warning and final qualifying reading.

## 1.0.62

- Independent reference windows with resize-to-fit, mouse-wheel zoom at the pointer, drag-to-pan and zoom slider up to 800%.

## 1.0.60

- Drag zoomed SRB cycle and fusion images with the left mouse button.

## 1.0.59

- Moved Droid Watch settings to Timers/Alerts and put live Watch status in the footer, with the status guide on the circled i.
- Added the SRB Path/Fusion menu with six cycle paths and the Fusion Recipe Guide.
- Reference images open at native size with double-click zoom, manual zoom, and Fit.

## 1.0.58

- Refined the main window with smoother buttons with a tactile press and a single shine on hover, simpler panel trim, and aligned title, window controls and footer actions.
- Moved F8, F9 and F10 shortcut hints onto their corresponding controls. The shortcuts themselves are unchanged.
- The pulse trace now scrolls rectangular blocks as controller inputs are sent. The Trace switch can hide the animation without affecting inputs and remembers the choice.
- Updated the hidden creator credit.

## 1.0.57

- **Timers/Alerts:** Open Droid Drop Timer, World Mission Timer or Rebirth Alert from one menu. The footer shows what is switched on.
- **World Mission Timer:** Pick when to hear a dedicated chime and spoken alert. The mission countdown must be visible and readable in Fortnite; the alert plays once per countdown.
- **Rebirth Alert:** Listen for “Your base is ready to rebirth” when the visible green READY! prompt is detected, with one reminder after 60 seconds if it is still visible. Off by default.
- **Droid Drop Timer:** The Kyber, Mythic and Stellar overlay continues outside Fortnite. Adjust the countdown if it reaches zero early or late; the default advances it two seconds.
- Droid Watch and timer sounds take turns rather than playing over one another.

## 1.0.56

- Added an optional click-through overlay for scheduled Kyber, Mythic and Stellar drops.
- The overlay keeps counting and stays visible when Fortnite is out of focus or minimised.
- Drop timings, overlay position and the on/off preference can be saved.

## 1.0.55

- Added Credit Target with live preview, selectable units and optional, explicitly armed PC shutdown.
- Added the Auto Scrap Playtime Reward timer check. Ready-to-claim and unreadable states pause nudging; claims remain manual.
- Updated the user guide and privacy notes.

## 1.0.54 (Windows testing release)

- Change the hidden creator credit to “Created by Dane V”.
- Include the read-only restart collector in the offline installation.
- Add current main-window and Droid Watch screenshots to the README.
- Update installation, troubleshooting and release instructions under Danksy.
- Add hash-checked bundle downloads and an offline NSIS GitHub build.
- Keep portable UI tests independent of a system controller driver on Windows.

## 1.0.53 (Windows testing candidate)

- Repair the one-pixel timing editors, accept normal mouse/keyboard edits and save interval/pulse preferences.
- Confirm right-stick movement through Windows XInput during calibration and retain the result after the test.
- Explain Fortnite input-method conflicts in calibration; retain foreground Mouse mode and background Xbox mode.
- Add a fully bundled offline Windows payload, native executable launcher and NSIS Setup.exe with shortcuts/uninstall support.
- Include the existing controller-driver installer and install it when absent.

## 1.0.52 (testing candidate)

- Calculate watched-area size from right minus left and bottom minus top, matching MSS desktop coordinates.
- Accept small notification crops on offset and negative-coordinate monitors; keep padding inside the capture budget.
- Show the full scanner failure in a non-modal message with a Copy error button.
- Preserve scanner exception types and report event-bridge failures explicitly.
- Add capture-loop regression tests and error-message/copy checks.

## 1.0.51 (testing candidate)

- Remove generic Possible Mythic/Legendary warnings, settings, test controls and audio files. Announce only recognised, selected variant/rarity pairs.
- Wait for Fortnite to remain active for one second before sending a test left turn; cancel with F8.
- Keep DroidOps visible when starting from the mission settings dialog.
- Limit native OCR threads, CPU inference sizes, capture buffers and evidence queues.
- Reject notification areas larger than 1.5 million pixels and monitor the scanner's 512 MB memory budget.
- Add cancellable OCR cooldowns and explicitly disable ONNX Runtime telemetry.
- Leave experimental secondary OCR off by default after an external telemetry connection blocked validation; retain primary OCR and learned visual labels.
- Add read-only Windows restart diagnostics, OCR soak checks and two Windows runner compatibility jobs.
- Include a complete GitHub Desktop upload and pre-release guide.
- Preserve existing artwork, the fixed main window, voices and alarms.
- Retry original colour pixels when grayscale misses labels, covering a reproduced blue-background Diamond Mythic failure.

## 1.0.50

- Package DroidOps as an installable Python application with an isolated Windows build.
- Add executable version information, a Windows installer, portable release archives and checksums.
- Add GitHub Actions, maintainer documentation, unit tests and MIT licensing under Danksy.
- Stop scanner bridge workers and timers when closing the application.
- Make diagnostic screenshot capture opt-in for new settings.
- Verify that both OCR engines recognise their synthetic test label during frozen-app checks.
- Keep the compact droid interface, existing audio and controller features.

## 1.0.49

- Add the personalised droid artwork and framed app icon.
- Remove mouse captions and centre the larger Danksy signature beneath the artwork.

## 1.0.48

- Fix the main window at 1080 × 780 and correct footer/title-control spacing.

## 1.0.47

- Add all rarity/variant combinations and suppress generic warnings for readable unticked variants.
