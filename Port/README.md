# Project GAMMA · Windows 1.0.2 source

Windows port source, build adapters and Mod SDK for 1.0.2. Internal filenames retain some older version numbers. For modding, start with the examples below.

[Build the Windows player](#build-the-windows-player) · [Русский](README.ru.md)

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

Start with the **1.0.2 Developer Kit** or the **Port** folder on the main branch. Extract into a short path without spaces, such as **C:\GammaDev**. Open PowerShell in **C:\GammaDev\Port**, where you can see **BuildPlayer.ps1**. The first run downloads the pinned build sources. Use a separate working copy of GAMMA for playtesting.

You need Windows x64, Visual Studio Build Tools with **Desktop development with C++** and a Windows SDK, standalone LLVM for Windows with clang++ and lld-link, CMake 3.25+, Ninja, Git and Python 3.11+. The target CPU is x86-64-v2. Make Git, CMake, Ninja and Python available on PATH. The script locates Visual Studio and the default LLVM install. For another LLVM location set **GAMMA_LLVM_BIN** to its bin directory.

### First build

Use your own original **USA GameStop default.xex**. The input must be an extracted file or the folder directly containing it. Replace the example path below.

~~~powershell
.\BuildPlayer.ps1 -Game 'D:\MyGame\default.xex' -Jobs 4
~~~

The supported file is 17,055,744 bytes. You can compare its SHA-256 with **346a73690303f6633bfdaf9850e78793fe07cdbfb8f849b89fbee320630b11f0** using Get-FileHash. The script checks this before downloading anything.

**Where is build.ninja?** CMake creates it under **out\build** on your computer. The preparation step fetches [NativePC](https://github.com/AD010/Hulk-NativePC-Source/tree/d6c85d4a291321123245977afc91ab1a3cdcdcd8) and [Xbox360XEXRecomp](https://github.com/TGP482/Xbox360XEXRecomp/tree/f1893f38e089cff4c3e60e44d6e0c8a8f0a0066e), applies **tools/nativepc-v1.patch**, stages a copy of your input and generates 128 C++ units under **out\source\xexrecomp_port\generated\game**. Ninja builds the base objects before GAMMA compiles its own changes. The first run takes longer than subsequent builds. Keep **out**, **native/out** and **Candidate** private. Local build plans contain machine-specific paths.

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

### Checks and recovery

- For a stopped download or missing objects, repeat the first command. To rebuild only the base, use **.\PrepareBuild.ps1 -Game 'D:\MyGame\default.xex' -Jobs 4**. Reduce **-Jobs** to 2 on low-memory machines.
- If an existing checkout or CMake cache is rejected, make a fresh folder. Keep your edited files. A previously prepared sibling **source** and **build** pair is recognised outside a Git checkout if there is no **out** directory.
- Check the snapshot before edits. During development use **--build-inputs** to check only your own Ninja workspace. The particle test compiles the guard used by the three renderers and needs a C++ developer shell.

~~~powershell
py -3 -B tools/check_sources.py --workspace .\out --build-inputs
. .\tools\DevEnv.ps1
& $gammaPython -B tools/test_particles.py
~~~

### Reproduce the 4:3 fix

Select 800×600 and enter the opening factory. Look for fire and rising smoke behind the first rubble pile. Repeat on DX12, DX11 and Vulkan. For a comparison in a separate test process only, set **GAMMA_COMPARE_SPLIT_FX** to 1. Remove it before playing normally. The old widescreen canvas experiment is unnecessary.

R15_Perry provided the reproduction and the original canvas experiment. The game draws 512×384 particles into a 4-sample target with a pitch of 520. Its 1024×768 scene uses a single-sample pitch of 1040. See **native/gamma_fx.py** for the check that connects those color and depth surfaces without changing the camera.

## Contents and limits

- **native** contains build adapters and PC source. Start with next/build_pc.py, build.py and b5/. The b5/fury_motion.bin table contains the custom animation transforms. PadArt.cs draws the PlayStation glyphs using a local prompt table.
- **SDK** contains Python tools and tests. **Studio**, **Launcher** and **Setup** contain community frontend sources. Their original scripts require local artwork, fonts, installer inputs and earlier directory layouts.
- **Legacy** preserves earlier public frontend code, patches and tools as references. Use the procedure above for the current host.
- The snapshot omits game archives, media, text tables, generated PPC units, local maps, decompilation annotations, keys and saves. The Windows icon is omitted. Built-in language-specific phrase and award data use empty fallbacks.
- Review third-party terms in **licenses/** and applicable upstream notices before distribution. This snapshot does not assign a new license to contributors' work.


**Release-V1/Setup** contains V1-specific installer and launcher source. Packaging additionally requires the original local Beta 4 baseline manifest and package, matched player, import review, art, frontend workspaces and private runtime staging. The historical release check pins a specific build.

## Motion and controls

The F8 and F9 input sequences live in native/b5/moves.hpp. Build examples/check_moves.cpp with C++20 for the timing tests. The custom motion table in native/b5/fury_motion.bin stores 170 samples for 123 bones, using 12 little-endian float32 values per bone. The first 97 samples cover the transformation, the following 73 describe a separate recovery. The character materials are external. For the symbol importer run python SDK/Symbols/gamma_symbols.py --help.
