# Project GAMMA · Data mod SDK

[Русский](README.ru.md) · Python 3.10 or later. The single file `gamma_mod.py` runs with the standard library.

[First mod in the editor](Guide.md) · [GAMMA Slots](Slots.md) · [Asset tool](https://github.com/GenryTheFox0/Project-Gamma/blob/main/Port/README.md#asset-tool) · [Symbol lookup](https://github.com/GenryTheFox0/Project-Gamma/blob/main/V1.md#looking-up-a-function)

## Build your first mod

Close the game. Open PowerShell in a writable copy of the SDK folder. Set `$game` to the directory containing `Gamma\Direct\GAMMA.exe`.

```powershell
$game = "D:\GammaBeta2"
python gamma_mod.py init MyFirstMod
python gamma_mod.py check MyFirstMod
python gamma_mod.py pack MyFirstMod
python gamma_mod.py check MyFirstMod.zip
python gamma_mod.py install MyFirstMod.zip --root "$game" --enable
python gamma_mod.py list --root "$game"
```

The generated template contains a manifest, an empty `ui` folder and a synthetic file at `game/data/xenon/gamma-sdk-sample.txt`. This tests installation without including any game content. The sample text file produces no visible change by itself.

For a visible test, add your own **1280 × 720** PNG as `MyFirstMod/ui/Title.png` after the `init` step. Remove the sample TXT from your template before packaging. Build and install the ZIP, then start GAMMA to see your title screen.

## Package layout

Launch `Gamma Studio.exe` next to the `Mods` directory. Toggle mods, change priorities and review conflicts without Python. Installing, creating, checking and packing use Python 3.10+ and the adjacent `SDK` directory. The highest priority mod appears first.

Add optional fields `"author": "GenryTheFox"` and `"category": "skin"` to `mod.json`. Place a `preview.png` of up to 4096 × 4096 pixels next to the manifest for a Studio-only thumbnail. Use `skin` for character archives, `ui` for interface replacements, `audio` for sounds and `textures` for material packs. Studio can infer categories from file names. Mods for the original PC release require adaptation.

Place `mod.json` in the ZIP root and supply at least one asset under `game` or `ui`. Avoid enclosing the files in an extra project directory.

```text
mod.json
game/data/xenon/gamma-sdk-sample.txt
ui/Title.png
ui/Loading.png
```

```json
{
  "schema": 1,
  "id": "MyFirstMod",
  "name": "My first mod",
  "version": "1.0.0"
}
```

* `id` names the installed folder. Use 1–48 characters from `A–Z a–z 0–9 _ -`. Windows device names are reserved. Supply the mod name and version as strings.
* Mirror the game's relative file paths under `game/`. Each matching file replaces the entire file on read. Entries within separate ARC archives are never merged.
* `ui/Title.png` requires exactly **1280 × 720**. Use a black background. The title renderer converts brightness to coverage and leaves out the bottom 12 rows.
* `ui/Loading.png` requires exactly **1360 × 752**. It replaces the loading illustration. The SDK checks PNG dimensions, chunk layout and checksums. Windows decodes the final image at runtime.
* Accepted data extensions are `.arc .ind .bin .usm .dat .txt .json .csv .tsv .xml .ini .cfg .dds .png .tga .wav .ogg .flac .mp3`. The game only uses paths and formats it knows. Executables, scripts, saves and protected settings are excluded.

## Manage installations

```powershell
python gamma_mod.py disable MyFirstMod --root "$game"
python gamma_mod.py enable MyFirstMod --root "$game"
python gamma_mod.py list --root "$game"
```

Omit `--enable` to install a mod in the disabled state. Disabling preserves its files. Re-enabling a mod moves it to the end of `Mods/enabled.txt` for highest priority. Restart the game after changing the load order.

```text
# Low priority
MyFirstMod
OtherMod  # Loads last
```

When enabled mods supply the same file, `list` displays all owners and the `winner`. If a file conflicts with a directory, the runtime skips the incompatible replacement. Disable one of the conflicting mods. The UTF-8 list has a 65,536-byte limit. Manually installed folders such as `Mods/MyFirstMod` can omit the manifest.

Existing ZIP files and installed mods are preserved. To test a revision side by side, give it a new `id`, select a free path with `pack MyFirstMod -o NewBuild.zip`, and disable the old version. The original game data stays in place.

## Validation and limits

Use unencrypted ZIP Store or Deflate, with forward slashes. Limits are 8,192 entries, 8 GiB uncompressed total, 2 GiB per data file, 64 MiB per UI PNG and 64 KiB for the manifest. Absolute paths, parent traversal, links, reparse points, ambiguous Windows names and case-insensitive duplicates are rejected. The SDK stages files before publishing the installed folder. Package validation cannot establish compatibility with a specific game revision.

Run `python -B -m unittest discover -p "test_*.py"` for offline tests against synthetic data in a temporary folder. Exit codes are 0 for success, 1 for validation or I/O errors, and 2 for invalid command syntax.

## Run the editor from source

Use a separate copy of the game. Install Python 3.10 or later with Tk, Pillow 11.3 and NumPy. Copy this folder beside `Gamma` as `SDK`, then run the following in the game root. Use `--ru` for Russian.

```powershell
python -B SDK/gamma_studio.py --en
```

Without a matching `addresses.bin` the function browser leaves the x64 column blank. Source projects go to `ModProjects` and exported files to `Packages`. Only explicitly installed builds enter `Mods`.

The asset editor uses format readers by parthmital. Thanks to AD010 for archive research, zenit2893-cmyk for GAMMA Slots and dcmpbass for the optional name table format.
