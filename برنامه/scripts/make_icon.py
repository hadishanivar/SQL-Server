"""Generate app_icon.ico (and static/app_icon.ico) — run from the program folder (برنامه):
    .venv/bin/python scripts/make_icon.py
Pure Pillow, no other deps. The .ico is committed, so end users/build
machines never need Pillow.
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def build(size: int = 256) -> Image.Image:
    # diagonal blue gradient base
    top, bottom = (33, 58, 114), (47, 91, 255)  # #213a72 -> #2f5bff
    base = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = base.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size)
            px[x, y] = (
                int(top[0] + (bottom[0] - top[0]) * t),
                int(top[1] + (bottom[1] - top[1]) * t),
                int(top[2] + (bottom[2] - top[2]) * t),
                255,
            )

    # rounded-rect mask
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=size // 5, fill=255
    )
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    icon.paste(base, (0, 0), mask)

    d = ImageDraw.Draw(icon)
    r = size // 5
    # table grid: 1 header row + 2 body rows, 3 columns
    m = int(size * 0.22)          # outer margin
    w = size - 2 * m
    gap = max(2, size // 32)
    col_w = (w - 2 * gap) // 3
    row_h = (w - 3 * gap) // 4   # header taller? keep uniform 4 rows: 1 header + 3 body
    white = (255, 255, 255, 255)

    # header row (solid bar spanning full width)
    d.rounded_rectangle([m, m, m + w, m + row_h], radius=gap, fill=white)
    # body cells (3 rows x 3 cols), filled with translucency for depth
    for row in range(1, 4):
        y0 = m + row * (row_h + gap)
        for col in range(3):
            x0 = m + col * (col_w + gap)
            d.rounded_rectangle(
                [x0, y0, x0 + col_w, y0 + row_h],
                radius=gap,
                fill=(255, 255, 255, 235 if row == 1 else 190),
            )

    # green status dot (bottom-left corner, inside)
    dot = int(size * 0.13)
    cx, cy = int(size * 0.80), int(size * 0.80)
    d.ellipse([cx - dot, cy - dot, cx + dot, cy + dot],
              fill=(47, 191, 125, 255), outline=(255, 255, 255, 255),
              width=max(1, size // 64))
    return icon


def main() -> None:
    icon = build(256)
    for target in ("installer/app_icon.ico", "static/app_icon.ico"):
        path = os.path.join(ROOT, target)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        icon.save(path, format="ICO", sizes=SIZES)
        print("wrote", path, os.path.getsize(path), "bytes")


if __name__ == "__main__":
    main()
