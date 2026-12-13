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

## Updating

The default channel is `GenryTheFox0/Project-Gamma`. The local override `Gamma/releases.txt` accepts a single owner/repository name. The launcher reads the numeric tag from update-channel.txt on main. If that request fails it checks the public release list, including published pre-releases. Update this pointer after publishing and verifying the assets. A version must have a numeric tag such as `v0.2.0`, be strictly newer, and provide both `Project-Gamma-Setup.exe` and `Project-Gamma-Setup.exe.sig`. The ZIP for manual installation is optional. Do not rename the two updater assets.

The detached signature covers the project identifier, numeric version and SHA-256 digest. The launcher pins the public verification key. Changing the repository alone does not grant signing authority. No API token is needed. The update signature is distinct from Windows Authenticode.

Maintainers use `-Sign` in the Windows profile that owns the matching private signing key. Keep private keys out of the repository. Forks must choose their own channel and public key before distributing a first build. Do not assume installations with an existing trusted key will accept another key.

## Limits

Disc verification is exact. The installer does not convert other game revisions. The SDK still handles PM4, interrupts, depth and incompatible resolves. Some effects use lower-resolution stages. The in-game text is not translated by this installer. The initial QA coverage is the opening sequence and first factory area.
