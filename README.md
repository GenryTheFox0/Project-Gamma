# Project GAMMA Beta 2 · Windows x64

Eighteen years after the original release, Hulk is back at the factory. The smoke and fire no longer break into a grid in the opening scene. You can now set the frame rate inside the game, change the look of Hulk and move objects around the city with the new mod tools.

**[Download the all-in-one installer](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.2.0/Project-Gamma-Beta-2-Setup.exe)** · [Русская инструкция](https://github.com/GenryTheFox0/Project-Gamma/blob/v0.2.0/README.ru.md)

- Choose 1440p at 30 FPS for detail or try 60 FPS with reconstructed 1080p. A 720p option is available in PC Settings.
- Choose English or Russian independently of the setup language. Original voices are retained. The Russian text is still being edited.
- Pick any combination of the Eggman skin by DeathCold, Gamma Studio, and the mod SDK with Gamma World. Leave Eggman unchecked for the original character skin.
- Gamma Studio manages load order and shows conflicts. Gamma World is an experimental placement editor. ZIP tools and scripts need Python 3.10 or later.

**Install in a new folder.** Choose your USA GameStop Xbox 360 copy as an ISO, XISO, ZIP or extracted folder. Existing Beta 1 players can select the original game data from their previous installation. The Beta 1 updater cannot install this version. Back up your saves first.

**Test coverage.** The opening, first factory QTE and start of combat were tested on an RTX 5060. The experimental mode averaged about 58 FPS after the QTE with some long frames. Later missions, full completion and performance on other systems still need testing. Please include the mission, GPU and profile in a bug report.

![Game language, profiles and optional components](media/beta2/en-setup.png)

### Moving from Beta 1

Select the original game data from `TRG/Base/IncredibleHulk/games/incredible_hulk/game` in your old installation. Back up `Gamma/Saves` with both games closed. Copy it into an empty Beta 2 profile and leave the old DLLs and settings in place.

### Controls and mod tools

Open **Settings → PC Settings** to choose resolution, effects and frame rate independently. Restart to apply graphics or language changes. Esc pauses, Enter or Space confirms and Backspace goes back. Right-click grabs in gameplay. Move the mouse to turn the camera.

[Download Gamma Studio, World and the SDK](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.2.0/Gamma-Studio-SDK-Beta-2.zip) · [Frame timings](Performance.md) · [Telegram](https://t.me/neoteamgenrythefox)

| Gamma Studio | Gamma World |
| --- | --- |
| ![Mod manager](media/beta2/studio.png) | ![Placement editor](media/beta2/world.png) |

![Eggman after the factory QTE](media/beta2/eggman.png)

The optional Eggman skin is by [DeathCold](https://www.moddb.com/games/the-incredible-hulk-video-game/addons/eggman-dr-robotnic-skin-mod). Disable it in Studio or remove the Eggman entry in `Mods/enabled.txt` while the game is closed.

![Fire and smoke before and after the 720p fix](media/beta2/720-before-after.png)

The [build notes](BUILD.md) and launcher sources describe Beta 1. The Beta 2 installer and SDK are distributed through Releases.

## Credits

**GenryTheFox** — Project Gamma, PC integration, graphics fixes, setup, launcher and testing.
Based on [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) by **TekRantGaming**.
Built with [ReXGlue](https://github.com/rexglue/rexglue-sdk) and technology from [Xenia](https://github.com/xenia-project/xenia). Thanks to [AD010](https://github.com/AD010/Hulk-NativePC-Source) for research and R15_Perry and the Hulk community for keeping the project moving.

The original game was developed by Edge of Reality and published by SEGA. This is an independent fan project. Game content and trademarks belong to their respective owners. Third-party notices are in [licenses](licenses/).
