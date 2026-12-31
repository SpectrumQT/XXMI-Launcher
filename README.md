<h1 align="center">XXMI Launcher</h1>

<h4 align="center">Launcher tool for XXMI</h4>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#installation">Installation</a> •
  <a href="#mod-manager">Mod Manager</a> •
  <a href="#included-model-importers">Model Importers</a> •
  <a href="#support-this-project">Support This Project</a> •
  <a href="#license">License</a>
</p>

## Disclaimers

- **Paranoia Warning** — Some picky AVs may trigger [false positives](https://learn.microsoft.com/en-us/defender-endpoint/defender-endpoint-false-positives-negatives) for XXMI **.exe** or **.dll** files. Project has no funds to [satisfy](https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/code-signing-for-smart-app-control) Microsoft's [endless greed](https://www.reddit.com/r/electronjs/comments/17sizjf/a_guide_to_code_signing_certificates_for_the/), so it's up to you to use them as is, build yourself or go by.

## Features

- **One Ring** — Allows to launch and manage all supported Model Importers in unified and convenient way
- **Plug-and-Play** — Configures any supported game and installs its XXMI instance automatically
- **Custom Launch** — Can be configured to start game in almost every possible way via Advanced Settings
- **Automatic Updates** — Always keeps XXMI instances and itself up-to date
- **Safe to Use** — Verifies authenticity of XXMI libraries and own downloads
- **Character Mod Manager (ZZMI)** — Groups mods by character, enforces one enabled mod per character, and syncs load state to `d3dx.ini` without manual folder edits

![xxmi-launcher](https://github.com/SpectrumQT/XXMI-Launcher/blob/main/public-media/XXMI%20Launcher.jpg)

## Installation

> **Wuthering Waves Warning:** **Google Play Games** version is **not** supported currently.

### **Native Windows APP** (for **Windows** only)
  1. Download the [latest release](https://github.com/SpectrumQT/XXMI-Launcher/releases/latest) of **XXMI-Launcher-Installer-Online-vX.X.X.msi**
  2. Run **XXMI-Launcher-Installer-Online-vX.X.X.msi** with Double-Click.
  3. Click **[Quick Installation]** to install **XXMI Launcher** to the default location (`%AppData%\XXMI Launcher`) or use **[Custom Installation]** to set another folder.
  4. On the game selection page of **XXMI Launcher Window** click desired **Game Tile** to add **Model Importer Icon** to the top-left corner.
  5. Click **Model Importer Icon** to open Model Importer page and press **[Install]** button to download and install selected Model Importer.

### **Portable** (for **Windows** and **Linux** via **WINE 9.22+**)
  1. Download and install [the latest Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe).
  2. Download the [latest release](https://github.com/SpectrumQT/XXMI-Launcher/releases/latest) of **XXMI-Launcher-Portable-vX.X.X.zip**.
  3. Extract the archive to desired location (avoid Program Files folders!).
  4. Create shortcut for `Resources\Bin\XXMI Launcher.exe` for convenience and run it.
  5. On the game selection page of **XXMI Launcher Window** click desired **Game Tile** to add **Model Importer Icon** to the top-left corner.
  6. Click **Model Importer Icon** to open Model Importer page and press **[Install]** button to download and install selected Model Importer.

## Mod Manager

Mod Manager is currently supported for **ZZMI** only.

- Open it from the **Mod Manager** button in the launcher toolbar, or press `F5` / `Ctrl+Alt+M` to bring up the launcher panel while in-game.
- Mods under `ZZMI/Mods` are grouped by character. Enabling a mod automatically disables other mods for the same character.
- Use the search box, collapsible character groups, **Change** per mod, and **Disable All** to manage large mod collections.
- Press **Save** to persist the selection to `Resources/Mod Config/ZZMI.json` and update `ZZMI/d3dx.ini` exclusion rules. Manual renaming is only used as a fallback for problematic mod names.
- In-game, switch away from the affected character and press `F10` to reload mods.
- When Auto Close is enabled, the launcher minimizes to the taskbar after game launch so hotkeys remain available. If `F5` is already registered by another application, it is skipped automatically; `Ctrl+Alt+M` is used as an alternative.

## Included Model Importers

- [EFMI - Endfield Model Importer GitHub](https://github.com/SpectrumQT/EFMI-Package)
- [WWMI - Wuthering Waves Model Importer GitHub](https://github.com/SpectrumQT/WWMI-Package)
- [ZZMI - Zenless Zone Zero Model Importer GitHub](https://github.com/leotorrez/ZZMI-Package)
- [SRMI - Star Rail Model Importer GitHub](https://github.com/SpectrumQT/SRMI-TEST) ([old repo](https://github.com/SilentNightSound/SR-Model-Importer))
- [GIMI - Genshin Impact Model Importer GitHub](https://github.com/SilentNightSound/GIMI-Package) ([old repo](https://github.com/SilentNightSound/GI-Model-Importer))
- [HIMI - Honkai Impact Model Importer GitHub](https://github.com/leotorrez/HIMI-Package) ([old repo](https://github.com/SilentNightSound/HI-Model-Importer))
  
## Support This Project

**XXMI Project** is result of collaboration. Please consider to support respective developers:

### XXMI Launcher:
- **Creator & Maintainer**: [SpectrumQT](https://github.com/SpectrumQT) ([Patreon](https://patreon.com/SpectrumQT))
### ZZMI: 
- **Creator**: [LeoTorrez](https://github.com/leotorrez) ([Ko-Fi](https://ko-fi.com/leotorrez)), [Scyll](https://gamebanana.com/members/2644630) ([Ripe](https://gamebanana.com/members/2644630)), [SilentNightSound](https://github.com/SilentNightSound) ([Ko-Fi](https://ko-fi.com/silentnightsound))
- **Maintainers**: [SinsOfSeven](https://github.com/SinsOfSeven) ([Ko-Fi](https://ko-fi.com/sinsofseven)), [LeoTorrez](https://github.com/leotorrez) ([Ko-Fi](https://ko-fi.com/leotorrez)), [Gustav0](https://github.com/Seris0) ([Ko-Fi](https://ko-fi.com/gustav0_)), [Scyll](https://gamebanana.com/members/2644630) ([Ripe](https://gamebanana.com/members/2644630)), [Satan1c](https://gamebanana.com/members/2789093) ([Patreon](https://patreon.com/Satan1cL))
### SRMI:
- **Creator**: [SilentNightSound](https://github.com/SilentNightSound) ([Ko-Fi](https://ko-fi.com/silentnightsound))
- **Maintainers**: [SinsOfSeven](https://github.com/SinsOfSeven) ([Ko-Fi](https://ko-fi.com/sinsofseven)), [LeoTorrez](https://github.com/leotorrez) ([Ko-Fi](https://ko-fi.com/leotorrez)), [Scyll](https://gamebanana.com/members/2644630) ([Ripe](https://gamebanana.com/members/2644630)), [Gustav0](https://github.com/Seris0) ([Ko-Fi](https://ko-fi.com/gustav0_))
### GIMI:
- **Creator**: [SilentNightSound](https://github.com/SilentNightSound) ([Ko-Fi](https://ko-fi.com/silentnightsound))
- **Maintainers**: [LeoTorrez](https://github.com/leotorrez) ([Ko-Fi](https://ko-fi.com/leotorrez)), [SinsOfSeven](https://github.com/SinsOfSeven) ([Ko-Fi](https://ko-fi.com/sinsofseven)), [Gustav0](https://github.com/Seris0) ([Ko-Fi](https://ko-fi.com/gustav0_)), [Nurarihyon](https://github.com/NurarihyonMaou) ([Ko-Fi](https://ko-fi.com/nurarihyonmaou))
### HIMI:
- **Creator**: [SilentNightSound](https://github.com/SilentNightSound) ([Ko-Fi](https://ko-fi.com/silentnightsound))
- **Maintainers**: [LeoTorrez](https://github.com/leotorrez) ([Ko-Fi](https://ko-fi.com/leotorrez)), [SinsOfSeven](https://github.com/SinsOfSeven) ([Ko-Fi](https://ko-fi.com/sinsofseven))
### WWMI:
- **Creator & Maintainer**: [SpectrumQT](https://github.com/SpectrumQT) ([Patreon](https://patreon.com/SpectrumQT))
### EFMI:
- **Creator & Maintainer**: [SpectrumQT](https://github.com/SpectrumQT) ([Patreon](https://patreon.com/SpectrumQT))

## License

XXMI Launcher is licensed under the [GPLv3 License](https://github.com/SpectrumQT/WWMI-Launcher/blob/main/LICENSE).
