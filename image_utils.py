"""Pillow helpers shared by weekly and monthly image renderers."""
from PIL import ImageFont, ImageDraw

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "C:/Windows/Fonts/arial.ttf",
]


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for path in _FONT_CANDIDATES:
        try:
            if bold and "Bold" not in path and path.endswith(".ttf"):
                # fall back to whichever is found
                pass
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius, fill):
    draw.rounded_rectangle(xy, radius=radius, fill=fill)


def money(amount: float) -> str:
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(amount):,.2f}"


def pct(p: float) -> str:
    return f"{p:.0f}%"


def delta_str(delta: float, as_pct: bool = False) -> str:
    arrow = "▼" if delta < 0 else "▲"
    val = f"{abs(delta):.0f}%" if as_pct else money(abs(delta))
    return f"{arrow} {val}"
