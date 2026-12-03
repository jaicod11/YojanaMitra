"""Regenerate the app icons in frontend/public/ from favicon.svg.

favicon.svg is the only source. This script writes, next to it:
  favicon.ico           16, 32 and 48 px, each rendered from the SVG at that size
  apple-touch-icon.png  180 x 180 on a solid background (no transparency; iOS
                        rounds the corners itself)
  icon-512.png          512 x 512, rounded corners as in the SVG

Needs Python 3 with cairosvg and Pillow (pip install cairosvg Pillow); it is
not part of the app or its build. cairosvg needs the cairo library: on macOS
`brew install cairo`, and if Python cannot find it, run with
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib.

Usage, from the repo root:
  python frontend/scripts/make_icons.py
"""

import io
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg
from PIL import Image

PUBLIC = Path(__file__).resolve().parent.parent / "public"
SVG = PUBLIC / "favicon.svg"
ICO_SIZES = (16, 32, 48)


def render(svg: bytes, px: int) -> Image.Image:
    png = cairosvg.svg2png(bytestring=svg, output_width=px, output_height=px)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def background(svg: bytes) -> str:
    """The fill of the SVG's first <rect>: the tile colour."""
    rect = ET.fromstring(svg).find("{http://www.w3.org/2000/svg}rect")
    if rect is None or not rect.get("fill"):
        raise SystemExit(f"{SVG} has no <rect fill=...> to use as the background")
    return rect.get("fill")


def main() -> None:
    svg = SVG.read_bytes()

    frames = [render(svg, px) for px in ICO_SIZES]
    frames[-1].save(
        PUBLIC / "favicon.ico",
        format="ICO",
        sizes=[(px, px) for px in ICO_SIZES],
        append_images=frames[:-1],
    )

    # The rounded corners are transparent in the SVG; laying the render on its
    # own tile colour fills them, so the PNG is fully opaque.
    touch = Image.new("RGBA", (180, 180), background(svg))
    touch.alpha_composite(render(svg, 180))
    touch.convert("RGB").save(PUBLIC / "apple-touch-icon.png", optimize=True)

    render(svg, 512).save(PUBLIC / "icon-512.png", optimize=True)

    for name in ("favicon.ico", "apple-touch-icon.png", "icon-512.png"):
        print(f"wrote {PUBLIC / name} ({(PUBLIC / name).stat().st_size} bytes)")


if __name__ == "__main__":
    main()
