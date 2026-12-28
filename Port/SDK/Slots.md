# GAMMA Slots · Beta 4 SDK experiment

This optional Python 3.10+ tool packages changes to fixed-size MODELS, TEXTURES and DATASETS records. Copy both Python files into the installed SDK alongside gamma_mod.py, gamma_dds.py and gamma_world.py. These dependencies ship with the optional Beta 4 SDK. Run from that directory with a clean matching game data folder and fresh output paths.

~~~powershell
python -B -m unittest -v test_gamma_slots
$x = (Resolve-Path ..\RU_Game\data\xenon).Path
python -B gamma_slots.py make --xenon $x --mod ..\Mods\MySkin --out MySkin.gslots
python -B gamma_slots.py inspect --xenon $x MySkin.gslots
python -B gamma_slots.py build --xenon $x MySkin.gslots --out MySkinTest
~~~

Pass multiple packages to inspect or build to combine distinct records. Identical edits are deduplicated. Different results for one record stop the build. A compressed dataset counts as one record. The tool does not update embedded copies or detect semantic dependencies. Export a tested full mod. Unsupported files or edits outside indexed slots stop export.

Use trusted inputs. Base and output hashes check integrity only. The CLI writes a new standard mod folder containing full archives and does not change load order. Close the game before building into Mods, disable the original mods and enable the combined folder in Studio. Keep local packages out of source control. See [Russian documentation](Slots.ru.md) for format details and measurements.
