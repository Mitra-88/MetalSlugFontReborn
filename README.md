<div align="center">

# MetalSlugFontReborn

**A cross-platform desktop app for making Metal Slug text images.**

<p align="center">
  <a href="https://www.python.org/">
    <img alt="Python" src="https://img.shields.io/badge/Python-3.15%2B-3776AB?style=flat-square&logo=python&logoColor=FFD43B" />
  </a>
  <a href="https://doc.qt.io/qtforpython-6/">
    <img alt="PySide6" src="https://img.shields.io/badge/PySide6-6.12-41CD52?style=flat-square&logo=qt&logoColor=white" />
  </a>
  <a href="https://pillow.readthedocs.io/en/stable/">
    <img alt="Pillow" src="https://img.shields.io/badge/Pillow-13.0-8A2BE2?style=flat-square&logo=pillow&logoColor=white" />
  </a>
  <a href="https://en.wikipedia.org/wiki/Cross-platform_software">
    <img alt="Windows 11" src="https://img.shields.io/badge/Windows_11-0078D4?style=flat-square&logo=windows11&logoColor=white" />
  </a>
  <a href="https://en.wikipedia.org/wiki/Cross-platform_software">
    <img alt="Linux" src="https://img.shields.io/badge/Linux-FCC624?style=flat-square&logo=linux&logoColor=black" />
  </a>
  <a href="https://en.wikipedia.org/wiki/Cross-platform_software">
    <img alt="macOS" src="https://img.shields.io/badge/macOS-000000?style=flat-square&logo=apple&logoColor=white" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/actions/workflows/build.yml">
    <img alt="Build" src="https://img.shields.io/github/actions/workflow/status/Mitra-88/MetalSlugFontReborn/build.yml?branch=Development&label=Build&color=10B981&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn">
    <img alt="Repo Size" src="https://img.shields.io/github/repo-size/Mitra-88/MetalSlugFontReborn?color=64748B&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/graphs/contributors">
    <img alt="Contributors" src="https://img.shields.io/github/contributors/Mitra-88/MetalSlugFontReborn?color=22C55E&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/releases">
    <img alt="Latest Release" src="https://img.shields.io/github/release/Mitra-88/MetalSlugFontReborn?color=3B82F6&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/releases">
    <img alt="Downloads" src="https://img.shields.io/github/downloads/Mitra-88/MetalSlugFontReborn/total?color=F59E0B&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/LICENSE">
    <img alt="License" src="https://img.shields.io/github/license/Mitra-88/MetalSlugFontReborn?color=A855F7&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/issues">
    <img alt="Open Issues" src="https://img.shields.io/github/issues/Mitra-88/MetalSlugFontReborn?color=EF4444&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/pulls">
    <img alt="Open Pull Requests" src="https://img.shields.io/github/issues-pr/Mitra-88/MetalSlugFontReborn?color=EAB308&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn/commits">
    <img alt="Last Commit" src="https://img.shields.io/github/last-commit/Mitra-88/MetalSlugFontReborn?color=06B6D4&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn">
    <img alt="GitHub Repo Stars" src="https://img.shields.io/github/stars/Mitra-88/MetalSlugFontReborn?color=84CC16&style=flat-square" />
  </a>
  <a href="https://github.com/Mitra-88/MetalSlugFontReborn">
    <img alt="GitHub Forks" src="https://img.shields.io/github/forks/Mitra-88/MetalSlugFontReborn?color=F97316&style=flat-square" />
  </a>
</p>

> 💡 **If this helped you**, think about giving the repo a ⭐. It helps other people find it, and it makes me happy!

# Overview

MetalSlugFontReborn is a free, open-source desktop app built with PySide6 and Pillow. It renders text into an image using sprite fonts taken from the Metal Slug series, with five font styles, color variants, live preview, line breaks and adjustable PNG compression.

![MetalSlugFontRebornShowCase](Docs/Markdown/Showcase.png)

## Table of Contents

