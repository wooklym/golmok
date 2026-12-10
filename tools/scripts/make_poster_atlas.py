"""Render the shop's poster atlas: three wall posters and a December calendar, 512 x 724 per cell.

    python tools/scripts/make_poster_atlas.py [--font <ttf>] [--out <png>]

QA walked the shop and found every poster was a plain single-colour square, so this draws real ones:
a ground colour, a cream frame line set 16 px inside, one simple figure in the top third, the headline
word in the middle (shrunk from 150 px until it fits) and a small line below.  The words are generic
shop posters (ramen, ice cream, lottery), not real brands.  Default font: the engine's
DroidSansFallback.ttf (Apache License 2.0, see the engine's
Engine/Source/ThirdParty/Licenses/AndroidOpenSourceProject_License.txt); the PNG is committed, so the
font is only needed to regenerate it.

QA22 adds the fourth cell, a December wall calendar (red banner, weekday row, 7 x 5 day grid drawn by
_calendar()); putting it up on the shop wall is the next task.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "unreal/Golmok/Content/Golmok/Signs/poster_atlas.png"
FONT = Path("/Users/Shared/Epic Games/UE_5.8/Engine/Content/Slate/Fonts/DroidSansFallback.ttf")
CELL_W = 512
CELL_H = 724
CREAM = (250, 244, 220)
HEAD_START = 150
HEAD_FLOOR = 60
HEAD_STEP = 6
SUB_SIZE = 56
POSTERS = (
    ("라면", "한 그릇 1,000원", (196, 40, 36)),
    ("아이스크림", "여름엔 시원하게", (120, 190, 235)),
    ("복권", "이번 주 행운", (240, 200, 60)),
)  # fmt: skip
CELL_COUNT = 4  # three posters + the December calendar cell
CAL_BAND_H = 150
CAL_RED = (196, 40, 36)
CAL_WHITE = (255, 255, 255)
CAL_DARK = (40, 30, 28)
CAL_LINE = (205, 200, 190)
CAL_WEEKDAYS = "일 월 화 수 목 금 토"
CAL_GRID_TOP = 230
CAL_GRID_BOTTOM = 690
CAL_START_COL = 2  # 12월 1일 falls on Tuesday, column index 2


def _ink(rgb):
    """Dark ink on a light ground, pale ink on a dark one."""
    light = 0.3 * rgb[0] + 0.6 * rgb[1] + 0.1 * rgb[2] > 150
    return (40, 30, 28) if light else (250, 246, 232)


def _fit(draw, text, font_path, box_width, start, floor):
    """Largest truetype size from start down to floor whose text width fits box_width."""
    size = start
    while size > floor:
        font = ImageFont.truetype(str(font_path), size)
        left, _, right, _ = draw.textbbox((0, 0), text, font=font)
        if right - left <= box_width:
            return font
        size -= HEAD_STEP
    return ImageFont.truetype(str(font_path), floor)


def _centered(draw, text, box, font, fill):
    """Draw text centred inside box."""
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    tx = (box[0] + box[2]) / 2.0 - (right - left) / 2.0 - left
    ty = (box[1] + box[3]) / 2.0 - (bottom - top) / 2.0 - top
    draw.text((tx, ty), text, fill=fill, font=font)


def _figure(draw, x0, index, ground):
    """One simple figure in the top third: a bowl, a cool band or a lucky ring."""
    if index == 0:  # ramen: a big round bowl
        draw.ellipse((x0 + 156, 50, x0 + 356, 250), fill=CREAM)
        draw.ellipse((x0 + 196, 90, x0 + 316, 210), fill=ground)
    elif index == 1:  # ice cream: a band across with a scoop circle above
        draw.ellipse((x0 + 196, 40, x0 + 316, 160), fill=CREAM)
        draw.rectangle((x0 + 96, 180, x0 + CELL_W - 96, 240), fill=CREAM)
    else:  # lottery: a ring with a dot
        draw.ellipse((x0 + 166, 50, x0 + 346, 230), outline=CREAM, width=14)
        draw.ellipse((x0 + 230, 114, x0 + 282, 166), fill=CREAM)


def _calendar(draw, x0, font_path):
    """December calendar on cream: red banner, weekday row, 7 x 5 grid of days 1..31."""
    draw.rectangle((x0, 0, x0 + CELL_W - 1, CELL_H - 1), fill=CREAM)
    draw.rectangle((x0, 0, x0 + CELL_W - 1, CAL_BAND_H - 1), fill=CAL_RED)
    head = _fit(draw, "12월", font_path, CELL_W - 96, 120, 60)
    _centered(draw, "12월", (x0, 0, x0 + CELL_W, CAL_BAND_H), head, CAL_WHITE)
    col_w = CELL_W / 7.0
    week_font = ImageFont.truetype(str(font_path), 34)
    num_font = ImageFont.truetype(str(font_path), 36)
    for i, word in enumerate(CAL_WEEKDAYS.split()):
        box = (x0 + i * col_w, CAL_BAND_H + 8, x0 + (i + 1) * col_w, CAL_BAND_H + 66)
        _centered(draw, word, box, week_font, CAL_RED if i == 0 else CAL_DARK)
    row_h = (CAL_GRID_BOTTOM - CAL_GRID_TOP) / 5.0
    for i in range(8):
        x = int(round(x0 + i * col_w))
        draw.line((x, CAL_GRID_TOP, x, CAL_GRID_BOTTOM), fill=CAL_LINE, width=2)
    for r in range(6):
        y = int(round(CAL_GRID_TOP + r * row_h))
        draw.line((x0, y, x0 + CELL_W - 1, y), fill=CAL_LINE, width=2)
    for day in range(1, 32):  # 31 days in 35 slots: four cells stay empty
        slot = CAL_START_COL + day - 1
        box = (
            x0 + (slot % 7) * col_w,
            CAL_GRID_TOP + (slot // 7) * row_h,
            x0 + (slot % 7 + 1) * col_w,
            CAL_GRID_TOP + (slot // 7 + 1) * row_h,
        )
        _centered(draw, str(day), box, num_font, CAL_RED if slot % 7 == 0 else CAL_DARK)


def render(font_path=FONT):
    """An RGB image of CELL_COUNT cells side by side: the POSTERS, then the calendar cell."""
    image = Image.new("RGB", (CELL_W * CELL_COUNT, CELL_H), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    for i, (title, line, ground) in enumerate(POSTERS):
        x0 = i * CELL_W
        ink = _ink(ground)
        draw.rectangle((x0, 0, x0 + CELL_W - 1, CELL_H - 1), fill=ground)
        draw.rectangle((x0 + 16, 16, x0 + CELL_W - 17, CELL_H - 17), outline=CREAM, width=6)
        _figure(draw, x0, i, ground)
        head = _fit(draw, title, font_path, CELL_W - 96, HEAD_START, HEAD_FLOOR)
        _centered(draw, title, (x0 + 48, 320, x0 + CELL_W - 48, 500), head, ink)
        sub = ImageFont.truetype(str(font_path), SUB_SIZE)
        _centered(draw, line, (x0 + 40, CELL_H - 200, x0 + CELL_W - 40, CELL_H - 130), sub, ink)
    _calendar(draw, len(POSTERS) * CELL_W, font_path)  # 4th cell: the December calendar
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
