from os import replace
from pathlib import Path
from uuid import uuid4

from PIL import Image

from special_characters import special_characters

Image.MAX_IMAGE_PIXELS = 220434240

SPACE_CHARACTER_WIDTH = 25
SPACE_CHARACTER_HEIGHT = 1
EMPTY_LINE_HEIGHT = 50
LINE_SPACING = 15

TRANSPARENT_COLOR = (0, 0, 0, 0)

DEFAULT_COMPRESS_LEVEL = 6

IMAGE_MODE = "RGBA"
IMAGE_EXTENSION = ".png"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FONTS_BASE_DIR = PROJECT_ROOT / "Assets" / "Fonts"

_CHAR_IMAGE_CACHE = {}
_CHAR_PATH_CACHE = {}
_CHARSET_CACHE = {}
_INVERSE_SYMBOLS = {name: char for char, name in special_characters.items()}


def get_font_ids():
    base = FONTS_BASE_DIR
    if not base.is_dir():
        return []
    return sorted(
        int(d.name.split("-")[1])
        for d in base.iterdir()
        if d.is_dir() and d.name.startswith("Font-") and d.name[5:].isdigit()
    )


def get_font_colors(font):
    base = FONTS_BASE_DIR / f"Font-{font}"
    if not base.is_dir():
        return []
    return sorted(
        d.name[3:] for d in base.iterdir() if d.is_dir() and d.name.startswith("MS-")
    )


def get_font_charset(font):
    key = int(font)
    cached = _CHARSET_CACHE.get(key)
    if cached is not None:
        return cached

    base = FONTS_BASE_DIR / f"Font-{key}"
    chars = {" ", "\n"}

    def add_from(directory, mapper):
        if not directory.is_dir():
            return
        for entry in directory.iterdir():
            char = mapper(entry.stem)
            if char is not None:
                chars.add(char)

    for color in get_font_colors(key):
        color_dir = base / f"MS-{color}"
        add_from(
            color_dir / "Letters" / "Lower-Case",
            lambda stem: stem if len(stem) == 1 and stem.islower() else None,
        )
        add_from(
            color_dir / "Letters" / "Upper-Case",
            lambda stem: stem if len(stem) == 1 and stem.isupper() else None,
        )
        add_from(
            color_dir / "Numbers",
            lambda stem: stem if len(stem) == 1 and stem.isdigit() else None,
        )
        add_from(color_dir / "Symbols", _INVERSE_SYMBOLS.get)

    frozen = frozenset(chars)
    _CHARSET_CACHE[key] = frozen
    return frozen


def find_unsupported_characters(text, font):
    charset = get_font_charset(font)
    return sorted({ch for ch in text if ch not in charset})


def generate_filename(_=None):
    return f"{uuid4().hex}{IMAGE_EXTENSION}"


def get_font_paths(font, color):
    base = FONTS_BASE_DIR / f"Font-{font}" / f"MS-{color}"
    return {
        "letters": base / "Letters",
        "numbers": base / "Numbers",
        "symbols": base / "Symbols",
    }


def get_character_path(character, font_paths):
    if character.isspace():
        return None

    if character.islower():
        root = font_paths["letters"]
        folder = "Lower-Case"
        name = character
    elif character.isupper():
        root = font_paths["letters"]
        folder = "Upper-Case"
        name = character
    elif character.isdigit():
        root = font_paths["numbers"]
        folder = None
        name = character
    elif character in special_characters:
        root = font_paths["symbols"]
        folder = None
        name = special_characters[character]
    else:
        raise FileNotFoundError(
            f"Character '{character}' is not available in the selected font."
        )

    key = (root, character)
    cached = _CHAR_PATH_CACHE.get(key)
    if cached is not None:
        return cached
    filename = f"{name}.png"
    path = root / folder / filename if folder else root / filename
    if not path.is_file():
        raise FileNotFoundError(
            f"Character '{character}' has no sprite asset ({path}) "
            "and is not supported by this font."
        )
    _CHAR_PATH_CACHE[key] = path
    return path


