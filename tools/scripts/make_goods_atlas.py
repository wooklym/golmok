"""Render the label atlas of the shop's goods (QA18): 8 x 4 package fronts, 128 px each.

    python tools/scripts/make_goods_atlas.py [--font <ttf>] [--out <png>]

golmok/corner_shop.py puts one cell on every box, tin and bottle of the corner shop's shelves, so the
shelves carry packages with names instead of plain blocks.  The words are generic goods (ramen, salt,
soap, ...), not real brands, and the drawing is plain shapes: a ground colour, a band, a round mark
and the word.  Default font: the engine's DroidSansFallback.ttf (Apache License 2.0, see the engine's
Engine/Source/ThirdParty/Licenses/AndroidOpenSourceProject_License.txt); the PNG is committed, so the
font is only needed to regenerate it.
"""

import argparse
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "unreal/Golmok/Content/Golmok/Signs/goods_atlas.png"
FONT = Path("/Users/Shared/Epic Games/UE_5.8/Engine/Content/Slate/Fonts/DroidSansFallback.ttf")
CELL = 128
COLS = 8
ROWS = 4
SEED = 20261218
NAMES = (
    "라면", "과자", "우유", "사이다", "참치", "커피", "식용유", "간장",
    "고추장", "된장", "설탕", "소금", "밀가루", "국수", "김", "사탕",
    "껌", "주스", "두유", "식초", "세제", "비누", "휴지", "치약",
    "건빵", "쌀과자", "보리차", "콩", "꿀", "잼", "카레", "짜장",
)  # fmt: skip
GROUNDS = (
    (196, 40, 36), (232, 178, 40), (38, 110, 60), (30, 70, 150), (226, 120, 32), (236, 228, 204),
    (110, 60, 40), (160, 40, 90), (40, 140, 150), (245, 245, 240), (70, 70, 76), (150, 190, 70),
)  # fmt: skip


def _ink(rgb):
    """Dark ink on a light ground, pale ink on a dark one."""
    light = 0.3 * rgb[0] + 0.6 * rgb[1] + 0.1 * rgb[2] > 150
    return (40, 30, 28) if light else (250, 246, 232)


def render(font_path=FONT, names=NAMES, seed=SEED):
    """An RGB image of COLS x ROWS cells; cell i (row-major) is the package front of names[i]."""
    rng = random.Random(seed)
    image = Image.new("RGB", (CELL * COLS, CELL * ROWS), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    for i, name in enumerate(names):
        x0, y0 = (i % COLS) * CELL, (i // COLS) * CELL
        ground = GROUNDS[rng.randrange(len(GROUNDS))]
        band = GROUNDS[rng.randrange(len(GROUNDS))]
        while band == ground:
            band = GROUNDS[rng.randrange(len(GROUNDS))]
        draw.rectangle((x0, y0, x0 + CELL - 1, y0 + CELL - 1), fill=ground)
        layout = rng.randrange(3)
        if layout == 0:  # a band across the middle with the word on it
            draw.rectangle((x0, y0 + 38, x0 + CELL - 1, y0 + 92), fill=band)
            word_box, word_ink = (x0 + 4, y0 + 40, x0 + CELL - 4, y0 + 90), _ink(band)
            draw.ellipse((x0 + 46, y0 + 6, x0 + 82, y0 + 34), fill=band)
        elif layout == 1:  # the word on top, a round picture below
            word_box, word_ink = (x0 + 4, y0 + 6, x0 + CELL - 4, y0 + 56), _ink(ground)
            draw.ellipse((x0 + 30, y0 + 58, x0 + 98, y0 + 120), fill=band)
            draw.ellipse((x0 + 46, y0 + 72, x0 + 82, y0 + 106), fill=ground)
        else:  # stripes top and bottom, the word between
            for k in range(3):
                draw.rectangle((x0, y0 + 6 + 10 * k, x0 + CELL - 1, y0 + 10 + 10 * k), fill=band)
                draw.rectangle((x0, y0 + 98 + 10 * k, x0 + CELL - 1, y0 + 102 + 10 * k), fill=band)
            word_box, word_ink = (x0 + 4, y0 + 36, x0 + CELL - 4, y0 + 94), _ink(ground)
        size = 46 if len(name) <= 2 else 36
        font = ImageFont.truetype(str(font_path), size)
        left, top, right, bottom = draw.textbbox((0, 0), name, font=font)
        tx = (word_box[0] + word_box[2]) / 2.0 - (right - left) / 2.0 - left
        ty = (word_box[1] + word_box[3]) / 2.0 - (bottom - top) / 2.0 - top
        draw.text((tx, ty), name, fill=word_ink, font=font)
        draw.rectangle(
            (x0, y0, x0 + CELL - 1, y0 + CELL - 1), outline=tuple(max(0, c - 40) for c in ground), width=2
        )
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--font", type=Path, default=FONT)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    render(args.font).save(args.out, optimize=True)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
