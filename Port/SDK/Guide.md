# GAMMA Mod SDK · Community Test 1

Open the Mods page in Project GAMMA and choose **Create a mod / SDK**. The SDK button beside the search box in Gamma Studio opens the same tools. You can also launch **SDK/Gamma SDK.exe** directly. The Windows build includes Python, NumPy and Pillow. No command line or separate Python setup is required for the editor.

## A first mod you can see

1. On Project, choose a unique ID using letters A–Z, digits, hyphens and underscores. Enter your title, author and version. Keep **Include a sample loading screen** enabled. Click **New project**.
2. Open **Loading PNG** to bring in your own art. The tool fits it to 1360 × 752. **Title PNG** fits the logo inside a 1280 × 720 black canvas. Use **Thumbnail** for the separate Studio preview.
3. Choose **Validate** and **Build ZIP**. Your source is under ModProjects. Packages contains the ZIP, with mod.json at its root.
4. Choose **Build and conflicts → Install ZIP**. Select the ZIP. It is installed and enabled. Start the game and enter Story to see the loading screen. Close the game before changing mods.
5. For quick iterations, **Install test** makes a new Test_ folder and activates it. Disable old tests in Studio when you are done. The highest active entry wins file conflicts. A previously installed mod is never replaced by the ZIP installer.

## Game assets

Choose USA for English/French game data or RU for Russian. Select Textures, Models or Audio, then **Scan archives**. Search by name or hexadecimal ID. Select a row and click **Export**. After editing a file, select the same row and use **Replace in project**. Make a separate project for each edition. The game data is read-only to the editor.

- **PNG / DDS** · Flat non-streamed BC1, BC2 and BC3 textures, original dimensions and aspect. Direct replacement uses game/GammaDDS and reads the original fingerprint. The export can include textures that the direct importer does not support. Keep the original stored orientation. Use DDS for author-controlled mipmaps.
- **OBJ** · Positions and UVs only. Preserve vertex order and count. The original skeleton and rig remain in the model record. An edited project gets a full copy of MODELS.ARC. The browser also lists records without editable meshes.
- **WAV** · Short IMA effects, 16-bit PCM WAV. Longer replacements are cut to the original duration. A complete copy of the containing archive goes into your project.
- **World** · Open Gamma World when installed, save placements to a mod, then open a copy of that mod in the SDK. Sync world edits writes a new project with embedded DATASETS positions updated.
- **Record packages** · Export .gslots from a project containing only supported fixed-size ARC records, mod.json and an optional thumbnail. Inspect multiple files together to see identical edits and conflicts. Combine writes a separate full mod. See Slots.md.
- **DDS tools** · Build DDS patch uses DDS filenames that match the original internal texture names. Use direct DDS builds a small mod. Rebuild ARC makes a full replacement instead.

The **Functions** page reads functions.tsv and missing_values.tsv from a local December 28-style metadata ZIP. It does not execute archive code. A check mark means an address exists in this build's link map. The x64 RVA is relative to the base of this specific test player. Review marks known call-value problems. Address presence alone does not establish a function match between disc editions.

Keep Mods, ModProjects, Exports and Packages separate. Keep full game archives local. The experimental Beta 1 asset script in the public source tree targets another loader. This editor writes Beta 4-compatible mod layouts.
