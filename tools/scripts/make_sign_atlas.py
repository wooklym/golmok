"""Render the shop-sign text atlas (QA6-C): one row per shop name, white text on black (RGB, so the
engine imports it as an ordinary colour texture).

    python tools/scripts/make_sign_atlas.py [--font <ttf>] [--out <png>]

M_BasemapFacade (golmok/materials.py) samples one row per shop bay, so the sign bands of the basemap
buildings carry Korean shop names instead of blocks.  The names are generic words, not real businesses.
Default font: the engine's DroidSansFallback.ttf (Apache License 2.0, see the engine's
Engine/Source/ThirdParty/Licenses/AndroidOpenSourceProject_License.txt); the PNG is committed, so the
font is only needed to regenerate it.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "unreal/Golmok/Content/Golmok/Signs/sign_atlas.png"
FONT = Path("/Users/Shared/Epic Games/UE_5.8/Engine/Content/Slate/Fonts/DroidSansFallback.ttf")
ROW_W = 256
ROW_H = 64
NAMES = (
    "연남슈퍼", "골목분식", "세탁소", "미용실", "부동산", "약국", "치킨호프", "철물점",
    "꽃집", "사진관", "문구점", "떡집", "카페 봄", "국수집", "반찬가게", "책방",
)  # fmt: skip


def render(font_path=FONT, names=NAMES):
    """An RGB image, ROW_W x (ROW_H * len(names)); row i holds names[i], centred, white on black."""
    image = Image.new("RGB", (ROW_W, ROW_H * len(names)), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(font_path), 50)
    for i, name in enumerate(names):
        left, top, right, bottom = draw.textbbox((0, 0), name, font=font)
        x = (ROW_W - (right - left)) / 2.0 - left
        y = i * ROW_H + (ROW_H - (bottom - top)) / 2.0 - top
        draw.text((x, y), name, fill=(255, 255, 255), font=font)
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
