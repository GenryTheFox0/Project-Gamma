# Gamma Studio in English and Russian

This is a stand-alone update for the Beta 4 mod manager. It keeps the old Studio in place. The game, installer, saves, mods and selected game language stay as they are.

1. Download the [project source ZIP](https://github.com/GenryTheFox0/Project-Gamma/archive/refs/heads/main.zip) and extract the entire folder.
2. Open **Port/Studio** and double-click **Build.cmd**. This uses the .NET Framework compiler on Windows x64. No Visual Studio installation or game disc is needed to build the manager.
3. Copy **Gamma Studio Community.exe** next to **Project GAMMA.exe** in your installation. Open the new file directly. The original launcher still opens the old Studio.
4. Click **English** beside the search box if necessary. To switch back, click **Русский**. Studio remembers the choice for your Windows account.

For your first mod, install the optional Beta 4 SDK and Python 3.10 or later. Open **SDK guide** for the English instructions. **Create mod** makes a template. Choose a new folder name in Mods, add your own assets, then use **Refresh**, **Check files** and **Enable**. The highest entry in the list wins when two mods replace the same file. **Pack ZIP** exports a mod. You can enable, disable and reorder unpacked mods without Python.

| Key | Action |
| --- | --- |
| Tab, then Enter or Space | Move to a control and use it |
| Up, Down, Page Up, Page Down, Home and End | Select another mod |
| Space with no control in focus | Enable or disable the selected mod |
| Ctrl+F, F5 and Esc | Search, refresh and clear the search |

The **World editor** button opens a separate application. The language switch applies to Studio. Record-level conflict checks in [GAMMA Slots](../SDK/Slots.md) run separately from the file conflicts shown here.

## По-русски

Распакуй весь [архив проекта](https://github.com/GenryTheFox0/Project-Gamma/archive/refs/heads/main.zip). В папке **Port/Studio** запусти **Build.cmd**. Скопируй **Gamma Studio Community.exe** к **Project GAMMA.exe** и открывай новый файл напрямую. Для переключения языка нажми **Русский** или **English** рядом с поиском. Старая версия остаётся на месте. Для операций с ZIP нужны SDK из установщика Beta 4 и Python 3.10 или новее.
