# Project GAMMA · Windows 1.0.2 source

Windows port source, build adapters and Mod SDK for 1.0.2. Internal filenames retain some older version numbers. For modding, start with the examples below.

[Build the Windows player](#build-the-windows-player) · [Europe edition](#europe-edition) · [Asset tool](#asset-tool) · [Русский](README.ru.md)

## Try the SDK

Use Python 3.10+ with Tk, Pillow and NumPy on Windows. Video tools also use FFmpeg. From this folder, run the following in PowerShell.

~~~powershell
python -B tools/check_sources.py --sdk-tests
python -B SDK/gamma_mod.py init MyFirstMod
python -B SDK/gamma_mod.py check MyFirstMod
python -B SDK/gamma_mod.py pack MyFirstMod
~~~

The checks verify SHA256SUMS.txt before running synthetic SDK tests and a mod round trip. Run them before editing files. For the editor, put SDK beside Gamma in a separate test installation and run **python -B SDK/gamma_studio.py --en**. See SDK/Guide.md, SDK/Slots.md and SDK/Symbols/README.ru.md.

## Build the Windows player

Start with the **1.0.2 Developer Kit** or the **Port** folder on the main branch. Extract into a short path, such as **C:\GammaDev**. Open PowerShell in **C:\GammaDev\Port**, where you can see **BuildPlayer.ps1**. The first run downloads the pinned build sources. Use a separate working copy of GAMMA for playtesting.

You need Windows x64, Visual Studio Build Tools with **Desktop development with C++** and a Windows SDK, standalone LLVM for Windows with clang++ and lld-link, CMake 3.25+, Ninja, Git and Python 3.11+. The target CPU is x86-64-v2. Make Git, CMake, Ninja and Python available on PATH. The script locates Visual Studio and the default LLVM install. For another LLVM location set **GAMMA_LLVM_BIN** to its bin directory.

### First build

Use your own original **default.xex** from the **USA GameStop** or the **Europe** (En, Fr, De, Es, It) disc. The input must be an extracted file or the folder directly containing it. Replace the example path below.

~~~powershell
.\BuildPlayer.ps1 -Game 'D:\MyGame\default.xex' -Jobs 4
~~~

Both files are 17,055,744 bytes. The script recognises the edition by SHA-256 before downloading anything. You can compare the value yourself with Get-FileHash.

| Edition | SHA-256 of default.xex | Build folder | Player output |
|---|---|---|---|
| USA GameStop | 346a73690303f6633bfdaf9850e78793fe07cdbfb8f849b89fbee320630b11f0 | out | Candidate |
| Europe | ede8b62b5d4d0357ace2e08caf06a6bd702783d1a9b036bbf405124bd84f3351 | out-eu | Candidate-Europe |

Paths below name the USA folders. For Europe use the folders from the table.

**Where is build.ninja?** CMake creates it under **out\build** on your computer. The preparation step fetches [NativePC](https://github.com/AD010/Hulk-NativePC-Source/tree/d6c85d4a291321123245977afc91ab1a3cdcdcd8) and [Xbox360XEXRecomp](https://github.com/TGP482/Xbox360XEXRecomp/tree/f1893f38e089cff4c3e60e44d6e0c8a8f0a0066e), applies **tools/nativepc-v1.patch**, stages a copy of your input and generates 128 C++ units under **out\source\xexrecomp_port\generated\game**. Ninja builds the base objects before GAMMA compiles its own changes. The first run takes longer than subsequent builds. Keep **out**, **out-eu**, **native/out**, **Candidate** and **Candidate-Europe** private. Local build plans contain machine-specific paths.

### Rebuild and test

After editing the source, run the shorter command in the same folder.

~~~powershell
.\BuildPlayer.ps1 -Jobs 4
~~~

The two outputs below form a pair. Back up the originals and close the test copy of the game before replacing them. Keep your regular installation and saves separate.

| Build output | Destination in a separate V1 test installation |
|---|---|
| Candidate\GammaBeta4.exe | Gamma\Direct\GAMMA.exe |
| Candidate\addresses.bin | SDK\addresses.bin |

The internal EXE name is historical. Each link also produces **Candidate\Beta5.map**. The script exports the matching SDK table automatically. You still need the V1 installation's DLLs, prepared game data and UI resources. The player build does not package the installer or launcher. The public build omits the private icon and certain localised strings, so its hash differs from the release EXE.

If both editions are prepared, a rebuild uses USA. Add **-Edition Europe** to choose the other one.

### Europe edition

The published 1.0.x setup and its patches contain only the USA player, so that setup rejects a Europe disc. Build the Europe player from your own disc, then add it to the released setup. The script also builds the launcher, Gamma Studio and the SDK app from this tree. The SDK app needs the Python packages in **tools/sdk-requirements.txt**.

~~~powershell
python -m pip install -U -r tools\sdk-requirements.txt
.\BuildPlayer.ps1 -Game 'D:\MyGame\default.xex' -Jobs 4
.\BuildSetup.ps1 -Release .\Project-GAMMA-V1-Full-Setup-1.0.1.exe -Update .\Project-GAMMA-V1-Particles-1.0.2.zip
~~~

The result is **Candidate-Europe\Project-GAMMA-Setup.exe**. It recognises a USA GameStop or a Europe folder, ISO, XISO or ZIP and installs the matching player. Keep it private, because it contains code compiled from your disc. Gamma World, the USA player and the media come from the release, because their sources or game files are not in this tree.

- The game code is compiled from the Europe executable. **tools/europe_addresses.json** lists where USA code and data sit in it. The adapters read a USA view of the generated code, so their pinned hashes still check every function they change. An address without a match stops the build.
- **tools/make_disc_manifest.py** writes the file list of another disc for **Release-V1/Setup/Full**. A new edition also needs its own address table.
- Saves belong to one edition, because the game rejects the other build's saves. Setup explains this when you import one.
- The Russian text patch only fits the USA archives. A Europe installation uses the disc's English text and offers no Russian game text.
- The asset list, slots and DDS tools of the SDK app only accept the USA or Russian archives. Mod creation, checks and ZIP packing work in a Europe installation.
- The 1.0.x patches and updates replace the player with the USA one. Do not install them over a Europe installation.
- Tested on a GTX 1650 at 1080p with a Europe ISO: import, intro movies, menus, saving, reloading and the start of the first mission on DirectX 12, DirectX 11 and Vulkan. The city and later missions are untested.

### Checks and recovery

- For a stopped download or missing objects, repeat the first command. To rebuild only the base, use **.\PrepareBuild.ps1 -Game 'D:\MyGame\default.xex' -Jobs 4**. Reduce **-Jobs** to 2 on low-memory machines.
- If an existing checkout or CMake cache is rejected, make a fresh folder. Keep your edited files. A previously prepared sibling **source** and **build** pair is recognised outside a Git checkout if there is no **out** directory.
- Check the snapshot before edits. During development use **--build-inputs** to check only your own Ninja workspace. The particle test compiles the guard used by the three renderers and needs a C++ developer shell. Run **py -3 -B native/gamma_edition_test.py** after changing the Europe address handling.

~~~powershell
py -3 -B tools/check_sources.py --workspace .\out --build-inputs
. .\tools\DevEnv.ps1
& $gammaPython -B tools/test_particles.py
~~~

### Native tests

The **\*_test.py** and **\*_check.py** scripts in **native** and **native/next** and the **check_\*.py** scripts in **native/audit** compile single parts of the player and run them without starting the game. Build the player first, because they read its generated sources. Leave **GAMMA_EDITION** unset for the USA build.

~~~powershell
. .\tools\DevEnv.ps1
$env:GAMMA_EDITION='europe'
$env:GAMMA_TEST_DATA='D:\GammaTestData'
Set-Location native
& $gammaPython -B -m next.graphics_test --syntax
~~~

- Run every test as a module from **native**, for example **next.graphics_test** or **audit.check_mixer_pc**.
- **native/test_bench.py** holds the shared paths, compiler flags and temporary folders. The **test_\*.hpp** headers beside it hold the shared C++ stand-ins for the guest memory, kernel exports and device. **native/test_bench_test.py** and **native/gamma_edition_test.py** need no compiler and no game file. GitHub runs them with the snapshot and SDK checks (**.github/workflows/port-checks.yml**).
- Some tests need private game files, which are never part of the repository. They are read from **GAMMA_TEST_DATA**, or from **Port/QA** if it is unset: **StaticCity/assets/data/xenon** (the disc folder with index.ind), **Awards/Gamma-PC.gdat** (the data package of a USA installation) and **Awards/catalogue.xdbf** (the award catalogue, which the ReadAwards.exe built by **native/audit/inspect_awards.py** exports).
- **city_fix_test.py**, **doors_test.py** and **native_entries_test.py** need the USA files. **distance_test.py** needs the module xbox_dataset_slots, which is not in the repository. **hardware_tiles.py** needs the private icon native/assets/Gamma.ico. Copy it from Gamma/Assets in an installed game.

### Reproduce the 4:3 fix

Select 800×600 and enter the opening factory. Look for fire and rising smoke behind the first rubble pile. Repeat on DX12, DX11 and Vulkan. For a comparison in a separate test process only, set **GAMMA_COMPARE_SPLIT_FX** to 1. Remove it before playing normally. The old widescreen canvas experiment is unnecessary.

R15_Perry provided the reproduction and the original canvas experiment. The game draws 512×384 particles into a 4-sample target with a pitch of 520. Its 1024×768 scene uses a single-sample pitch of 1040. See **native/gamma_fx.py** for the check that connects those color and depth surfaces without changing the camera.

## Options added after 1.0.2

The published setup does not have these yet. **BuildSetup.ps1** packages the launcher, Studio and the SDK from this tree, so its setup does. Both options are on the launcher's Settings page and in the [PC] section of **Gamma\settings.ini**.

| Option | Key | What it does |
|---|---|---|
| Upscaling | Upscaler=1 | FSR 1 (EASU) enlarges a 3D scene that is smaller than the window. It has no effect at the same or a larger size. Combine it with Sharpening. |
| Skip to title screen | SkipIntro=1 | Skips the legal notice, the logo movies and the autosave notice. |

## Asset tool

**SDK/hulk_assets.py** extracts game assets and packs your edits as a normal mod. The game files are only read. It needs Python 3.10+ with Pillow and NumPy. Movies also need [ffmpeg](https://ffmpeg.org/) on PATH or **--ffmpeg**. The first path is the folder that holds **default.xex**.

~~~powershell
python SDK/hulk_assets.py extract <game> Work\hulk --type textures --match "*hulk*"
python SDK/hulk_assets.py import <game> Work\hulk "<installation>\Mods\MyMod"
python SDK/gamma_mod.py --root "<installation>" enable MyMod
~~~

The mod folder must be new, and its name becomes the mod ID. If one asset fails, nothing is written. **list** shows the assets and **verify** checks that they convert without loss.

| Asset | Extracted as | Import rules |
|---|---|---|
| Textures | PNG, upside down as in the game | Same shape, sides in multiples of 4, up to 4096. Larger than the original works. |
| Cube maps and HDR textures | DDS | Extract only. |
| Models | OBJ with positions and UVs | Same number and order of vertices. |
| Sounds in IMA format | WAV | 16-bit PCM. Longer sounds are cut to the original length. |
| Sounds in MPEG format | MP2 | Same format, not larger than the original. |
| Movies and cutscenes | MKV with every language | Save the edited video over the MKV, or beside it with the same name. The length must match. The original sound is kept. |
| Other records (**--type raw**) | BIN | Same size. |

Textures become DX10 DDS files in **game/GammaHD**. The player accepts BC1, BC2, BC3, BC7 and RGBA8 with a full mip chain, up to 32 MB a file and 512 MB over all enabled mods. RGBA8 pixels keep the byte order of the archives: blue, green, red, alpha.

Movies are scaled down to 720p unless you pass **--video-height 1080**. The player reserves a larger movie buffer when a mod needs one, and plays the original movie if the title's heap has no room. Do not share extracted game files.

The format research comes from [AD010](https://github.com/AD010/Hulk-NativePC-Source) (MIT). EASU comes from [AMD FidelityFX FSR 1](https://gpuopen.com/fidelityfx-superresolution/) (MIT).

## Contents and limits

- **native** contains build adapters and PC source. Start with next/build_pc.py, build.py and b5/. The b5/fury_motion.bin table contains the custom animation transforms. PadArt.cs draws the PlayStation glyphs using a local prompt table.
- **SDK** contains Python tools and tests. **Studio** contains the mod manager. Build it with Studio/Build.cmd.
- The source of Beta 1 to Beta 4 is in the repository tags **v0.1.0** to **v0.4.7**. This tree holds only the current version.
- The snapshot omits game archives, media, text tables, generated PPC units, local maps, decompilation annotations, keys and saves. The Windows icon is omitted. Built-in language-specific phrase and award data use empty fallbacks.
- Review third-party terms in **licenses/** and applicable upstream notices before distribution. This snapshot does not assign a new license to contributors' work.


**Release-V1/Setup** contains V1-specific installer and launcher source. A full release additionally requires the original local Beta 4 baseline manifest and package, matched player, import review, art, frontend workspaces and private runtime staging. The historical release check pins a specific build.

## Motion and controls

The F8 and F9 input sequences live in native/b5/moves.hpp. Build examples/check_moves.cpp with C++20 for the timing tests. The custom motion table in native/b5/fury_motion.bin stores 170 samples for 123 bones, using 12 little-endian float32 values per bone. The first 97 samples cover the transformation, the following 73 describe a separate recovery. The character materials are external. For the symbol importer run python SDK/Symbols/gamma_symbols.py --help.
