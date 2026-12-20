# Metal Slug Font Examples

## Font 1
- **Blue:**<br>
  ![Font 1 Blue](Markdown/Examples/ms-font-1/Blue.png)

- **Orange:**<br>
  ![Font 1 Orange](Markdown/Examples/ms-font-1/Orange.png)

- **Gold:**<br>
  ![Font 1 Gold](Markdown/Examples/ms-font-1/Gold.png)

## Font 2
- **Blue:**<br>
  ![Font 2 Blue](Markdown/Examples/ms-font-2/Blue.png)

- **Orange:**<br>
  ![Font 2 Orange](Markdown/Examples/ms-font-2/Orange.png)

- **Gold:**<br>
  ![Font 2 Gold](Markdown/Examples/ms-font-2/Gold.png)

## Font 3
- **Blue:**<br>
  ![Font 3 Blue](Markdown/Examples/ms-font-3/Blue.png)

- **Orange:**<br>
  ![Font 3 Orange](Markdown/Examples/ms-font-3/Orange.png)

## Font 4
- **Blue:**<br>
  ![Font 4 Blue](Markdown/Examples/ms-font-4/Blue.png)

- **Gold:**<br>
  ![Font 4 Gold](Markdown/Examples/ms-font-4/Gold.png)

- **Yellow:**<br>
  ![Font 4 Yellow](Markdown/Examples/ms-font-4/Yellow.png)

## Font 5
- **Orange:**<br>
  ![Font 5 Orange](Markdown/Examples/ms-font-5/Orange.png)

## Advanced Mode

Click **Advanced Editor…** instead of **Generate Image**. It opens your text
in a per-character editor, with the whole canvas laid out Aseprite-style.

![Advanced Editor](Markdown/Editor.png)

### Character controls

Use the Character Controls panel to transform or restyle any character:

- **Move** - drag on the canvas or nudge with the arrow keys, or type exact X/Y offsets.
- **Scale** - 10% to 400%, uniform, with the slider or spin box.
- **Rotate** - ±180° in 45° steps on the slider, plus a rotation quality selector (RotSprite or Nearest).
- **Stretch** - independent X/Y percentages for squashing or widening one character without touching the others.
- **Flip** - horizontal and vertical flip toggles.
- **Opacity** - 0 to 100%.
- **Color** - hue shift (±180°), saturation, brightness and contrast sliders, plus a per-character color variant picker (the same Blue, Orange, Gold and Yellow variants as the main window, where the font provides them).
- **Replace** - double-click a character (or use the panel) to swap it for any text: one letter or a whole phrase like `I LOVE CATS`.
- **Reset** - restore selected characters to their original position, scale, rotation and appearance.

### Transform handles

With a character selected, an Aseprite-style box wraps it:

- Corner and edge handles resize the character. The ring just outside a corner rotates it, and Shift keeps the original aspect ratio while scaling.
- The tilted box follows a rotated character, so the handles stay where they appear to be.

### Selection

- Click to select, Ctrl+click to add or remove, or drag on empty space for a marquee selection (Shift adds, Alt subtracts).
- Multi-selections move, scale and stretch as a group while each character keeps its relative size. One shared box encloses the whole selection; each character can still be selected and edited on its own.
- `Ctrl+D` duplicates the selection with every transform and color setting copied.

### Snapping

When snapping is on, dragged characters snap to other characters' edges,
centers and baselines with magenta guide lines, then to the grid size from
the settings. Hold Alt or Ctrl to turn snapping off mid-drag.

### Canvas, zoom and pan

- **Canvas size** - set the width and height directly (applied live), or use Crop to Content to trim the canvas around the visible characters.
- **Spacing & alignment** - letter spacing, line spacing, vertical alignment within lines and line alignment on the canvas.
- **Zoom** - Aseprite's preset zoom ladder from 1/64x to 64x: use the mouse wheel to step, `Ctrl+1` for 100%, and Fit to fill the view. Space+drag or middle-drag pans.
- The document sits on a Photoshop-style pasteboard with a live transparency checkerboard that scales with zoom. The grid starts at 1.5x the image size and stays fixed while characters move. **Extend Grid** in the toolbar adds 100 px to every side without resizing or moving anything.

### Layer order

Right-click a character for Duplicate, Reset Scale, Reset Rotation, 90° rotate,
Bring to Front, Send to Back and Delete.

### Undo/redo and export

- `Ctrl+Z` / `Ctrl+Y` (or `Ctrl+Shift+Z`) undo and redo every edit, up to 30 steps.
- `Ctrl+S` or Save Image exports the visible composition, cropped to its content, using the main window's compression and scale settings. Closing with unsaved edits asks for confirmation first.
- Overlapping visible characters export in draw order from back to front with standard source-over alpha blending. Partial opacity and semi-transparent pixels blend over lower layers, and the saved PNG preserves the resulting alpha channel.
