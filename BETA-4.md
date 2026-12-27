# Project GAMMA Beta 4 • 95 release details

**[Download for Windows x64](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.4.7/Project-Gamma-Beta-4-Preview-Setup.exe)** · [Setup and controls](README.md) · [Русский](BETA-4.ru.md) · [Wiki](https://github.com/GenryTheFox0/Project-Gamma/wiki)

**One Windows x64 build. DirectX 12, DirectX 11 and Vulkan.** Bring your save over from Beta 3, head into Manhattan and press F4 in the middle of a jump. Fly around Hulk, frame the skyline and return to the same jump.

This guide covers changes, fixes and returning features. Setup requires your own Xbox 360 USA GameStop copy or a compatible Beta 3 installation.

## A Windows game after the first import

![Manhattan](media/beta4/manhattan.png)

1. The game logic is compiled ahead of time into **Windows x64** code. Your CPU runs the compiled game directly.
2. Setup now prepares a local PC data file, `Gamma-PC.gdat`, from your own Xbox 360 copy.
3. Once installed, GAMMA starts without opening `default.xex`. Keep the original media for reinstalls.
4. No external Xenia installation, `rexruntime.dll` or `rexgpu-xenos.dll` is needed. This independence from external runtime DLLs carries forward from Beta 3.
5. Launch through `Project GAMMA.exe` or go straight into the game with `Gamma\Direct\GAMMA.exe`. Both use the same settings.
6. The single-player startup path no longer probes Xbox Live. Local play, profiles and unlocks work offline.
7. The temporary importer is removed from the installed game once Setup has prepared the data.

## A launcher built around your profile

![Home](media/beta4/launcher-en.png)

8. Home, Profiles, Mods, Achievements and Settings now have their own tabs.
9. Three switchable banners use scenes from the game, including the alley and Manhattan.
10. The home screen shows the active player and whether a save is available before launch.
11. The profile card shows the selected renderer and FPS cap.
12. The achievement card reads the current profile’s unlock count and score.
13. The Mods card reads the enabled list and takes you to the mod tools.
14. The Photos shortcut opens the screenshot folder directly.
15. The launcher can bring an already running game back to the foreground.
16. The footer links to Discord, Telegram, GitHub and an optional support panel.

## Fox Drive

17. The launcher plays **Vault** from GenryTheFox’s Fox Drive project. The full three-minute stereo track is included locally.
18. The track fades in on open and fades out as the game starts.
19. Pause, resume or jump to another point on the timeline. The track loops at the end.
20. The volume slider and mute button operate independently of in-game sound.
21. Volume and pause preferences are saved for the next launch.
22. If Windows cannot play the music, the Play button still starts the game.

## Three renderers, one installation

23. **DirectX 12** remains the default Windows renderer and the starting point for troubleshooting.
24. **DirectX 11** joins the release as a second Windows option on compatible hardware.
25. **Vulkan** is available in the same Windows build, with its own shader and material preparation.
26. Change renderer before starting or inside PC Settings. Restart the game to switch APIs.
27. All three choices share the same profiles, save locations and keyboard bindings.
28. The PC menu, achievement collection and exit confirmation remain accessible when switching renderers.

## From 30 to 240 FPS

![Launcher settings](media/beta4/launcher-settings-en.png)

29. The FPS slider accepts every whole number from **30 through 240**. That is 211 possible caps.
30. Use the mouse for large changes or step by one for values like 71 and 72.
31. Use the monitor shortcut in the launcher or press Enter on the frame rate row in the game to match the reported refresh rate within the supported range.
32. The launcher and pause menu read and write the same cap.
33. V-Sync has its own switch. Your monitor, driver and workload still affect the displayed frame rate.
34. A high cap does not require lowering the selected scene resolution. **60 FPS** remains our campaign recommendation.

## Screen resolution and 3D detail

35. Choose windowed, borderless or a supported Windows display mode.
36. Alt+Enter switches between a window and full screen.
37. The launcher shows the desktop resolution and refresh rate reported by Windows.
38. Display options include 2048×1080, 2560×1440, 3840×2160 and 7680×4320 when the monitor and driver offer them.
39. Unavailable monitor modes are disabled in the list.
40. The 3D scene has a separate resolution selector. You can keep a high display resolution while reducing GPU load.
41. New low-resolution choices include 640×360, 854×480 and 960×540.
42. 800×600 and 1024×768 are available alongside the widescreen presets.
43. The familiar 720p, 1080p and 1440p scene modes remain available. **1440p is the maximum internal resolution** in Beta 4.

## Manhattan and the two fixes in issue #1

44. Fixed the background buildings that moved with the camera. The distant skyline now uses the full surface instead of a cropped corner.
45. A separate City page groups the settings for view distance, loading, detail and fog.
46. The extended city view moves the far plane from 2,000 to 3,000 world units.
47. The city can prepare adjacent zones earlier as you travel.
48. Street props stay visible longer with block detail set to 150%.
49. Building detail uses matching models that already exist in the city data. Collision and destruction stay with the original objects.
50. The city fog setting lets you push the haze farther down the avenue without changing interior scenes.
51. Pedestrians can appear farther ahead and stay around longer as you pass. Scripted encounters keep their original rules.
52. Traffic lanes are prepared earlier, while the car population limit stays in place.
53. A short-frame physics correction targets swinging doors on damaged cars carried by Hulk. We tested hinge behaviour separately. Please send a clip if you can still reproduce it in play.

## Photo Mode over Manhattan

![Photo Mode](media/beta4/photo-mode.png)

54. Press **F4** to hold a scene and open Photo Mode.
55. In the city, detach the camera and fly between buildings with WASD.
56. Q and E move the camera down and up.
57. Hold the right mouse button to look around or use the arrow keys.
58. Shift accelerates long flights. Ctrl gives you fine control for close-ups.
59. R brings the camera back to Hulk.
60. F switches between camera movement and image adjustments.
61. Choose Original, Ice City, Warm Film, Noir, Steel, Sepia or Gamma.
62. Adjust zoom from 1× to 3× and exposure from −2 to +2.
63. Contrast, saturation, colour temperature and vignette each have their own controls.
64. G toggles the framing grid. H hides the panel, and Tab toggles the HUD in supported scenes.
65. **F5** writes a PNG into `Photos`. Esc returns to play.

## Achievements, saves and controls

![In-game menu](media/beta4/main-menu.png)

66. Open **Achievements** from the main menu or press **F6** while playing.
67. Collect 50 local achievements worth a total of 1,000 points.
68. Filter the collection by all, unlocked or locked entries.
69. Unlocked achievements can be reviewed in reverse chronological order.
70. Choose an unlock sound or turn the notification sound off.
71. Six local profiles keep separate progress and achievement records.
72. Recovery options let you use a backup without sacrificing an occupied save slot.
73. The launcher preserves key bindings when you change graphics settings.
74. Rebind actions in PC Settings, adjust mouse sensitivity and switch between mouse, keyboard and controller.
75. Choose the PC interface language separately from the game text. The PC interface supports English, Russian, Spanish, Brazilian Portuguese and French.
76. Adjust game volume and speaker settings from the pause menu.
77. Select **Exit game** in the main menu or press **F10** for a confirmation. Esc cancels it.

## Smoother frames and PC internals

78. DirectX 11 avoids repeated Windows memory queries for pages already known to be available.
79. The same scripted city route went from 12.25 to 59.94 FPS in the DX11 development comparison. See the measurement notes below.
80. DirectX 12 can recycle texture memory when streamed textures leave the working set.
81. The Windows renderer can upload compatible texture and index data directly.
82. Vulkan prepares frequently used shaders during startup and reuses local cache entries on later runs.
83. Vulkan also prepares combinations of materials and render state ahead of the first city run.
84. The renderer tracks the memory used by textures, render targets and surfaces waiting for GPU completion.
85. The Windows audio path handles supported PCM streams and 5.1 output, with overload protection for problematic audio buffers.
86. Compiled calls can use resolved x64 addresses directly in place of repeated table lookups.
87. Desktop services now handle more calls with typed arguments. Some original data layouts and graphics command formats are still used internally.

## Installation and mod tools

![Setup](media/beta4/setup-en.png)

88. Drop your installed Beta 3 folder onto Setup to use it as the source for Beta 4.
89. On the same drive, unchanged data files can be shared between versions to cut copying and disk use.
90. Use a new empty destination. Setup checks the source files and leaves the old installation in place.
91. Use **Import save** before the first launch to copy progress into an empty profile. Achievements are stored separately.
92. A fresh install accepts a USA GameStop Xbox 360 disc folder, its `default.xex`, ISO, XISO or a ZIP with one game.
93. Customize lets you choose a shortcut, graphics preset and optional mod tools before installation.
94. Gamma Studio manages installed mods and their load order. Gamma World opens the placement editor.
95. The optional SDK includes texture and mod tools. DeathCold’s Eggman skin remains opt-in.

## What we verified

Two DX11 development builds ran the same first 45 seconds in the city on an RTX 5060, at 1080p with a 60 FPS cap and warm caches. The count of frames over 100 ms fell from 143 to zero. See the [measurements and limitations](Performance.md).

A clean upgrade from Beta 3 imported a copy of a save and reached Manhattan through the new launcher with Vulkan and a 72 FPS cap. That run prepared 207 of 207 shader variants and 117 of 118 materials ahead of use. First encounters can still cause hitches.

The skyline correction was checked in the city. We tested the door correction on the hinge logic in isolation. We still welcome confirmation from the original setup. [Issue #1](https://github.com/GenryTheFox0/Project-Gamma/issues/1) · [Report a problem](https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md)

Beta 4 is a Windows preview. Full campaign coverage, all GPU models and all caps above 60 FPS remain unverified. Android and multiplayer are outside this build.