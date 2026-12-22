<p align="center">
  <img src="media/beta2/cover.png" width="100%" alt="Project GAMMA · The Incredible Hulk (2008) · GenryTheFox">
</p>

<h1 align="center">Project GAMMA</h1>

<p align="center">
  An unofficial PC port of the Xbox 360 version of <strong>The Incredible Hulk (2008)</strong>.<br>
  Play with a mouse and keyboard or a controller. Choose English or Russian text.
</p>

<p align="center">
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.3.3/Project-Gamma-Beta-3-Preview-Setup.exe"><img src="media/beta2/download-en.svg" width="344" alt="Download for Windows"></a><br>
  <strong>Beta 3</strong> · Windows x64 · Requires your Xbox 360 copy (USA GameStop)
</p>

<p align="center">
  <a href="README.ru.md">Русский</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.3.3">Release files</a> &nbsp;·&nbsp;
  <a href="https://t.me/neoteamgenrythefox">Telegram</a> &nbsp;·&nbsp;
  <a href="https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md">Report a bug</a>
</p>

## Start playing

1. **[Download the installer](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.3.3/Project-Gamma-Beta-3-Preview-Setup.exe)** and open it.
2. **Drop your Xbox 360 game into the window.** An ISO, a ZIP or an extracted game folder works.
3. **Choose the language** and click **Install**. To keep your progress, click **Import save** before your first launch. Otherwise, click **Play**.

The defaults are ready to use: 1080p at up to 60 FPS. To play as Eggman or pick your mod tools, open **Customize** before installing.

![Project GAMMA setup with a drop area for the game and a language selector](media/beta3/setup-en.png)

<details>
<summary><strong>Coming from Beta 2? Keep your progress</strong></summary>

Close the game and back up your old `Gamma/Saves` folder. Install Beta 3 into a new, empty folder — not on top of Beta 2.

When setup says **Ready to play**, click **Import save** and choose the file named `HULK.SAV` inside your backup. Only an empty profile accepts an import, so move your progress in before you start playing. Your old installation stays untouched.

</details>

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

### Controls

| Action | Key or button |
| --- | --- |
| Move and look around | WASD and mouse |
| Attack | Left click |
| Grab | Right click or E |
| Jump | Space |
| Confirm | Enter or Space |
| Go back | Backspace or right click |
| Pause | Esc |

Open **Settings → PC Settings** to choose language, resolution and frame rate. Mouse sensitivity changes immediately. Restart the game to apply the other settings.

<details>
<summary><strong>Which graphics mode should I pick?</strong></summary>

- **1080p · up to 60 FPS** is the default. You can change the frame rate cap independently of resolution.
- **1440p · 30 FPS** gives you more detail. On a Full HD display the game scales the picture down to fit.
- **720p** reduces the load on your graphics card. You can select it in the game.

[Beta 2 performance tests](Performance.md)

</details>

## Mods

Use **Gamma Studio** to switch mods on and off, set their order and check for conflicts. **Gamma World** lets you find a neighborhood on the map and move individual objects. The editor is experimental.

| Gamma Studio | Gamma World |
| :---: | :---: |
| ![Mod list and preview](media/beta2/studio.png) | ![Object placement map](media/beta2/world.png) |

**Eggman at the factory** features the optional skin by [DeathCold](https://www.moddb.com/games/the-incredible-hulk-video-game/addons/eggman-dr-robotnic-skin-mod). Select it during setup or keep Hulk's original look. Switch back in Gamma Studio.

![Eggman after the first factory escape](media/beta2/eggman.png)

<details>
<summary><strong>Tools for mod creators</strong></summary>

**Gamma Studio, Gamma World and the SDK are optional parts of setup.** Open **Customize** before installing to add them. Scripts and ZIP tools in Studio require the SDK and Python 3.10 or later. You can play the game without Python.

Guides are included in the `SDK` folder. For packed levels, keep DATASETS on and enable only the `_Full` variant. If mods replace the same file, the last entry in `Mods/enabled.txt` wins. To disable the skin without Studio, close the game and remove the `Eggman` line from this file.

</details>

## Need help?

This is a public beta. We've tested the opening and the factory combat. A full playthrough is still unverified. The game keeps its original voices. The Russian text is still being edited.

[Report a problem](https://github.com/GenryTheFox0/Project-Gamma/issues/new?template=bug.md) in English or Russian. Include the mission, what happened, your graphics card and the settings you picked. Session logs are in `Gamma/Direct/logs`. Remove personal details before sharing an excerpt.

<details>
<summary><strong>Other downloads and compatibility</strong></summary>

The game runs on Windows x64 with DirectX 12. Setup verifies 115 files from the USA GameStop edition for Xbox 360. It accepts ISO, XISO, a ZIP containing one game, a folder or `default.xex`. Your original game files stay in place.

[ZIP with the Beta 3 installer](https://github.com/GenryTheFox0/Project-Gamma/releases/download/v0.3.3/Project-Gamma-Beta-3-Preview-Windows-x64.zip) · [All files and checksums](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.3.3) · [Beta 2 archive](https://github.com/GenryTheFox0/Project-Gamma/releases/tag/v0.2.0) · [Beta 1 archive](https://github.com/GenryTheFox0/Project-Gamma/tree/v0.1.2) · [Beta 1 build notes](BUILD.md)

</details>

## Credits

**GenryTheFox** — PC integration, graphics, controls and mod tools. Based on [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) by **TekRantGaming**. Earlier releases used [ReXGlue](https://github.com/rexglue/rexglue-sdk) and technology from [Xenia](https://github.com/xenia-project/xenia). Thanks to [AD010](https://github.com/AD010/Hulk-NativePC-Source) for research, DeathCold for the skin, R15_Perry and everyone testing the game.

Edge of Reality developed the original game and SEGA published it. Project GAMMA is an independent fan project. [Third-party notices](licenses/).
