"""On-screen supers for the long-form edit: hook line + name lower-thirds, as transparent PNG overlays.

Brand: glass panel (#0B1122 @ 78 %), amber accent bar, Rajdhani for names, Atkinson for roles.
Rendered once with Pillow; `compose.py` lays them over the picture with alpha fades.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel

INK = (223, 231, 255, 255)
SOFT = (141, 156, 196, 255)
AMBER = (255, 181, 71, 255)
GLASS = (11, 17, 34, 205)
EDGE = (44, 58, 94, 255)


class Super(BaseModel):
    id: str
    kind: Literal["hook", "name"]
    title: str
    sub: str = ""
    at: float
    dur: float


def _font(brand: Path, rel: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(brand / "fonts" / rel), size)


def render(sup: Super, brand: Path, out: Path) -> None:
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if sup.kind == "name":
        f1 = _font(brand, "Rajdhani/Rajdhani-SemiBold.ttf", 58)
        f2 = _font(brand, "Atkinson-Hyperlegible/AtkinsonHyperlegible-Regular.ttf", 32)
        w = int(max(d.textlength(sup.title, font=f1), d.textlength(sup.sub, font=f2))) + 84
        x, y, h = 96, 822, 132
        d.rounded_rectangle((x, y, x + w, y + h), 16, fill=GLASS, outline=EDGE, width=2)
        d.rectangle((x, y + 18, x + 6, y + h - 18), fill=AMBER)
        d.text((x + 34, y + 14), sup.title, font=f1, fill=INK)
        d.text((x + 36, y + 84), sup.sub, font=f2, fill=SOFT)
    else:
        f = _font(brand, "Rajdhani/Rajdhani-Bold.ttf", 76)
        w = int(d.textlength(sup.title, font=f))
        x = (1920 - w) // 2
        y = 846
        d.rounded_rectangle((x - 40, y - 18, x + w + 40, y + 100), 18, fill=GLASS, outline=EDGE, width=2)
        d.rectangle((x - 40 + 18, y + 96, x + w + 40 - 18, y + 100), fill=AMBER)
        d.text((x, y - 4), sup.title, font=f, fill=INK)
    im.save(out)
