# Linux

1. Download the latest release from [MetalSlugFontReborn](https://github.com/Mitra-88/MetalSlugFontReborn/releases/latest).

   ![Download MetalSlugFontReborn](Markdown/Docs/Download.png)

2. Extract `MetalSlugFontReborn-v3.x.x-Linux-x64.zip`, open the `MetalSlugFontReborn` folder, and run `MetalSlugFontReborn`.

3. Pick a font and color. You can [preview the fonts](EXAMPLES.md) here.

   ![MetalSlugFontReborn](Markdown/Docs/Linux/MetalSlugFontReborn-Qt.png)

4. Type your text and click `Generate Image`. The PNG is saved to your Desktop by default; use `Change…` in the main window to pick another folder.

**Requirements:** a standard X11 stack (`libX11`, `libxcb`, `libxkbcommon`) and OpenGL/EGL. Every desktop install has these. The xcb utility libraries the app needs (icccm, keysyms, xinerama, render-util, image, shape, randr, cursor) ship inside the download.
