#!/usr/bin/env python3
"""One-off helper to regenerate assets/logo/social-preview.png (1280x640)."""
from __future__ import annotations

import io
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "social-preview.png"
LOGO_SVG = ROOT / "logo.svg"
W, H = 1280, 640
BG = "#0E7490"
TITLE = "multi-dbs-mcp"
PITCH = (
    "Local MCP server for MySQL, Postgres, and SQL Server — resolve connections, "
    "run reads with policy guards, and gate writes behind human approval popups "
    "plus a local Admin UI for credentials."
)


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
        if bold
        else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current.append(word)
        else:
            if current:
                lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def main() -> None:
    icon_size = 200
    png_bytes = cairosvg.svg2png(url=str(LOGO_SVG), output_width=icon_size, output_height=icon_size)
    icon = Image.open(io.BytesIO(png_bytes)).convert("RGBA")

    img = Image.new("RGB", (W, H), BG)
    img.paste(icon, ((W - icon_size) // 2, 88), icon)

    draw = ImageDraw.Draw(img)
    title_font = load_font(52, bold=True)
    pitch_font = load_font(26)
    margin_x = 100
    max_text_w = W - 2 * margin_x

    title_bbox = draw.textbbox((0, 0), TITLE, font=title_font)
    title_w = title_bbox[2] - title_bbox[0]
    draw.text(((W - title_w) // 2, 88 + icon_size + 36), TITLE, fill="#FFFFFF", font=title_font)

    lines = wrap_text(draw, PITCH, pitch_font, max_text_w)
    line_heights = [draw.textbbox((0, 0), line, font=pitch_font)[3] for line in lines]
    pitch_block_h = sum(line_heights) + (len(lines) - 1) * 10
    y = H - 80 - pitch_block_h
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=pitch_font)
        lw = bbox[2] - bbox[0]
        lh = bbox[3] - bbox[1]
        draw.text(((W - lw) // 2, y), line, fill="#F0F9FF", font=pitch_font)
        y += lh + 10

    img.save(OUT, format="PNG", optimize=True)
    size_kb = OUT.stat().st_size / 1024
    print(f"Wrote {OUT} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()