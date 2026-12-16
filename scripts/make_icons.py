"""Draw the app icon (the sidebar logo: lucide Crosshair on the accent colour) for the launcher and PWA.

Writes assets/road-to-donk.ico (desktop shortcut) and web/public/icons/icon-{192,512}.png plus a
maskable 512 px variant (PWA manifest). Run again after a colour change: `uv run python scripts/make_icons.py`.
Colours: --accent and --accent-ink in web/src/styles/tokens.css.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ACCENT = (0xF2, 0xB1, 0x34, 255)
INK = (0x1B, 0x15, 0x05, 255)
S = 1024  # drawn large, then scaled down (antialiasing)


def draw(full_bleed: bool) -> Image.Image:
    """full_bleed: a square filling the canvas (maskable icon; the platform crops it). Otherwise a
    rounded square like the sidebar logo (radius 9/36), with transparent corners."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if full_bleed:
        d.rectangle((0, 0, S, S), fill=ACCENT)
        glyph = 0.50  # stays inside the maskable safe zone (80 % circle)
    else:
        d.rounded_rectangle((0, 0, S - 1, S - 1), radius=S * 9 // 36, fill=ACCENT)
        glyph = 0.62
    # lucide Crosshair in its 24-unit box: circle r=10 at (12,12); ticks 2..6 and 18..22 on each axis
    u = S * glyph / 24
    o = (S - 24 * u) / 2
    w = round(2.5 * u)  # stroke 2.5, as in Layout.tsx

    def p(x: float, y: float) -> tuple[float, float]:
        return (o + x * u, o + y * u)

    d.ellipse((*p(2, 2), *p(22, 22)), outline=INK, width=w)
    for a, b in (((22, 12), (18, 12)), ((6, 12), (2, 12)), ((12, 6), (12, 2)), ((12, 22), (12, 18))):
        d.line((*p(*a), *p(*b)), fill=INK, width=w)
        for x, y in (a, b):  # round caps
            cx, cy = p(x, y)
            d.ellipse((cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2), fill=INK)
    return img


def main() -> None:
    icon = draw(full_bleed=False)
    (ROOT / "assets").mkdir(exist_ok=True)
    icon.save(ROOT / "assets" / "road-to-donk.ico", sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    out = ROOT / "web" / "public" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    for n in (192, 512):
        icon.resize((n, n), Image.LANCZOS).save(out / f"icon-{n}.png", optimize=True)
    draw(full_bleed=True).resize((512, 512), Image.LANCZOS).save(out / "icon-maskable-512.png", optimize=True)
    print("written: assets/road-to-donk.ico, web/public/icons/*.png")


if __name__ == "__main__":
    main()