def create_character_image(character, font_paths):
    if character.isspace():
        return Image.new(
            IMAGE_MODE,
            (SPACE_CHARACTER_WIDTH, SPACE_CHARACTER_HEIGHT),
            TRANSPARENT_COLOR,
        )

    path = get_character_path(character, font_paths)
    cached = _CHAR_IMAGE_CACHE.get(path)
    if cached is not None:
        return cached

    image = Image.open(path)
    image.load()
    _CHAR_IMAGE_CACHE[path] = image
    return image


def layout_characters(
    text,
    font_paths,
    char_images=None,
    letter_spacing=0,
    line_spacing=LINE_SPACING,
    baseline="bottom",
    align="left",
):
    if char_images is None:
        char_images = {}
    char_sizes = {}

    def sprite_for(char):
        if char not in char_images:
            char_images[char] = create_character_image(char, font_paths)
        img = char_images[char]
        size = char_sizes.get(char)
        if size is None:
            size = img.size
            char_sizes[char] = size
        return img, size

    lines = split_into_lines(text)
    line_layouts = []
    max_width = 0

    for line in lines:
        sprites = []
        sizes = []
        for char in line:
            img, size = sprite_for(char)
            sprites.append(img)
            sizes.append(size)
        line_width = 0
        line_height = 0
        for width, height in sizes:
            line_width += width
            line_height = max(line_height, height)
        if sprites:
            line_width += letter_spacing * (len(sprites) - 1)
        if not line.strip():
            line_height = EMPTY_LINE_HEIGHT
        line_layouts.append((line, sprites, sizes, line_width, line_height))
        max_width = max(max_width, line_width)

    canvas_width = max(max_width, 1)
    placements = []
    y = 0
    top = baseline == "top"
    center = baseline == "center"
    align_center = align == "center"
    align_right = align == "right"

    for i, (line, sprites, sizes, line_width, line_height) in enumerate(line_layouts):
        if align_center:
            x = (canvas_width - line_width) // 2
        elif align_right:
            x = canvas_width - line_width
        else:
            x = 0

        for char, img, (width, height) in zip(line, sprites, sizes):
            if top:
                char_y = y
            elif center:
                char_y = y + (line_height - height) // 2
            else:
                char_y = y + line_height - height
            if not char.isspace():
                placements.append((char, img, x, char_y))
            x += width + letter_spacing

        y += line_height
        if i < len(line_layouts) - 1:
            y += line_spacing

    return placements, (canvas_width, y)


def split_into_lines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def generate_image(
    text,
    filename,
    font_paths,
    save_dir,
    compress_level=DEFAULT_COMPRESS_LEVEL,
    return_image=False,
    scale=1,
):
    placements, (width, height) = layout_characters(text, font_paths)
    final_image = Image.new(IMAGE_MODE, (width, height), TRANSPARENT_COLOR)
    core_paste = final_image.im.paste
    for _char, img, x, y in placements:
        if img.mode == IMAGE_MODE:
            sprite_width, sprite_height = img.size
            core_paste(
                img.im,
                (x, y, x + sprite_width, y + sprite_height),
                img.im,
            )
        else:
            final_image.paste(img, (x, y), img)

    if scale > 1:
        final_image = final_image.resize(
            (final_image.width * scale, final_image.height * scale),
            Image.Resampling.NEAREST,
        )

    width, height = final_image.size

    if return_image:
        return final_image, width, height

    save_path = Path(save_dir) / filename
    tmp_path = save_path.with_name(f"{save_path.stem}.part{IMAGE_EXTENSION}")
    try:
        final_image.save(tmp_path, compress_level=compress_level)
        replace(tmp_path, save_path)
    finally:
        tmp_path.unlink(missing_ok=True)
    return str(save_path), width, height
