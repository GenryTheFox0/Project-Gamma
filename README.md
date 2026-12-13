![Project Gamma · Beta 1](media/cover.png)

# Project Gamma

**The Incredible Hulk (2008) · Unofficial Xbox 360 port for Windows x64**  
[**Download Beta 1**](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.1.2/Project-Gamma-Setup.exe) · [ZIP](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.1.2/Project-Gamma-Beta-1-Windows-x64.zip) · [Русская версия](README.ru.md) · [Telegram](https://t.me/neoteamgenrythefox) · [Building from source](BUILD.md)

For years, PC players asked for the world and visual effects of the Xbox 360 release. Project Gamma brings that version to Windows with mouse look, keyboard prompts that switch as you play, and a fix for the grid that appeared when rendering above 720p.

**Beta 1 is an early graphics and controls test.** The opening and first factory sequence have been tested. A full playthrough, later missions and performance across GPUs are still unverified. Do not rely on this build for your only copy of a save.

![Inside the factory, captured by GenryTheFox](media/factory.png)

## Install

1. Download **Project-Gamma-Setup.exe** from the project's GitHub Releases. The source archive is for developers.
2. Drag a compatible Xbox 360 ISO, ZIP or extracted game folder into the installer. A ZIP can contain a single ISO or a folder tree. Select a new or empty destination.
3. Select **Install**, then **Open launcher**. Pick a graphics mode and press **Play**.

The importer checks 115 files by SHA-256 against the USA GameStop build, title ID `534507F1`. A renamed ISO is fine. A different executable, region, modified archive or incomplete dump will be rejected. Your source stays in place. Allow 5 GB of free space for the installation or up to 15 GB when the ZIP contains an ISO. Use a short writable path.

The launcher speaks English and Russian. The game itself uses the original text. Russian game localization is in development.

## Graphics

**Beta 1 hotfix v0.1.2** adds two GPU choices. In **Graphics**, choose **Dedicated** (default) or **Integrated**, then restart the game. If the requested type is unavailable, Gamma uses a compatible GPU. Check the actual model in **Console**. The report includes both your preference and the GPU in use. Repeated CPU scheduling warnings are limited to one per session.

| Mode | Scene size | Suggested use |
| --- | ---: | --- |
| Gamma upscale | 1280 × 720 | Lower GPU load |
| Quad HD | 2560 × 1440 | Recommended for a 1080p screen |
| Ultra HD | 3840 × 2160 | More headroom and 4K testing |

The window size and render size are independent. Quad HD renders 3D at 1440p and filters it down to a 1080p screen. Original assets and videos keep their own resolutions. The **4K effects** option applies to selected effects and atlases.

In the original colour and depth shuffle, a fractional pixel index could introduce a repeating pattern. Gamma corrects the sampling phase and transfers compatible colour surfaces between GPU textures. Other passes, depth, command processing and synchronization still use the ReXGlue Xenos D3D12 backend. If the image breaks, disable **Direct texture transfer**, restart, and include the result in your report.

| Earlier 2× render | Beta 1 with the correction |
| --- | --- |
| ![Earlier grid around the lamp](media/grid-before.png) | ![Cleaner window frames and lamp](media/grid-after.png) |

These are crops from separate runs of the opening sequence. Compare the lamp and railing. Moving characters differ between runs.

## Controls

| Action | Default |
| --- | --- |
| Move / camera | WASD / mouse |
| Attack / grab | Left click / right click or E |
| Jump / confirm | Space / Space or Enter |
| Pause / back | Esc / Backspace or right click |
| Right stick click | Middle mouse or K |

Choose **Automatic** for in-game keyboard and controller prompt switching. See **Controls** in the launcher for the whole layout. Backtick no longer opens a developer overlay.

## Updates and crash reports

Choose **About → Check for updates**. The launcher checks GitHub when you ask, prompts before downloading, verifies the version, SHA-256 and project signature, then starts the installer. You can also close the game and use **Update** in a newer installer. Keep the game folder, `Gamma/Saves`, and `Gamma/settings.ini` together. Previous program files go to `Gamma/Backups`.

If the game closes unexpectedly, open **Console → Copy report**. Include your mission, GPU, graphics mode and reproduction steps. The report only includes selected technical fields. Review it before sharing. Raw logs may contain local paths. Never attach a disc image, save, game executable, crash dump, credentials or an entire logs folder.

## Screenshots

| [Setup](media/setup.png) | [Launcher](media/launcher.png) |
| --- | --- |
| ![Setup](media/setup.png) | ![Home](media/launcher.png) |
| [Graphics](media/graphics.png) | [Console during a diagnostic test](media/console.png) |
| ![Graphics](media/graphics.png) | ![Console](media/console.png) |
| [Controller and mouse](media/input.png) | [In-game prompts](media/controls.png) |
| ![Input](media/input.png) | ![PC prompts](media/controls.png) |
| [Opening alley](media/alley.png) | [Factory close-up](media/emergence.png) |
| ![Opening](media/alley.png) | ![Factory](media/emergence.png) |

## Looking ahead to Beta 2

The plan is to provide an SDK for mod authors, add PC options to the original in-game Settings menu, write and review a Russian translation, and test a 100% completion run. These are development targets for the next beta.

## Credits

**GenryTheFox** — Project Gamma, PC integration, graphics fixes, setup, launcher and testing.  
Based on [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) by **TekRantGaming**.  
Built with [ReXGlue](https://github.com/rexglue/rexglue-sdk) and technology from [Xenia](https://github.com/xenia-project/xenia). Thanks to [AD010](https://github.com/AD010/Hulk-NativePC-Source) for research and R15_Perry and the Hulk community for keeping the project moving.

The original game was developed by Edge of Reality and published by SEGA. This is an independent fan project. Game content and trademarks belong to their respective owners. Third-party notices are in [licenses](licenses/).
