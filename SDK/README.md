# GAMMA Mod SDK

[First mod](Guide.md) · [Первый мод](Guide.ru.md) · [GAMMA Slots](Slots.md)

The **Community Test** update for an installed Beta 4 v0.4.7 includes a Windows x64 editor and its runtime. Open **Mods → Create a mod / SDK** in the updated launcher or click **SDK** in Studio. The original Beta 4 download still has the earlier command-line kit.

## Run the editor from source

Use a separate copy of the game. Install Python 3.10 or later with Tk, Pillow 11.3 and NumPy. Copy the files in this directory into its SDK folder and scripts/hulk_assets.py into a sibling scripts folder, keeping the tree intact. Run the following in the game root.

~~~powershell
python -B SDK/gamma_studio.py --en
~~~

Use --ru for Russian. The optional x64 address table is specific to the Community Test executable. Without addresses.bin the function browser can still read a locally supplied table but leaves the x64 column blank. No decompilation archive is bundled.

From this repository root the offline checks use synthetic data.

~~~powershell
python -B -m unittest discover -s SDK -p "test_gamma*.py"
python -B -m unittest discover -s scripts -p "test_hulk_import.py"
~~~

The asset editor uses parthmital’s format readers with separate Beta 4 writers. Thanks to AD010 for archive research, zenit2893-cmyk for GAMMA Slots and dcmpbass for the optional name table format. The folder for source projects is ModProjects. Packages is for exported ZIP, DDS and slot files. Only explicitly installed builds enter Mods.
