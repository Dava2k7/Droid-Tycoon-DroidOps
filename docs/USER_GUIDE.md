# Danksy's DroidOps guide

## Installation

1. Download **Danksy_DroidOps_1.0.73_Windows_Setup.exe** from the [GitHub release assets](https://github.com/Dava2k7/Droid-Tycoon-DroidOps/releases/tag/v1.0.73) on your 64-bit Windows 10 or Windows 11 PC.
2. Close DroidOps if it is running. Run Setup, choose the app language, allow the Windows administrator prompt and select the installation folder.
3. Setup includes the required components and installs the bundled virtual Xbox controller driver if it is missing. Restart Windows if asked.
4. Open **Danksy DroidOps** from the desktop or Start menu. Click **Connect** to create the virtual controller.

Setup adds an uninstaller to Windows Installed apps. Removing DroidOps keeps per-user settings and logs, and leaves the shared controller driver in place.

The installer is not code-signed by Danksy. Windows may show an unrecognised publisher warning. Check the source and release checksum before choosing whether to run a downloaded copy; there is no need to switch off Windows security.

## Language selection

Version 1.0.71 supports **English, Español, Français, Deutsch, Português (Brasil), Italiano**. Select your language during Setup. The app opens in the selected language and uses that language's bundled offline speech clips. English remains the default, with the existing English recordings. To change languages, close DroidOps and run the full installer again.

Menus, overlay labels and status messages are localised. Additional Droid Watch recognition models and vocabulary are included, but non-English live game recognition is experimental and not yet verified. Rebirth, Credit Target, lobby detection and Playtime Reward HUD checks are validated for English only. Keep Fortnite in English for those features and **do not arm shutdown if readings are uncertain**. The fixed SRB/Fusion reference images are still in English. Raw third-party error messages may also remain in their original language.

The instructions below use the English names for controls.

## Auto Scrap and timing

Choose a controller input, then set **Interval / ms** and **Pulse / ms**. Interval is the time between pulses; pulse is how long the input is held. For example, 500 ms and 45 ms sends a short press every half-second.

Click the number, type your value and press Enter. Pulse must be shorter than interval. These values are saved between launches. Stop controller automation before changing them. **Test Input** sends one pulse. **Auto Scrap** starts repetition. **Stop** or **F8** stops controller automation.

Auto Scrap checks the lower-left Playtime Reward panel automatically. Once the timer ticks down, the stick can nudge approximately every 15 seconds. The current grey PLAYER INACTIVE panel is recognised separately; a frozen timer alone is not sufficient. **Claim**, zero, a missing panel or an unreadable timer pauses movement only. Auto Scrap continues sending the selected input. Leave the panel visible and claim the reward yourself. A new downward tick enables movement again. Droid Watch does not need to be running.

## Credit Target

Open **Credit Target** for a live preview. Check that the balance matches the white number beside the gold credit icon. Keep that part of the Fortnite window visible. The green multiplier, other resources and offline earnings are excluded. Credit Target works independently of Auto Scrap and Droid Watch.

The **Live game balance** should show a number and a small picture of the same amount. If you see **Credit area covered**, move other windows away from the lower left. If you see **Digits unclear**, check the thumbnail for missing or obscured digits. For **Blank game capture**, try windowed fullscreen. An armed target needs a valid reading before it can count down.

Enter a positive number and select a unit. Each step is 1,000 times larger. Choose **Credits** for a whole amount, **K** for thousand, **M** for million, **B** for billion, **T** for trillion, **Qa** for quadrillion or **Qt** for quintillion. For a target of **1.19 Qt**, both **1.19 Qt** and **1.20 Qt** qualify.

For 1.7 million, enter **1.7** and choose **M – Million**. You can also paste **1.7M**, **1.7 million** or **1,700,000 credits**. A typed unit overrides the dropdown when you finish editing. Check the full credit total underneath before arming. Abbreviated amounts accept up to two decimal places. DroidOps compares the displayed balance, which may be rounded by the game. A higher value also qualifies.

Save your work before choosing **Arm PC shutdown**. If the balance is already high enough the countdown can start immediately after verification. Select **Watch in background** to hide the panel. Closing it with X or Escape hides the window while the target remains armed. Three consecutive qualifying readings start a 60-second warning. If the balance drops below target or becomes unreadable, the warning resets and scanning continues. A stalled scanner cancels a pending shutdown. If an armed session returns to a clearly recognised Droid Tycoon lobby, a spoken notification and 60-second cancellable shutdown warning start instead. Unrecognised lobby status produces an alert rather than a shutdown.

**Cancel shutdown** leaves Auto Scrap running. **Stop** or **F8** cancels shutdown and stops controller automation. Closing DroidOps cancels the target. Nothing is armed on the next launch. After the warning, a fresh qualifying balance or confirmed lobby reading requests a forced Windows shutdown. Open apps can close without saving, so save your work before arming shutdown. Screen recognition can be wrong, especially after game interface changes.

## In-game Overlays

Select **Overlays** in the app footer to enable the quick-access buttons, adjust their size, unlock and drag them into place, then lock the position. In windowed or borderless Fortnite, press **F7** to interact with the overlay and press it again to return to the game, or select **DroidOps Overlays** when Alt-Tabbing. The buttons remain click-through while Fortnite is focused. Pop-ups open beside the overlay; buttons on the dashboard open their panels normally. Active controls appear red. Clicking Auto Scrap again stops that action without disarming Credit Target.

## SRB Path/Fusion

Choose a cycle from **Cycle 1–6**, or open **Fusion Recipe Guide**. The image opens
at 100%, in a window sized to the image when it fits on your monitor. Use the
scrollbars on smaller screens, or hold the left mouse button and drag the image. Double-click a part of the image to zoom in there
and double-click again to return to 100%. Use **−**, **+**, **100%**, or **Fit**
for finer control.

## Droid Watch

1. Open **Timers/Alerts → Droid Watch**, or click **Droid Watch Info** in the footer, then choose **Set Notification Window**.
2. Switch to Fortnite within the four-second countdown.
3. Select a tight rectangle around the complete Sandcrawler notification, including the variant and the rarity beside the droid name.
4. Tick each exact variant/rarity combination you want announced.
5. Press **Start Watching**. Use the same dialog to stop it.

The saved rectangle follows the game window. DXcam captures fresh frames on supported primary displays, with MSS fallback elsewhere or when capture fails. Unchanged frames are skipped. The watched area must remain visible, even when using another application. Minimise or cover Fortnite and screen-based monitoring pauses. It cannot detect a notification that the game never shows.

The optional **Voice warning when the notification area is not visible** tells you “Droid Watch can’t see the notification area” once per obscured period, and re-arms when the watched area becomes visible again. The footer shows **ON (NOT VISIBLE)** during the interruption.

All five rarities are selectable across Default, Gold, Diamond, Rainbow, Beskar, Galactic, Stellar, Kyber and Scourge. Stella is accepted as Stellar. Default and Gold require a visible game notification. An alert needs both a recognised variant and rarity that you have selected. Unknown or incomplete labels do not trigger generic rarity warnings.

The installed-language voice groups selected droids confirmed within two seconds, counting matching types. It announces the group, plays the original chime for four seconds, repeats the full group announcement, plays a final four-second chime and stops. A single droid uses its corresponding announcement. World Mission and Rebirth also use the installed-language voice, with the existing chimes. The original English recordings use Courtney. **Test Alert** checks single playback. **History** shows this launch's detected alerts and clears when the app closes.

Keep the watched area small. Optional evidence screenshots and additional OCR are off by default for new settings. The extra OCR engine is available only when DroidOps is installed in English. It uses more memory and its third-party runtime may contact Microsoft. Read [privacy](../PRIVACY.md) before enabling it.

## CB-23 mission loop

Stand at the mission machine, open **CB-23 Loop** and set the mission menu position, cycle timing and camera turn duration for your game settings. Use **Save Settings** to keep them.

Test the turn before starting a long loop. Click **Test Left Turn**, return to Fortnite, close menus and stop moving the mouse. The test waits for the game to stay active for one second. **F10** starts the saved test from inside the game; **F8** cancels it. Adjust the duration until the camera reaches the intended position.

If buttons work but the camera does not, check Fortnite **Settings → Mouse and Keyboard → Lock Input Method as Mouse → Off**. This is a setting to check, rather than a confirmed explanation for every failed turn. [Epic's controller troubleshooting](https://www.epicgames.com/help/c-34254770/c-33726977/a20977468).

The status message can confirm that Windows reported right-stick movement. It cannot confirm the game moved the camera or selected the crate. Check that yourself. Mouse camera mode needs the game in the foreground; Xbox mission mode supports background input. **F9** starts the saved loop. Droid Watch has its own stop control.

## Window and status

The main window stays at **1080 × 780**. Drag its header to move it. Maximise and resizing are disabled. Settings and history open separately.

| Watcher status | Meaning |
|---|---|
| On | Monitoring is running |
| Delayed | Recognition is behind the captured frames; try a smaller crop |
| Stalled | The scanner has stopped reporting progress |
| On (not visible) | The selected game area is hidden or unavailable; the optional warning speaks once |
| Error | Read the full error and use Copy error when reporting it |

Settings are stored per Windows user. Local files are under `%LOCALAPPDATA%\DroidTycoonAutoClicker`; these include rotating logs, learned labels and optional evidence screenshots. Nothing in the app uploads captured frames or session history.

## Reporting a problem

Please include the app version, Windows version, what you clicked and the exact error. If camera input fails, say whether **Test Input** still works. Do not post private screen content or unreviewed diagnostic reports.

If the whole PC turns off or restarts, leave Droid Watch off and follow [restart checks](RESTART_DIAGNOSTICS.md). The cause of the reported restart has not been established. No release check guarantees compatibility with every PC.
## Rebirth Alert

Choose **TIMERS/ALERTS** then **Rebirth Alert**. Use **Test voice** to hear the World Mission chime and the selected voice say “Your base is ready to rebirth.” Tick the box and save to enable monitoring. The setting is off by default and remembered across launches.

Keep the green READY! lettering visible near the bottom centre of Fortnite. The spinning arrows are ignored. DroidOps alerts once when it sees the lettering and once more after 60 seconds if still visible. A missed reminder is skipped. Three seconds of clear, visible game area without the lettering allow a fresh alert when it returns. A covered or minimised window alone does not reset it.

Voice alerts, audio previews and the Credit Target warning tone take turns. The Credit Target countdown and visual warning do not wait for the sound. Rebirth has no game controls.

## World Mission Timer

Open **TIMERS/ALERTS** or the timer status beside Droid Watch. Choose **World Mission Timer**, select **Speak once per mission countdown**, set minutes and seconds remaining and choose **Save**. The default is off with one minute selected. **Test voice** plays the installed-language spoken alert and the original dedicated rising chime. **Back** discards edits. Both timer choices return to Timers/Alerts.

Keep the green globe and digits visible in Fortnite. The reader searches again when the timer moves. A confirmed downward tick at or below the selected time plays the alert, including if you enable it late. An obscured or unreadable clock may delay or prevent an alert. Select a few seconds or more if the game skips 00:00. The footer shows enabled timers. Hover for the last reading or search status.

## Scheduled Drop Timers

Choose **TIMERS/ALERTS** then **Droid Drop Timer** to enable the overlay or change its saved settings. In the Timers/Alerts menu the green/grey switches directly enable or disable each tool; click the rest of a row to open its settings.

Under **1 minute voice reminder**, tick Kyber, Mythic and/or Stellar and choose **Save**. These optional alerts use the installed-language voice only, with no chime. They follow the saved UTC schedule and timing adjustment, even when Fortnite is out of focus or minimised. Switch Droid Drop Timer off to stop both the overlay and reminders.
Kyber is scheduled at :15 UTC, Mythic at :55 UTC, and Stellar at :05 and :35 UTC
each hour. Edit the comma-separated minute marks if the schedule changes.
The countdowns use your PC's UTC clock and recalculate continuously, including
after sleep, a clock change or hour rollover. At the scheduled second they show
00:00, then count down to the next scheduled time. They do not verify that a
droid actually spawned.

For a countdown that reaches zero after a drop, increase **Timing adjustment**
in Drop Timers. The default advances all three countdowns by two seconds.
Use a positive value for earlier zero, a negative value for later zero, or
zero to use unadjusted UTC. The adjustment is saved between launches and
does not change your PC clock or the editable minute marks.

The overlay is off by default. When enabled, it stays visible when Fortnite
loses focus or is minimised. Its default position is centred and 4% below the top
of the game client. If the compass or another HUD element is in the way, change
the horizontal offset and distance below the top in Drop Timers. The schedule,
position and on/off preference are remembered. The overlay is click-through
and does not send any input to Fortnite. Use the main DroidOps button to change
settings. Borderless/windowed Fortnite is recommended.


## Credit forecast and timed shutdown (1.0.72)

Open **Credit Target** and verify the live balance. Enter a target to see a measured rate and estimated arrival. Select **Set target (alert only)** to get a spoken notification without shutdown. The active credit countdown is attached below the drop timers, or sits top centre when drop timers are off. Under **Timers/Alerts**, enter Days, Hours and Minutes in **Shutdown in** and explicitly enable its toggle to arm a separate shutdown timer. A confirmed lobby return or timer expiry starts a 60-second cancellable warning. Save your work; F8 cancels. An estimated credit arrival does not itself trigger any shutdown.
