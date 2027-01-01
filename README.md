<p align="center">
  <img src="media/beta4/cover.png" width="100%" alt="Project GAMMA · The Incredible Hulk (2008) · GenryTheFox">
</p>

<h1 align="center">Project GAMMA</h1>

<p align="center">
  An unofficial PC port of the Xbox 360 version of <strong>The Incredible Hulk (2008)</strong>.<br>
  Native Windows x64 recompilation · DirectX 12 · DirectX 11 · Vulkan
</p>

<p align="center">
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Full-Setup-1.0.1.exe"><img src="media/beta2/download-en.svg" width="344" alt="Download for Windows"></a><br>
  <strong>Full Setup 1.0.1</strong> · Windows x64 · Requires your Xbox 360 copy (USA GameStop, or <a href="Port/README.md#europe-edition">Europe from source</a>)
</p>

<p align="center">
  <a href="README.ru.md">Русский</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v1.0.0">Release files</a> &nbsp;·&nbsp;
  <a href="https://t.me/teamgenrythefox">Telegram</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md">Report a bug</a>
</p>

**[1.0.2 patch · 4:3 fire and smoke · 30.8 MB](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Particles-1.0.2.zip)** · [Checksums](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/SHA256SUMS-1.0.2.txt)

New players should run Full Setup 1.0.1 above first. This patch works on 1.0.0 and 1.0.1 and includes the 21:9 and 32:9 update. Close GAMMA and its launcher. Back up **Project GAMMA.exe**, **Gamma/Direct/GAMMA.exe**, **Gamma.version** and **SDK/addresses.bin** if present. Extract the ZIP beside Project GAMMA.exe and allow replacement. Skip the older ultrawide patch after updating.

Fire and smoke are back in the opening factory at 800×600 on DX12, DX11 and Vulkan. Thanks to **R15_Perry** for the test case and the widescreen canvas experiment. If another scene is missing effects, try an internal resolution of 1280×720 or higher.

**[1.0.2 source and SDK](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Developer-Kit-1.0.2.zip)** · [Build the player from your own default.xex](Port/README.md). The script prepares build.ninja and 128 C++ units locally.

**[F7 — transform into Red Hulk](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-v1.0.0-Crimson-Red-Hulk-F7.zip)** · Optional Crimson mod for Windows 1.0, 98.5 MB.