- [Features](#features)
- [System Requirements](#system-requirements)
- [Installing MetalSlugFontReborn](#installing-metalslugfontreborn)
- [Examples and Supported Characters](#examples-and-supporteds-characters)
- [How to Contribute](#how-to-contribute)
- [License](#license)
- [Credits](#credits)

## Features

- **Five font styles** - Pick from fonts 1 to 5
- **Color variants** - Blue, Orange, Gold and Yellow, depending on the font
- **Live preview** - The image updates as you type
- **Advanced editor** - Optional per-character editor: drag, scale, stretch, rotate, recolor and replace characters, with snapping, multi-select and undo/redo (see [examples](Docs/EXAMPLES.md#advanced-mode))
- **Themes** - Light, Dark and Tokyo Night
- **Cross-platform** - Runs on Windows, macOS and Linux
- **PNG compression** - Choose a level from 0 to 9 to balance save time and file size
- **Supported characters** - Built-in guide to the characters and symbols each font supports

## System Requirements

#### Operating Systems

| Operating System | Supported Versions                                 | Architecture | Tested |
|------------------|----------------------------------------------------|--------------|--------|
| Windows          | 11, 10 (1809 or higher)                            | 64-Bit       |   ✅   |
| GNU/Linux        | Debian 13, Ubuntu 22.04, Fedora 44, Arch Linux     | 64-Bit       |   ✅   |
| macOS            | 14.4 (Ventura) and higher                          | ARM64        |   ❌   |

> **macOS:** Built for Apple Silicon. I don't own a Mac to verify, but it should work.

> **Linux:** Tested on the distributions above. The app uses X11 by default and also runs on Wayland through XWayland, where the window manager draws the title bar and resize borders. There is also a [web app](https://metalslugfontrebornsolid2.mitra88dev.workers.dev/) with every feature except the editor (nothing to install), or you can [build from source](Docs/BUILD.md).

### Resource Footprint
- **RAM Usage:** ~45-150MB (varies with OS)
- **Disk Space:** ~65-130MB (varies with OS)

> If your system doesn't meet these requirements, the [web app](https://metalslugfontrebornsolid2.mitra88dev.workers.dev/) runs in a modern browser and has every feature except the advanced editor.

## Installing MetalSlugFontReborn

Pick your OS in the **[installation guide](Docs/INSTALL-SELECT.md)**. Pre-built binaries are available for Windows, Linux and macOS.

## Examples & Supported Characters

- [Generated image examples](Docs/EXAMPLES.md)
- [Supported characters by font](Docs/SUPPORTED.md)

## How to Contribute

1. **Found a bug?** → [Open an issue](https://github.com/Mitra-88/MetalSlugFontReborn/issues) with steps to reproduce it
2. **Have an idea?** → [Start a discussion or open a feature request](https://github.com/Mitra-88/MetalSlugFontReborn/issues)
3. **Want to contribute code?** → Fork the repo, make your changes, and [submit a pull request](https://github.com/Mitra-88/MetalSlugFontReborn/pulls)

Check existing issues and PRs before opening a new one so we don't get duplicates.

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE).

## Credits

Thanks to everyone who helped with this project:

- [SNK Corporation](https://www.snk-corp.co.jp): some in-game assets.
- [AmbitiousFlowDev](https://github.com/AmbitiousFlowDev): helped with the desktop app and web app.
- [Division 六](https://6th-divisions-den.com): inspired me to start the project and provided assets for fonts 1 to 4.
- [GussPrint](https://www.spriters-resource.com/submitter/Gussprint): provided assets for font 5.
- [BinRich](https://discord.com/users/477459550904254464): provided diacritic marks.

### Tools & Technologies

- [PySide6](https://doc.qt.io/qtforpython-6/): GUI.
- [Pillow](https://pillow.readthedocs.io/en/stable/): image processing.
- [PyInstaller](https://pyinstaller.org/en/stable): packaging the app.
- [Ruff](https://docs.astral.sh/ruff/): linting and formatting.
- [SkyblockerMod](https://github.com/SkyblockerMod/Skyblocker): issue template.
- [Aseprite](https://github.com/aseprite/aseprite): reference for the rotation algorithm and the editor's design.

## Disclaimer

I do not own any of the Metal Slug assets, and this project is not affiliated with or endorsed by SNK. It is a fan project made for other fans who need Metal Slug text like I did. All rights to the original characters, fonts and assets belong to SNK.

_Made with ❤️ by Mitra-88_
