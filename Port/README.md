# Project GAMMA · Windows 1.0 source

Windows port source, build adapters and Mod SDK for 1.0. Internal filenames retain some older version numbers. For modding, start with the examples below.

## Try the SDK

Use Python 3.10+ with Tk, Pillow and NumPy on Windows. Video tools also use FFmpeg. From this folder, run the following in PowerShell.

~~~powershell
python -B tools/check_sources.py --sdk-tests
python -B SDK/gamma_mod.py init MyFirstMod
python -B SDK/gamma_mod.py check MyFirstMod
python -B SDK/gamma_mod.py pack MyFirstMod
~~~

The checks verify SHA256SUMS.txt before running synthetic SDK tests and a mod round trip. Run them before editing files. For the editor, put SDK beside Gamma in a separate test installation and run **python -B SDK/gamma_studio.py --en**. See SDK/Guide.md, SDK/Slots.md and SDK/Symbols/README.ru.md.

## Build the PC host

The build applies GAMMA changes to a prepared Windows native build. It requires your own compatible USA game and locally generated translation units with their corresponding Ninja objects. This archive alone cannot build a playable installation.

~~~text
workspace/
  source/xexrecomp_port/       NativePC checkout and generated/game/
  build/                       Release Ninja tree with _deps and object files
  Project-GAMMA-V1-Source/     this directory
~~~

Reference revisions from the development workspace

- AD010/Hulk-NativePC-Source at d6c85d4a291321123245977afc91ab1a3cdcdcd8
- TGP482/Xbox360XEXRecomp at f1893f38e089cff4c3e60e44d6e0c8a8f0a0066e under build/_deps/hulk_xex_sdk-src
- GenryTheFox0/Project-Gamma local integration snapshot ce6f943eaf47b55b70f18749260e41fbd7347914 for Legacy and notices

Follow NativePC's preparation instructions for your own files. The expected tree uses CMake Release, Ninja, clang++.exe, 128 generated game units and the HulkXexNative.exe link target. Keep the matching SDL3, FFmpeg and other dependencies from that build. Use short paths without spaces. Check the VS 18 Build Tools, MSVC x64, Windows SDK 10.0.22621.0 with rc.exe and LLVM paths in BuildPlayer.ps1.

~~~powershell
python -B tools/check_sources.py --workspace ..
$env:GAMMA_SDK_MAP='1'
.\BuildPlayer.ps1
python -B tools/build_addresses.py Candidate/Beta5.map
~~~

The internal output is **Candidate/GammaBeta4.exe**. Export addresses again with **--replace** after relinking. Keep that map paired with the exact executable. Test in a separate installation with its own saves, matching DLLs, prepared local game data and UI assets. The preflight checks inputs and Ninja jobs. A full rebuild on an independent machine remains unverified.

## Contents and limits

- **native** contains build adapters and PC source. Start with next/build_pc.py, build.py and b5/. The b5/fury_motion.bin table contains the custom animation transforms. PadArt.cs draws the PlayStation glyphs using a local prompt table.
- **SDK** contains Python tools and tests. **Studio**, **Launcher** and **Setup** contain community frontend sources. Their original scripts require local artwork, fonts, installer inputs and earlier directory layouts.
- **Legacy** preserves earlier public frontend code, patches and tools as references. Use the procedure above for the current host.
- The snapshot omits game archives, media, text tables, generated PPC units, local maps, decompilation annotations, keys and saves. The Windows icon is omitted. Built-in language-specific phrase and award data use empty fallbacks.
- Review third-party terms in **licenses/** and applicable upstream notices before distribution. This snapshot does not assign a new license to contributors' work.


**Release-V1/Setup** contains V1-specific installer and launcher source. Packaging additionally requires the original local Beta 4 baseline manifest and package, matched player, import review, art, frontend workspaces and private runtime staging. The historical release check pins a specific build.

## Motion and controls

The F8 and F9 input sequences live in native/b5/moves.hpp. Build examples/check_moves.cpp with C++20 for the timing tests. The custom motion table in native/b5/fury_motion.bin stores 170 samples for 123 bones, using 12 little-endian float32 values per bone. The first 97 samples cover the transformation, the following 73 describe a separate recovery. The character materials are external. For the symbol importer run python SDK/Symbols/gamma_symbols.py --help.
