from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont

from winddrescue_metadata import APP_DISPLAY_NAME, APP_VERSION

ASSETS = ROOT / "docs" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def rounded_rect(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], radius: int, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def build_icon() -> None:
    size = 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    rounded_rect(draw, (12, 12, size - 12, size - 12), 48, fill=(22, 30, 46, 255))
    rounded_rect(draw, (34, 56, size - 34, size - 40), 28, fill=(36, 50, 73, 255), outline=(95, 188, 255, 255), width=4)
    rounded_rect(draw, (62, 86, size - 62, size - 98), 16, fill=(18, 24, 36, 255))
    draw.line((88, 116, 88, 164), fill=(105, 210, 255, 255), width=10)
    draw.line((118, 116, 118, 186), fill=(105, 210, 255, 255), width=10)
    draw.line((148, 116, 148, 156), fill=(255, 202, 87, 255), width=10)
    draw.line((178, 116, 178, 176), fill=(105, 210, 255, 255), width=10)
    draw.arc((74, 136, size - 74, size - 24), start=18, end=162, fill=(255, 202, 87, 255), width=8)
    draw.polygon([(174, 150), (210, 134), (196, 176)], fill=(255, 202, 87, 255))

    png_path = ASSETS / "winddrescue-icon.png"
    ico_path = ASSETS / "winddrescue.ico"
    image.save(png_path)
    image.save(ico_path, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])


def build_banner() -> None:
    width, height = 1280, 640
    image = Image.new("RGBA", (width, height), (14, 20, 31, 255))
    draw = ImageDraw.Draw(image)

    for y in range(height):
        blend = y / max(1, height - 1)
        color = (
            int(14 + (25 - 14) * blend),
            int(20 + (39 - 20) * blend),
            int(31 + (58 - 31) * blend),
            255,
        )
        draw.line((0, y, width, y), fill=color)

    for x in range(0, width, 64):
        draw.line((x, 0, x, height), fill=(255, 255, 255, 14))
    for y in range(0, height, 64):
        draw.line((0, y, width, y), fill=(255, 255, 255, 12))

    rounded_rect(draw, (72, 72, width - 72, height - 72), 32, fill=(17, 25, 40, 210), outline=(88, 198, 255, 90), width=2)
    rounded_rect(draw, (102, 126, 522, 490), 28, fill=(25, 36, 56, 255), outline=(95, 188, 255, 255), width=3)
    rounded_rect(draw, (150, 200, 474, 434), 20, fill=(14, 20, 31, 255))
    draw.line((194, 236, 194, 324), fill=(105, 210, 255, 255), width=18)
    draw.line((248, 236, 248, 368), fill=(105, 210, 255, 255), width=18)
    draw.line((302, 236, 302, 304), fill=(255, 202, 87, 255), width=18)
    draw.line((356, 236, 356, 350), fill=(105, 210, 255, 255), width=18)
    draw.arc((168, 292, 458, 500), start=18, end=162, fill=(255, 202, 87, 255), width=12)
    draw.polygon([(350, 348), (428, 310), (400, 390)], fill=(255, 202, 87, 255))

    title_font = font(68, bold=True)
    subtitle_font = font(26)
    body_font = font(30)
    small_font = font(22)

    draw.text((580, 160), APP_DISPLAY_NAME, font=title_font, fill=(244, 248, 255, 255))
    draw.text((584, 244), "Windows rescue copy tool", font=body_font, fill=(105, 210, 255, 255))
    draw.text(
        (584, 298),
        "GUI, drag-and-drop, resumable mapfiles,\nportable builds, and installer packages.",
        font=subtitle_font,
        fill=(214, 223, 238, 255),
        spacing=10,
    )
    draw.text((584, 412), f"Version {APP_VERSION}", font=small_font, fill=(255, 202, 87, 255))
    draw.text((584, 454), "Inspired by GNU ddrescue's recovery strategy", font=small_font, fill=(175, 188, 208, 255))

    image.save(ASSETS / "banner.png")


if __name__ == "__main__":
    build_icon()
    build_banner()
