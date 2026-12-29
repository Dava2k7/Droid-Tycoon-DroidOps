# Droid Tycoon - DroidOps by Danksy

**Your No. 1 Droid Companion App for PC**

DroidOps is my Windows companion app for Droid Tycoon. It brings Droid Watch rarity alerts, Drop Timers, Credit Target, Auto Scrap and the CB-23 mission loop into one desktop window.

**Current version: 1.0.73 · Work In Progress · MIT open source · Windows PC only**

**Six languages** — English · Español · Français · Deutsch · Português (Brasil) · Italiano. [Preview every language on the website](https://dava2k7.github.io/Droid-Tycoon-DroidOps/#languages).

![Danksy DroidOps 1.0.72 dashboard with live credit and shutdown readouts](docs/assets/droidops-1.0.72/dashboard-en.png)

[See the individual feature windows](#screenshots)

**[Watch the v1.0.72 live gameplay showcase](https://youtu.be/B_-HAhSSWVg)**

**Free Droid Tycoon player guides:** [Rare droid alerts](https://dava2k7.github.io/Droid-Tycoon-DroidOps/droid-tycoon-rarity-alerts.html) | [Drop timers](https://dava2k7.github.io/Droid-Tycoon-DroidOps/droid-tycoon-drop-timers.html) | [SRB paths and fusion viewer](https://dava2k7.github.io/Droid-Tycoon-DroidOps/droid-tycoon-srb-path-fusion.html) | [Credit target ETA](https://dava2k7.github.io/Droid-Tycoon-DroidOps/droid-tycoon-credit-target.html).


[Watch the 1.0.67 Droid Watch and drop reminders walkthrough on YouTube](https://youtu.be/vO8CQJTOaOc) · [Watch on the website](https://dava2k7.github.io/Droid-Tycoon-DroidOps/#video) · [SRB Path/Fusion walkthrough](https://dava2k7.github.io/Droid-Tycoon-DroidOps/assets/droidops-1.0.60-walkthrough.mp4)

[![Buy me a pint via PayPal](docs/buy-me-a-pint.svg)](https://paypal.me/Movbuster)

If DroidOps has been useful to you, you’re welcome to buy me a pint. Completely optional — DroidOps stays free. Cheers!

## Meet the creator

If you like my software and would like a chance to meet the man behind the DroidOps companion app, add me on Epic Games: **亗DムNKラY亗**. [Copy my Epic name on the website](https://dava2k7.github.io/Droid-Tycoon-DroidOps/#meet-danksy).

## New in 1.0.73 - Playtime Reward layout fix

Improved detection of the current blue countdown and grey PLAYER INACTIVE panels in English Fortnite. Claim and missing-panel safeguards remain unchanged. [Read the patch release notes](docs/RELEASE_NOTES_1.0.73.md).

## New in 1.0.72 — Credit forecasts & timed shutdown

- **Credit Target:** live gain per minute/hour, estimated time remaining and arrival; set a target for an alert without arming shutdown.
- **Top credit countdown:** attached directly beneath the drop timer border, following its position; centred at the top independently when drop timers are off.
- **Shutdown In:** choose days, hours and minutes in Timers/Alerts. The explicitly armed countdown appears on both the dashboard and the Danksy overlay. Timer expiry or a confirmed return to the lobby starts a cancellable 60-second warning.
- **Display scaling:** proportional overlay sizing across screen resolutions and DPI, plus the refreshed dashboard. Use Fortnite's Windowed Fullscreen (borderless) mode.

![Credit and drop countdowns](docs/assets/droidops-1.0.72/top-credit-overlay.png)

![Shutdown In and Timers/Alerts](docs/assets/droidops-1.0.72/timers-alerts.png)

![Danksy overlay showing the shutdown countdown](docs/assets/droidops-1.0.72/in-game-buttons.png)

[Read the v1.0.72 release notes](docs/RELEASE_NOTES_1.0.72.md).

## International edition support introduced in 1.0.71 — International edition

- **Six languages in one installer:** choose English, Spanish, French, German, Brazilian Portuguese or Italian in Setup.
- **Localised menus and alerts:** dashboard, overlays, settings and status messages, with bundled offline spoken alerts for all six languages. The original English recordings remain available.
- **Experimental multilingual Droid Watch OCR:** additional offline language models and variant/rarity vocabulary. Live non-English game recognition has not yet been verified.

![DroidOps 1.0.72 German dashboard](docs/assets/droidops-1.0.72/dashboard-de.png)

[See all six languages in the interactive gallery](https://dava2k7.github.io/Droid-Tycoon-DroidOps/#languages).

**Recognition note:** Rebirth, Credit Target, lobby detection and Playtime Reward HUD checks are validated for English only. Use English Fortnite for those checks and do not arm shutdown if the readings are uncertain. SRB/Fusion reference images remain in English. The program language is set during installation; to select a different one, close DroidOps and run the full installer again.

[Read the 1.0.71 release notes](docs/RELEASE_NOTES_1.0.71.md).

## Improvements introduced in 1.0.70

- **F7 overlay access:** switch between the game and the overlay without needing Alt-Tab. Gameplay clicks pass through the overlay while Fortnite has focus.
- **Adaptive window scaling:** the dashboard and overlay controls fit smaller displays and different DPI settings.
- **Auto Scrap pickaxe recovery:** checks the visible hotbar during Right Trigger Auto Scrap. If the default Xbox Y mapping is in use, it can restore a previously selected pickaxe after a confirmed switch to another slot. Custom bindings may behave differently.

![DroidOps 1.0.70 overlay](docs/assets/droidops-1.0.70/in-game-buttons.png)

![DroidOps compact dashboard](docs/assets/droidops-1.0.70/compact-dashboard.png)

## Overlays and lobby protection

**In-game button overlays:** Open the app's controls alongside Fortnite without bringing the main dashboard forward. Use **Overlays** to enable, resize, position and lock the translucent buttons. Active controls turn red; pop-ups open beside the buttons.

![DroidOps 1.0.69 overlay demonstration](docs/assets/droidops-1.0.69/overlay-demo.gif)

**Armed shutdown protection:** If a server reset sends you back to the recognised Droid Tycoon lobby while Credit Target is armed, DroidOps announces the lobby and begins its cancellable 60-second shutdown countdown. If the lobby cannot be verified, it alerts you instead of guessing. Save open work before arming; shutdown is off by default.

![DroidOps 1.0.69 lobby shutdown warning](docs/assets/droidops-1.0.69/lobby-shutdown-warning.png)

## Download and install

Open this repository's **Releases** section and download **[Danksy_DroidOps_1.0.73_Windows_Setup.exe](https://github.com/Dava2k7/Droid-Tycoon-DroidOps/releases/tag/v1.0.73)** from the release assets. Run it, select your language in Setup, and restart Windows if prompted. Then open DroidOps from the desktop or Start menu.

The Windows Setup installer includes all required components, voices, alarms and artwork.

> [!NOTE]
> **Windows security notice:** DroidOps is independently developed and its installer is not digitally code-signed. Microsoft Defender SmartScreen may show a "Windows protected your PC" or unrecognised app warning because the installer has not yet established a trusted reputation. The warning alone is not a malware detection. Download only from the [official GitHub release](https://github.com/Dava2k7/Droid-Tycoon-DroidOps/releases/latest), verify the installer SHA-256 against the included SHA256SUMS.txt, and keep Windows security enabled. If antivirus detects a threat or the checksum differs, do not install. [Microsoft explains SmartScreen reputation here](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation).

GitHub's **Source code** downloads are for the source project. Choose the **Windows_Setup.exe** asset to install the program. The previous installer remains available in earlier releases.

**Requirements:** an Intel/AMD 64-bit Windows 10 or Windows 11 PC, administrator access for Setup, and a supported display. **PC only:** Windows on ARM, macOS, Linux, consoles and mobile devices are not supported. The watcher needs the game's notification area to remain visible.

## What it does

- **In-game Overlays:** adjustable, lockable quick-access buttons and adjacent pop-ups over the Fortnite window.
- **Droid Watch:** monitor a selected Sandcrawler notification area with quicker screen capture and announce the exact variant and rarity you have ticked in the bundled voice selected during installation (Courtney in English).
- **Drop Timers:** watch the scheduled Kyber, Mythic and Stellar countdowns, even when Fortnite is out of focus. Enable optional one-minute voice reminders in your installed language for each drop.
- **Credit Target:** preview your displayed balance, estimated gain rate and arrival, set an alert-only goal, or explicitly arm an optional forced PC shutdown and a cancellable 60-second warning, including recognised lobby returns while armed.
- **Auto Scrap:** repeat a selected controller input with saved interval and pulse settings. The Playtime Reward check pauses optional nudges when a claim is available or the timer can't be read.
- **CB-23 Loop:** run the saved mission sequence, with adjustable camera timing and a separate left-turn test.
- **SRB Path/Fusion:** browse six cycle paths and the fusion recipe guide in independent windows with fit, zoom and drag-to-pan controls.
- **Session history:** see the alerts detected since opening the app.
- **Compact interface:** an adaptive window, personalised droid artwork and clear access to the main controls.

## Hear the alert voices

[Play the original English Courtney alert samples and chimes on the DroidOps website](https://dava2k7.github.io/Droid-Tycoon-DroidOps/#audio).

## Screenshots

The 1.0.72 dashboard and translated interface gallery are shown above. Representative unchanged feature screenshots are from 1.0.69 and 1.0.70. Actual Qt interface, rendered with example credit balances and timers in an isolated test environment with no game running. Windows fonts and window borders may differ.

### In-game Overlays

![DroidOps 1.0.69 Overlay settings](docs/assets/droidops-1.0.69/overlay-settings.png)

### SRB Path/Fusion

![DroidOps 1.0.70 SRB Path/Fusion menu](docs/assets/droidops-1.0.70/srb-menu.png)

### Timers/Alerts

Open any tool's settings by clicking its row. The green/grey switch on the right enables or disables it directly.

![DroidOps 1.0.72: Timers/Alerts](docs/assets/droidops-1.0.72/timers-alerts.png)

### Droid Drop Timer

Set the Kyber, Mythic and Stellar schedules, timing adjustment, overlay position and individual one-minute voice reminders.

![DroidOps 1.0.69: Droid Drop Timer](docs/assets/droidops-1.0.69/droid-drop-timer.png)

![Kyber, Mythic and Stellar countdown overlay](docs/assets/droidops-1.0.69/drop-overlay.png)

### World Mission Timer

Pick how much time should remain when the voice alert plays.

![DroidOps 1.0.69: World Mission Timer](docs/assets/droidops-1.0.69/world-mission.png)

### Rebirth Alert

Enable the alert for the green READY! prompt or test its voice.

![DroidOps 1.0.69: Rebirth Alert](docs/assets/droidops-1.0.69/rebirth-alert.png)

### Droid Watch and voice alerts

Choose the variants and rarities to announce, and test the voice and alarm.

![DroidOps 1.0.69: Droid Watch and voice alerts](docs/assets/droidops-1.0.69/droid-watch.png)

### Credit Target

Set the credit target and its unit. PC shutdown stays off until explicitly armed.

![DroidOps 1.0.72: Credit Target](docs/assets/droidops-1.0.72/credit-target.png)

### Auto Scrap

Auto Scrap is configured on the dashboard and can also be toggled from the in-game overlay.

![DroidOps 1.0.69: Auto Scrap](docs/assets/droidops-1.0.69/dashboard.png)

### CB-23 Loop

View the mission timing, controller inputs and camera-turn settings.

![DroidOps 1.0.70: CB-23 Loop](docs/assets/droidops-1.0.70/cb23-loop.png)

### Session History

Review Droid Watch alerts from the current session.

![DroidOps 1.0.70: Session History](docs/assets/droidops-1.0.70/session-history.png)

## Quick guides

Open a feature for the steps. See the [full user guide](docs/USER_GUIDE.md) for troubleshooting.

<details><summary><strong>Droid Watch</strong></summary>

<ol>
<li>Open <strong>Timers/Alerts → Droid Watch</strong>, or use <strong>Droid Watch Info</strong> in the footer, and select <strong>Set Notification Window</strong>.</li>
<li>Select the complete Sandcrawler notification, including the droid name, variant and rarity.</li>
<li>Tick the combinations you want and select <strong>Start Watching</strong>. Keep the notification area visible, even when the game is out of focus. The optional voice warning tells you once when the area cannot be seen.</li>
</ol>

<p><a href="docs/assets/droidops-1.0.69/droid-watch.png">Droid Watch screenshot</a></p>

</details>

<details><summary><strong>Voice alerts</strong></summary>

<ol>
<li>Open <strong>Timers/Alerts → Droid Watch</strong> and use <strong>Test Alert</strong> to check playback.</li>
<li>When a selected match appears, Courtney announces the detected droid, plays a four-second chime, repeats the full announcement, plays a final four-second chime and stops.</li>
</ol>

</details>

<details><summary><strong>Auto Scrap</strong></summary>

<ol>
<li>Select <strong>Connect</strong>, choose an input, then set <strong>Interval</strong> and <strong>Pulse</strong>. Pulse must be shorter than interval.</li>
<li>Use <strong>Test Input</strong> for one press. <strong>Auto Scrap</strong> starts repetition; <strong>Stop</strong> or <strong>F8</strong> stops it.</li>
<li>The Playtime Reward check pauses stick nudges if a reward is ready or the timer can't be read. It does not stop the selected input or claim the reward.</li>
</ol>

<p><a href="docs/assets/droidops-1.0.69/dashboard.png">Dashboard screenshot</a></p>

</details>

<details><summary><strong>CB-23 Loop</strong></summary>

<ol>
<li>Open <strong>CB-23 Loop</strong> to set the mission menu position, cycle timing and camera turn. Select <strong>Save Settings</strong>.</li>
<li>Check the turn with <strong>Test Left Turn</strong> or <strong>F10</strong> before starting the saved loop with <strong>F9</strong>. Press <strong>F8</strong> to stop.</li>
</ol>

</details>

<details><summary><strong>Credit Target</strong></summary>

<ol>
<li>Open <strong>Credit Target</strong> and check that the preview matches the number next to the gold icon.</li>
<li>Enter an amount and pick its unit, such as <strong>1.19 Qt</strong>. The app reads the rounded number shown on screen.</li>
<li>Shutdown is off by default. Save your work before arming it. A qualifying balance starts a cancellable 60-second warning after three matching or higher readings. Use <strong>Cancel shutdown</strong> to disarm it without stopping Auto Scrap.</li>
</ol>

<p><a href="docs/assets/droidops-1.0.72/credit-target.png">Credit Target screenshot</a></p>

</details>

<details><summary><strong>Session History</strong></summary>

<ol>
<li>Select <strong>History</strong> on the main dashboard to review alerts detected since you opened DroidOps.</li>
<li>This is the current session only. The list clears when you close the app.</li>
</ol>

</details>

<details><summary><strong>Drop Timers</strong></summary>
<ol>
<li>Open <strong>Timers/Alerts → Droid Drop Timer</strong>, tick <strong>Keep drop timer overlay visible (even outside Fortnite)</strong> and select <strong>Save</strong>.</li>
<li>Tick the individual <strong>1 minute voice reminder</strong> options you want and save. The reminders are voice-only and follow the countdowns even when Fortnite is out of focus.</li>
<li>Keep the default UTC schedule or change it and adjust the position. The countdowns keep showing when you Alt+Tab or minimise Fortnite.</li>
</ol>
</details>

## What's new in 1.0.67

- All 45 Droid Watch combinations use the new voice-first sequence: full announcement, four-second original chime, full announcement, four-second chime, then stop.
- Improved detection tracking helps prevent repeat alerts for the same notification.

## What's new in 1.0.66

- **Timers/Alerts:** Green and grey switches show which tools are enabled. Click a switch to turn its tool on or off, or click the rest of the row to open its settings.
- **Droid Drop Timer:** Choose individual one-minute voice reminders for Kyber, Mythic and Stellar. The three new Courtney voice clips have no chimes. They follow the saved UTC schedule and timing adjustment, and do not require Fortnite to be in focus or its notifications to be visible.
- The reminders are optional and off by default. Enable Droid Drop Timer, tick the reminders you want and save. Switching Droid Drop Timer off also disables its reminders.

## What's new in 1.0.64

- **Faster Droid Watch:** DXcam captures fresh frames on supported primary displays, with MSS kept as a fallback. Unchanged frames are skipped, recognition can report complete matches earlier, and transient capture errors are retried.
- **Courtney voice:** all 45 variant/rarity recordings, World Mission and Rebirth use a consistent new voice. The original chimes and repeat behaviour are unchanged.
- **Visibility warning:** when Droid Watch cannot see the notification area, the optional Courtney warning plays once until visibility returns. The footer shows **ON (NOT VISIBLE)** instead of Paused.
- **Alert reliability:** improved duplicate-alert protection and a guard against starting the app twice.

In a controlled capture test on one Windows PC, median frame acquisition fell from about 8.3 ms to 1.9 ms. This measures capture only, not total alert latency or game FPS. Out-of-focus capture works while the watched game area remains visible.

## What's new in 1.0.63

- Credit Target now requests a forced Windows shutdown after its existing cancellable warning. Use **Cancel shutdown** to disarm it without stopping Auto Scrap; save your work before arming because open apps can close without saving.

## What's new in 1.0.62

- Open multiple SRB Path/Fusion guides without blocking the dashboard. Fit follows the window size; use the mouse wheel or slider for zoom up to 800%, and drag to pan.

## What’s new in 1.0.60

- Open **SRB Path/Fusion** for six cycle paths and the **Fusion Recipe Guide**. Images open at 100%; the window fits the image where your monitor allows. Double-click for 200% or 100%, use **+**, **−** or **Fit**, and hold the left mouse button to drag the image.
- **Droid Watch Info** now shows live status in the footer, with the circled info guide on its right. Open Droid Watch settings from **Timers/Alerts** or the footer.

![DroidOps 1.0.70 SRB Path/Fusion menu with six cycle options and the Fusion Recipe Guide](docs/assets/droidops-1.0.70/srb-menu.png)

## What’s new in 1.0.58

- Cleaner red-and-black dashboard with the original droids, an aligned footer and controller status beside the centred window controls.
- The seven main buttons dip on press and show a single shine on hover. No idle button animation.
- F8 Stop, F9 CB-23 Loop and F10 Test Left Turn are labelled where you use them.
- Rectangular pulse blocks scroll right to left. The Trace switch hides the animation, remembers your choice and leaves controller inputs alone.

[Read the release notes](docs/RELEASE_NOTES_1.0.58.md).

## What's new in 1.0.57

- **Timers/Alerts:** Open Droid Drop Timer, World Mission Timer or Rebirth Alert from one menu. The footer shows what is switched on.
- **World Mission Timer:** Pick when to hear a dedicated chime and spoken alert. The mission countdown must be visible and readable in Fortnite; the alert plays once per countdown.
- **Rebirth Alert:** Listen for “Your base is ready to rebirth” when the visible green READY! prompt is detected, with one reminder after 60 seconds if it is still visible. Off by default.
- **Droid Drop Timer:** The Kyber, Mythic and Stellar overlay continues outside Fortnite. Adjust the countdown if it reaches zero early or late; the default advances it two seconds.
- Droid Watch and timer sounds take turns rather than playing over one another.

[1.0.57 release notes](docs/RELEASE_NOTES_1.0.57.md)

## What's new in 1.0.56

Drop Timers adds an optional click-through countdown strip for Kyber, Mythic and Stellar. It counts down to the scheduled time using your PC's clock; it does not detect live spawns.

![DroidOps Drop Timers showing Kyber, Mythic and Stellar countdowns](docs/assets/droidops-1.0.69/drop-overlay.png)

[1.0.56 release notes](docs/RELEASE_NOTES_1.0.56.md)

## What's new in 1.0.55

- **Credit Target:** Preview the on-screen credit balance and set a target in whole credits, K, M, B, T, Qa or Qt. No controller connection is needed. Optional PC shutdown is off by default; if explicitly armed, it gives a cancellable 60-second countdown when repeated readings meet the target. Save your work before arming it. It reads the rounded balance shown by the game, not hidden digits.
- **Auto Scrap Playtime Reward check:** Optional nudges now pause if the reward is ready to claim or the timer can't be read. Claiming the reward is manual.

![Credit Target waiting for the game with shutdown off](docs/assets/droidops-1.0.72/credit-target.png)

[1.0.55 release notes](docs/RELEASE_NOTES_1.0.55.md)

## Droid Watch

![Droid Watch variant and rarity settings](docs/assets/droidops-1.0.69/droid-watch.png)

Open **Timers/Alerts → Droid Watch**, or use **Droid Watch Info** in the footer, set the notification window and tick the combinations you want. Keep the complete notification visible, including the variant and rarity beside the droid name. The saved selection follows the Fortnite window.

| Variants | Rarities |
|---|---|
| Default, Gold, Diamond, Rainbow, Beskar, Galactic, Stellar, Kyber, Scourge | Common, Rare, Epic, Legendary, Mythic |

There are 45 selectable combinations. **Stella** is accepted as **Stellar**. Default and Gold need a notification that the game actually displays. Courtney announces the recognised droid, plays the original chime for four seconds, repeats the full announcement, plays a final four-second chime and stops. There are no generic “Possible Mythic” or “Possible Legendary” announcements.

The game can be out of focus, but its watched area must remain visible. DXcam is used on supported primary displays, reverting to MSS on unsupported displays or capture failures. Minimising or covering the game pauses monitoring; with the visibility voice warning enabled, Courtney warns once and the footer shows **ON (NOT VISIBLE)** until the area is visible again. Recognition can miss unclear, obscured or very brief text. Additional OCR is experimental and off by default; see [privacy](PRIVACY.md) before enabling it.

## Controls

| Control | Action |
|---|---|
| Connect | Create the virtual Xbox controller |
| Timers/Alerts | Open Droid Watch, Droid Drop Timer, World Mission Timer and Rebirth Alert |
| Droid Watch Info | Show live watch status and open watch settings |
| SRB Path/Fusion | Open the six cycle paths and Fusion Recipe Guide |
| Auto Scrap | Start repeated controller input |
| CB-23 Loop | Open mission settings and calibration |
| Test Input | Send one pulse using the selected input |
| F8 / Stop | Stop controller automation |
| F9 | Start the saved CB-23 loop |
| F10 | Test the saved left turn |
| History | Open the current session's alert history |

Stop controller automation before editing interval or pulse. Click the number, type a value and press Enter. Pulse must be shorter than interval. Drag the header to move the main window; its size stays fixed.

For a left-turn test, return to Fortnite, close the menus and stop moving the mouse. The test waits for the game to remain active for one second. If buttons work but the camera does not, check **Settings → Mouse and Keyboard → Lock Input Method as Mouse → Off** and try again. Windows stick confirmation means Windows received the axis; check the camera movement yourself before running a mission loop.

## Download
Scroll to the Releases section on the right-hand side of this GitHub repository to download the latest Windows installer.

## Testing status

The automated source tests were run on Windows, including simulated Credit Target and shutdown checks. Live Fortnite capture, controller behaviour and a real shutdown were not tested for 1.0.55. [Checks and limits](docs/REVIEW.md).

A full-PC restart has been reported on one machine and its cause is unresolved. If that happens, leave Droid Watch off on that PC and use the included read-only diagnostic collector. [Restart checks](docs/RESTART_DIAGNOSTICS.md).

The screenshots show the actual Qt interface rendered on Linux, with no controller or game session running. Fonts and dialog frames can differ on Windows.

## Help and source

- [Installation and user guide](docs/USER_GUIDE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Version 1.0.54 release notes](docs/RELEASE_NOTES_1.0.54.md)
- [Upload this project to GitHub](docs/GITHUB_UPLOAD.md)
- [Build from source](docs/MAINTAINING.md)
- [Changelog](CHANGELOG.md) · [Privacy](PRIVACY.md) · [Third-party credits](THIRD_PARTY_NOTICES.md)

For a bug, open an issue with the version, Windows version, what you were doing and the exact error. Check logs and screenshots for personal details before posting them.

## Licence

I have kept DroidOps open source under the [MIT licence](LICENSE), copyright Danksy. You can use, change and redistribute the code with the licence and copyright notice retained. Contributions go through pull requests; public source does not give anyone permission to push changes into my repository.

The included libraries, fonts, models and controller driver keep their own licences. This is an independent project, unaffiliated with Epic Games, Lucasfilm or the creators of Droid Tycoon. Follow the rules of the game and platform you use it with.
