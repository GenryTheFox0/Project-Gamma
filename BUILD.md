# Project Gamma · Beta 1 build notes

This is the Windows frontend, offline importer, updater and renderer patch for an existing local recompilation. It does not contain a game executable, original archives, a disc image or generated PowerPC sources. The runtime patch targets the exact ReXGlue revision listed below.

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

Tested on a GTX 1650 with a Europe ISO: import, intro videos, menus, saving and the start of the first mission. On that card the 720p scene held 30 FPS and the default Quad HD scene ran at 12 to 15 FPS. Later missions are untested. The log reports a missing `_a35_21.bin`, which the Europe disc does not contain. The updater looks for a Europe asset, so it does not offer the USA setup to a Europe installation.

To describe another disc, run `python scripts/make_disc_manifest.py <image.iso> <output.manifest>`. A new manifest also needs native code compiled from that disc's executable.

## Updating

The default channel is `GenryTheFox0/Project-Gamma`. The local override `Gamma/releases.txt` accepts a single owner/repository name. The launcher reads the numeric tag from update-channel.txt on main. If that request fails it checks the public release list, including published pre-releases. Update this pointer after publishing and verifying the assets. A version must have a numeric tag such as `v0.2.0`, be strictly newer, and provide both `Project-Gamma-Setup.exe` and `Project-Gamma-Setup.exe.sig`. The ZIP for manual installation is optional. Do not rename the two updater assets.

The detached signature covers the project identifier, numeric version and SHA-256 digest. The launcher pins the public verification key. Changing the repository alone does not grant signing authority. No API token is needed. The update signature is distinct from Windows Authenticode.

Maintainers use `-Sign` in the Windows profile that owns the matching private signing key. Keep private keys out of the repository. Forks must choose their own channel and public key before distributing a first build. Do not assume installations with an existing trusted key will accept another key.

## Limits

Disc verification is exact. The installer does not convert other game revisions. The SDK still handles PM4, interrupts, depth and incompatible resolves. Some effects use lower-resolution stages. The in-game text is not translated by this installer. The initial QA coverage is the opening sequence and first factory area.

### Credits for the Europe edition

- [Gamma Reborn](https://github.com/lilsy372/The-Incredible-Hulk-Gamma-Reborn) by lilsy372 (MIT): the Media 2 build preset, manifest and branch target list for the Europe executable.
- [The Incredible Hulk Recompiled](https://github.com/TekRantGaming/incredible-hulk-recompiled) by TekRantGaming (MIT): the project Gamma Reborn is forked from, and `tools/find_missing_funcs.py`, which made `patches/indirect_funcs_media2.toml`.
- [ReXGlue SDK](https://github.com/rexglue/rexglue-sdk) 0.10.0 and the [Xenia](https://github.com/xenia-project/xenia) technology it uses: code generation and runtime.

Licence texts are in [licenses](licenses/).