**Mods → Gamma Studio → Install ZIP**. Tap F7 in gameplay. Let the transformation finish, then tap it again to return. [Full instructions](https://github.com/GenryTheFox0/Project-Gamma/wiki/Controls).

**[What's new in 1.0](V1.md) · [A letter to the players](THANK-YOU.md) · [Port source](Port/README.md) · [SDK](Port/SDK/Guide.md)**

Open **Mods → HD textures** in the launcher to install or disable the optional pack. F8 charges a jump and F9 triggers three attack taps. The developer files and separate decompilation reference are on the [1.0 release page](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v1.0.0).

**[Beta 4 archive · 95 changes](BETA-4.md)** · [Wiki](https://github.com/GenryTheFox0/Project-Gamma/wiki) · [Discord](https://discord.gg/T2Y2PwAuz7) · [Test results](Performance.md)

## Why bring Hulk to PC again?

SEGA’s 2008 Windows release was closer to the PS2 and Wii versions. GAMMA brings the Xbox 360 game to Windows. Look at the firelight on the factory walls and the buildings visible from Manhattan’s rooftops. You can adjust viewing distance separately from image sharpness.

**[Compare PS2, the old Windows release and GAMMA](https://github.com/GenryTheFox0/Project-Gamma/wiki/Versions)** · [Help with save transfer](https://github.com/GenryTheFox0/Project-Gamma/wiki/Setup)

## Take the camera over Manhattan

Press **F4** at the top of a jump, fly between the buildings, frame a shot and press **F5**. Esc returns you to the jump. The skyline now stays with the city as you turn.

![Photo Mode above the rooftops](media/beta4/photo-mode.png)

## Start playing

**Known issue:** Particle effects may disappear at internal resolutions below 720p. For the best experience, use 1280×720 or higher.

1. **[Download Setup](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-V1-Full-Setup-1.0.1.exe)**. Drag in your **installed Beta 3 folder** or your own Xbox 360 **USA GameStop** copy. A game folder, `default.xex`, ISO, XISO or a ZIP with one game works. The published Setup does not support the **Europe** disc yet. [Build a Setup that does](Port/README.md#europe-edition).
2. Select a **new empty folder**, choose the language and click **Install**. Your old installation stays in place. Setup can reuse unchanged data on the same drive.
3. **Keeping your progress?** Back up `Gamma\Saves` first. On the last Setup screen, click **Import save** before playing and select the file `Gamma\Saves\HULK.SAV\HULK.SAV` from your old installation. It needs an empty profile.
4. Click **Play**. For the campaign, start with DirectX 12, 1080p and a 60 FPS cap. The first launch prepares shaders.

![Game Setup and Beta 3 upgrade](media/beta4/setup-en.png)

The installer includes the port and mod tools. You supply the original game. Once imported, you can play offline without a separate emulator, ReXGlue runtime DLLs or `default.xex`. Keep the original media for future installations.

## One launcher, six profiles

![Project GAMMA home screen](media/beta4/launcher-en.png)

Check your profile, browse 50 achievements, open mods or change your graphics settings. The launcher plays **Fox Drive — Vault** by GenryTheFox. Its volume and pause controls are independent of game audio. Start the game and the music fades away.

| What you want to do | Where to go |
| --- | --- |
| Try a different renderer | Choose DirectX 12, DirectX 11 or Vulkan in Settings and restart the game. |
| Match the monitor | Pick any whole FPS limit from 30 to 240. Rates above 60 are experimental. |
| Ease the load on an older PC | Leave the screen mode alone and try 720p, 540p, 480p or 360p for the 3D scene. |
| Get a sharper scene | Try 1440p. Display modes go up to 8K on compatible monitors. The internal limit is 1440p. |
| See farther down the street | In PC Settings → City, try 3000 view distance and 150% block detail, then restart. |

![Launcher settings and monitor controls](media/v1/launcher-settings-en.png)

Press **F11**, double-click the top bar or use the button beside Close to open the launcher in full screen. Esc returns to the window. You can also drag any edge to resize it. The pages adapt to the screen, including ultrawide and portrait monitors.

Setup, the launcher and Gamma Studio also work without a mouse. Press Tab to move, Enter or Space to select, and the arrow keys to change sliders, tabs and lists. Screen readers can read the controls.

## Controls

| Key | Action |
| --- | --- |
| WASD, mouse and Space | Move, look around and jump |
| Left and right mouse buttons | Attack and grab |
| Esc, Enter and Backspace | Pause, confirm and go back |
| F4 and F5 | Photo Mode and PNG capture |
| F6 and F10 | Achievements and exit confirmation |
| **F7** | [Red Hulk · Crimson](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-v1.0.0-Crimson-Red-Hulk-F7.zip) |
| F8 and F9 | Charge a jump and trigger a three-tap attack sequence |
| Alt+Enter | Windowed or full screen |

In Photo Mode use WASD, Q/E and right-drag to fly. Shift speeds up, Ctrl slows down, H hides the panel and G toggles the grid. Switch between flying and grading with F. Open the Photos folder from the launcher.

## What changed on screen

### Beta 1 · The alley lights

Look at the streetlamp on the left and the railing under the windows. The first high-resolution build drew a fine grid across them. Beta 1 fixed that pattern.

| Before the fix | After the Beta 1 fix |
| :---: | :---: |
| ![Grid around the lamp and windows](media/grid-before.png) | ![Clearer edges around the lamp and railing](media/grid-after.png) |

These are separate runs of the opening scene, so the moving characters appear in different positions.

### Beta 2 · Fire and smoke

At the factory, you could still see blocks in the fire and smoke at 720p. Beta 2 fixes those effects at the original resolution too. **Before** is on the left, **after** on the right.

<p align="center"><img src="media/beta2/720-before-after.png" width="576" alt="Fire and smoke at 720p, before on the left and after on the right"></p>

### Beta 3 · The factory lights

The new Windows runtime brings back the contrast in the factory. You can see the wall through the glow of the fire, and Hulk’s punches leave a green trail again.

| The factory in Brazil | Hulk's strikes |
| :---: | :---: |
| ![The factory fire with visible detail](media/beta3/factory.png) | ![A punch leaving a green trail](media/beta3/strike.png) |

## Screenshots

Break out of the factory in Brazil, leap across the rooftops of Manhattan and tear through the city as Hulk. GAMMA keeps the original Xbox 360 menus and adds PC settings right inside them. Switch from a controller to the keyboard and the button prompts change with you.

| The opening alley | Hulk breaks free |
| :---: | :---: |
| ![The opening alley](media/alley.png) | ![Hulk emerging from the rubble](media/emergence.png) |
| **The factory in Brazil** | **Mouse prompts** |
| ![Fire and smoke in the factory](media/factory.png) | ![In-game prompt for a mouse attack](media/controls.png) |

## Mods

Use **Gamma Studio** to switch mods on and off, set their order and check for conflicts. **Gamma World** lets you find a neighborhood on the map and move individual objects. The editor is experimental.

| Gamma Studio | Gamma World |
| :---: | :---: |
| ![Mod list and preview](media/beta2/studio.png) | ![Object placement map](media/beta2/world.png) |

**Eggman at the factory** features the optional skin by [DeathCold](https://www.moddb.com/games/the-incredible-hulk-video-game/addons/eggman-dr-robotnic-skin-mod). Select it during setup or keep Hulk's original look. Switch back in Gamma Studio.

![Eggman after the first factory escape](media/beta2/eggman.png)

<details>
<summary><strong>Tools for mod creators</strong></summary>

**[Mod SDK guide](Port/SDK/Guide.md)** · [Русская инструкция](Port/SDK/Guide.ru.md) · [SDK source](Port/SDK)

**Gamma Studio, Gamma World and the SDK are optional parts of setup.** Open **Customize** before installing to add them. Scripts and ZIP tools in Studio require the SDK and Python 3.10 or later. You can play the game without Python.

**For mod authors.** [GAMMA Slots](Port/SDK/Slots.md) is an experimental CLI for packaging ARC record changes and checking whether mods can be combined. It requires the installed Beta 4 SDK.

Guides are included in the `SDK` folder. For packed levels, keep DATASETS on and enable only the `_Full` variant. If mods replace the same file, the last entry in `Mods/enabled.txt` wins. To disable the skin without Studio, close the game and remove the `Eggman` line from this file.

</details>

## Need help?

A full campaign playthrough and every high-FPS setting still need testing. [Report an issue](https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md) with the location, graphics card, renderer and FPS cap. Remove personal data from log excerpts. Please leave game files and saves off GitHub.

[Update ZIP from Beta 4](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/Project-GAMMA-v1.0.0-Windows-x64-Update-from-v0.4.7.zip) · [Checksums and release notes](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v1.0.0) · [Beta 3](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.3.3) · [Earlier builds](https://github.com/GenryTheFox0/Project-Gamma/releases) · [Beta 1 build notes](https://github.com/GenryTheFox0/Project-Gamma/blob/v0.1.2/BUILD.md)

## Credits

Special thanks to [**dcmpbass**](https://github.com/dcmpbass) for collaborating on the Xbox 360 decompilation of The Incredible Hulk (2008). The recovered function names, descriptions and class information helped us connect GAMMA addresses to readable entries in the SDK.

**GenryTheFox** — PC integration, graphics, controls and mod tools. Based on [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) by **TekRantGaming**. Earlier releases used [ReXGlue](https://github.com/rexglue/rexglue-sdk) and technology from [Xenia](https://github.com/xenia-project/xenia). Thanks to [AD010](https://github.com/AD010/Hulk-NativePC-Source) for research, [lilsy372](https://github.com/lilsy372/The-Incredible-Hulk-Gamma-Reborn) for the Europe (PAL) build configuration, DeathCold for the skin, R15_Perry and everyone testing the game.

Edge of Reality developed the original game and SEGA published it. Project GAMMA is an independent fan project. [Third-party notices](Port/licenses/).
