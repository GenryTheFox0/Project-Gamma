> **Building V1.0.2?** Follow the [current Windows player guide](Port/README.md) or [инструкция на русском](Port/README.ru.md). The rest of this page documents the historical Beta 1 frontend.

# Project Gamma · Beta 1 build notes

This is the Windows frontend, offline importer, updater and renderer patch for an existing local recompilation. It does not contain a game executable, original archives, a disc image or generated PowerPC sources. The runtime patch targets the exact ReXGlue revision listed below.

The Europe target and the display and asset tools below are for this experimental Beta 1 source tree. The V1 player uses a different runtime with [its own Europe build](Port/README.md#europe-edition).

## Native build

- [TekRantGaming game base](https://github.com/TekRantGaming/incredible-hulk-recompiled) at `8caa5cb9978f7109eaff9fc763e401444868bdb6`
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) at `f5337cdc947ff6d4c4196737e2c807a48f2a1fc2`
- Windows x64, Visual Studio C++ Build Tools, Windows SDK including FXC, LLVM, CMake, Ninja, Git, Python 3 and the .NET Framework 4.8 compiler

Prepare a private working directory containing `TRG/Dev` and its initialized `sdk-src` checkout. Follow the upstream Windows build guide with your own compatible disc. Before compiling the modified SDK, apply `patches/Gamma-ReXGlue-D3D12.patch` to a clean SDK checkout with `git apply`. The patch omits generated shader bytecode. Generate the three headers using the FXC commands in `patches/build-renderer.ps1`. That script expects this source directory to be a sibling of `TRG` and an already configured SDK build tree. Install the SDK and finish the Release game build from the upstream guide.

Keep a local runtime staging folder containing the patched GPU and runtime DLLs, TracyClient.dll, the four MSVC runtime DLLs listed in Source/Pack.py, LICENSE.txt and THIRD-PARTY-NOTICES.txt. Keep these local build outputs outside this repository.

## Windows installer

Run the following command from a Windows developer shell with the native compiler and SDK include environment loaded. Replace the two paths with your private working directories.

```powershell
.\Build-release.ps1 -Dev ..\TRG\Dev -Runtime ..\Runtime
```

The build links the existing game objects with a release host without the console key binding. It compiles the launcher, prepares the allowlisted package and embeds it in the offline setup program. The setup includes the compiled PC game executable, including translated game code. The original executable and disc resources must be supplied by each player. Keep release artifacts separate from the public source tree. No publication step runs.

## Europe (PAL) edition

The native code is compiled from one `default.xex`, so each setup build accepts one disc edition. `Source/Disc.manifest` lists the USA GameStop files and `Source/Disc-Europe.manifest` lists the Europe (En, Fr, De, Es, It) files. Both use title ID 534507F1. The Europe disc has media ID 2BA1D2F6 and a `default.xex` SHA-256 starting with `EDE8B62B`. The published setup supports only the USA edition.

1. Use [Gamma Reborn](https://github.com/lilsy372/The-Incredible-Hulk-Gamma-Reborn) at `84a9de6` as `TRG/Dev`. Keep the SDK revision and patch listed above.
2. Copy `patches/indirect_funcs_media2.toml` over the file of the same name in `TRG/Dev`. The original lists one function. Without the full list the game stops at launch with `Call to invalid or unregistered function at guest address 0x82123190`.
3. Place `default.xex` from your Europe disc in `TRG/Dev/game` and build with `tools\build_game.bat media2`. If the first build only generates code, run it again to compile that code.
4. Package it with `.\Build-release.ps1 -Dev ..\TRG\Dev -Runtime ..\Runtime -Edition Europe`. The result is `Release/Project-Gamma-Europe-Setup.exe`.

Tested on a GTX 1650 with a Europe ISO: import, intro videos, menus, saving and the start of the first mission. On that card the 720p and Full HD scenes hold about 30 FPS. Later missions are untested. The log reports a missing `_a35_21.bin`, which the Europe disc does not contain. The updater looks for a Europe asset, so it does not offer the USA setup to a Europe installation.

To describe another disc, run `python scripts/make_disc_manifest.py <image.iso> <output.manifest>`. A new manifest also needs native code compiled from that disc's executable.

## Display options in the source build

These options are on the Graphics page of the launcher built from this repository. The published Beta 4 has its own settings.

| Option | What it does |
| --- | --- |
| Full HD scene | Draws the scene at 1920 × 1080, so a 1080p screen shows it without scaling. Default on screens up to 1080p. |
| Quad HD and Ultra HD scene | On a smaller screen the picture is scaled down, which also smooths edges (supersampling). |
| Anti-aliasing | FXAA in two strengths. |
| CAS and FSR 1 | CAS sharpens. FSR 1 upscales and sharpens a scene that is smaller than the screen. |
| Draw distance | Multiplies the object detail distances and the camera's far limit by up to 3. |
| Skip to the title screen | Skips the legal notice, the four logo videos and the autosave notice. The game's own loading text remains. |
| Pre-compile shaders | Compiles every shader and draw state found in the game files before the title screen, with a progress window. On by default. The first start took 27 seconds on the test PC, later starts under a second. |
| Mods | Applies the files in `Gamma/Mods`. |

Draw distance and mods never change the imported game files. The launcher writes small patches to `Gamma/Cache`, and the runtime applies them while the game reads its archives.

The runtime reads these environment variables, which the launcher sets: `GAMMA_NATIVE_1080=1` (needs `--resolution_scale=2`), `GAMMA_SKIP_INTRO=1`, `GAMMA_PRECOMPILE` (the folder that holds `default.xex`), `GAMMA_PRECOMPILE_TEXT` (the label of the progress window) and `GAMMA_OVERLAY` (folders separated by semicolons, the last one wins).

Pre-compiling removes the pauses for new shaders. Textures, sounds and levels still load from the disk, because the game data is larger than the memory the game uses.

Frame generation is not included. FSR 3 needs motion vectors, which this game does not produce, and the SDK's FidelityFX fork has its frame generation provider disabled. This build runs the game at 30 FPS.

Tested with a Europe disc on a GTX 1650 at 1080p: title scene, menus and the first fights at 27 to 30 FPS with 3× draw distance. The open city and later missions are untested.

## Asset tool

`scripts/hulk_assets.py` extracts and imports game assets. Edit or upscale the files in between with any tool you like. It needs Python 3.10 or newer with Pillow and NumPy (`pip install pillow numpy`). Movies also need [ffmpeg](https://ffmpeg.org/) on PATH or `--ffmpeg <path>`. `<game>` is the folder that holds `default.xex`.

```powershell
python scripts/hulk_assets.py extract <game> Work\hulk --type textures --match "*hulk*"
python scripts/hulk_assets.py import <game> Work\hulk "<installation>\Gamma\Mods"
```

Movies are extracted only with `--type movies`. Import writes changed files into a **new folder**. For the Beta 1 player, close the game and move any existing Gamma/Mods folder to a separate backup before using that path. If an asset fails, nothing is published. To return to the original game, turn Mods off. Beta 4 has its own mod loader. These overlay files require this renderer patch. `list` shows the assets and `verify` checks that they convert without loss.

| Asset | Extracted as | Import rules |
| --- | --- | --- |
| Textures | PNG, stored upside down as in the game | Same shape, sides in multiples of 4, up to 8192. Larger sizes work. |
| Cube maps and HDR textures | DDS | Extract only. |
| Models | OBJ with positions and UVs | Same number and order of vertices. No new geometry or bones. |
| Sounds in IMA format | WAV | 16-bit PCM. Longer sounds are cut to the original length. |
| Sounds in MPEG format | MP2 | Same format, not larger than the original. |
| Movies and cutscenes | MKV with the original video and every language | Save the edited video over the MKV, or next to it with the same name, such as `5111A.mp4`. Any format ffmpeg reads works. The length must match. The original sound is kept. |
| Other records (`--type raw`) | BIN | Same size. |

The renderer keeps up to 1 GB of replacement textures in video memory and shows the originals beyond that. Do not share extracted game files.

Movies are converted to the MPEG-1 video the game plays, up to 1280 × 720. The originals are 640 × 360, except the 1280 × 720 logos. `--video-height 1080` allows 1920 × 1080, but the game decodes movies on the processor: on the test PC (GTX 1650 laptop) a cutscene held 30 FPS at 720p, but at 1080p 63 seconds of video took 84 seconds. The `pal_movies` folder holds 25 fps copies for 50 Hz mode. The Europe test build plays the `movies` folder.

## Updating

The default channel is `GenryTheFox0/Project-Gamma`. The local override `Gamma/releases.txt` accepts a single owner/repository name. The launcher reads the numeric tag from update-channel.txt on main. If that request fails it checks the public release list, including published pre-releases. Update this pointer after publishing and verifying the assets. A version must have a numeric tag such as `v0.2.0`, be strictly newer, and provide both `Project-Gamma-Setup.exe` and `Project-Gamma-Setup.exe.sig`. The ZIP for manual installation is optional. Do not rename the two updater assets.

The detached signature covers the project identifier, numeric version and SHA-256 digest. The launcher pins the public verification key. Changing the repository alone does not grant signing authority. No API token is needed. The update signature is distinct from Windows Authenticode.

Maintainers use `-Sign` in the Windows profile that owns the matching private signing key. Keep private keys out of the repository. Forks must choose their own channel and public key before distributing a first build. Do not assume installations with an existing trusted key will accept another key.

## Limits

Disc verification is exact. The installer does not convert other game revisions. The SDK still handles PM4, interrupts, depth and incompatible resolves. Some effects use lower-resolution stages. The in-game text is not translated by this installer. The initial QA coverage is the opening sequence and first factory area.

### Credits for the Europe edition, display options and asset tool

- [Gamma Reborn](https://github.com/lilsy372/The-Incredible-Hulk-Gamma-Reborn) by lilsy372 (MIT): the Media 2 build preset, manifest and branch target list for the Europe executable.
- [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) by TekRantGaming (MIT): the project Gamma Reborn is forked from, and `tools/find_missing_funcs.py`, which made `patches/indirect_funcs_media2.toml`.
- [AD010](https://github.com/AD010/Hulk-NativePC-Source) (MIT): the archive, texture, model and sound format research behind `scripts/hulk_assets.py` and the draw distance option.
- [ffmpeg](https://ffmpeg.org/) (LGPL or GPL, not included): reads and converts movies for the asset tool.
- [AMD FidelityFX](https://gpuopen.com/fidelityfx-super-resolution/) FSR 1 and CAS (MIT), through the shaders included in the ReXGlue SDK.
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) 0.10.0 and the [Xenia](https://github.com/xenia-project/xenia) technology it uses: code generation and runtime.

Licence texts are in [licenses](licenses/).
