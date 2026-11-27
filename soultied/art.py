"""Original pixel-art room and characters, drawn as SVG rectangles.

Pixel characters and pixel rooms only, in the Starter Pack palette. No photos, no logos.
Aanya and Rohan are Soultied's made-up demo couple; they appear here as characters only.
"""
from __future__ import annotations

from .config import PALETTE as C

FONT_CSS = ("@font-face{font-family:'Pixelify Sans';src:url('/static/fonts/PixelifySans-Medium.ttf') format('truetype');}"
            "text{font-family:'Pixelify Sans',monospace;}")


def embedded_font_css() -> str:
    """Pixelify Sans inlined, so the card renders right as an image anywhere (OFL licence allows embedding)."""
    import base64
    from .config import ROOT
    data = base64.b64encode((ROOT / "web" / "static" / "fonts" / "PixelifySans-Medium.ttf").read_bytes()).decode()
    return ("@font-face{font-family:'Pixelify Sans';src:url(data:font/ttf;base64," + data + ") format('truetype');}"
            "text{font-family:'Pixelify Sans',monospace;}")


def _r(x, y, w, h, fill, s):
    return f'<rect x="{x*s}" y="{y*s}" width="{w*s}" height="{h*s}" fill="{fill}"/>'


def character(x: int, y: int, s: int, hair: str, top: str, skin: str = "#C98E6B") -> str:
    """A 10x16 pixel person sitting down."""
    parts = [
        (2, 0, 6, 2, hair), (1, 1, 8, 3, hair),         # hair
        (2, 3, 6, 4, skin), (1, 3, 1, 3, hair), (8, 3, 1, 3, hair),
        (3, 4, 1, 1, C["ink"]), (6, 4, 1, 1, C["ink"]),   # eyes
        (4, 6, 2, 1, C["terracotta"]),                    # smile
        (1, 7, 8, 5, top), (0, 8, 1, 3, top), (9, 8, 1, 3, top),
        (2, 12, 6, 2, C["starlight"]), (1, 14, 3, 1, C["ink"]), (6, 14, 3, 1, C["ink"]),
    ]
    return "".join(_r(x + a, y + b, w, h, f, s) for a, b, w, h, f in parts)


def room(width_px: int = 96, height_px: int = 60, s: int = 6, fire_level: int = 3, night: bool = True,
         seat_filled: bool = True) -> str:
    """Returns SVG <g> content for the couple's living room."""
    W, H = width_px, height_px
    g = []
    g.append(_r(0, 0, W, H, C["paper"], s))                         # wall
    for i in range(0, W, 8):                                          # wallpaper stripes
        g.append(_r(i, 0, 1, H - 16, "#EADCC0", s))
    g.append(_r(0, H - 16, W, 16, C["cocoa"], s))                     # floor
    for i in range(0, W, 12):
        g.append(_r(i, H - 16, 1, 16, "#6B4D3D", s))
    # window with night sky
    g.append(_r(8, 6, 22, 16, C["ink"], s))
    g.append(_r(9, 7, 20, 14, C["starlight"] if night else "#BFD3C1", s))
    g.append(_r(18, 7, 1, 14, C["ink"], s)); g.append(_r(9, 13, 20, 1, C["ink"], s))
    if night:
        for (a, b) in [(11, 9), (15, 16), (22, 9), (26, 17), (13, 19)]:
            g.append(_r(a, b, 1, 1, C["butter"], s))
        g.append(_r(24, 8, 3, 3, C["paper_light"], s))
    # wall: notes and a doodle
    g.append(_r(36, 8, 8, 8, C["butter"], s)); g.append(_r(37, 10, 6, 1, C["cocoa"], s)); g.append(_r(37, 12, 4, 1, C["cocoa"], s))
    g.append(_r(46, 10, 7, 7, C["paper_light"], s)); g.append(_r(48, 12, 1, 1, C["terracotta"], s)); g.append(_r(50, 12, 1, 1, C["terracotta"], s))
    g.append(_r(47, 13, 5, 2, C["terracotta"], s))
    # fireplace + fire (grows with the streak)
    g.append(_r(66, 18, 22, 26, C["ink"], s)); g.append(_r(68, 26, 18, 18, "#3A2A26", s))
    g.append(_r(64, 16, 26, 3, C["cocoa"], s))
    lv = max(0, min(5, fire_level))
    for i in range(lv):
        g.append(_r(73 - i, 40 - 2 * i, 8 + 2 * i, 2, C["terracotta"] if i % 2 == 0 else C["butter"], s))
    if lv:
        g.append(_r(76, 40 - 2 * lv, 2, 2, C["butter"], s))
    # couch
    g.append(_r(12, 34, 46, 8, C["terracotta"], s))
    g.append(_r(10, 38, 50, 10, "#A35A44", s))
    g.append(_r(10, 34, 4, 14, C["terracotta"], s)); g.append(_r(56, 34, 4, 14, C["terracotta"], s))
    g.append(_r(12, 48, 2, 2, C["ink"], s)); g.append(_r(56, 48, 2, 2, C["ink"], s))
    # the two characters (Aanya left, Rohan right)
    g.append(character(18, 24, s, hair=C["ink"], top=C["sage"], skin="#B97A5A"))
    if seat_filled:
        g.append(character(38, 24, s, hair=C["cocoa"], top=C["butter"], skin="#C98E6B"))
    else:
        g.append(_r(40, 33, 6, 1, C["paper_light"], s))
        g.append(_r(41, 30, 4, 3, C["paper_light"], s))   # an empty cushion
    # pet (a small sage cat) on the rug
    g.append(_r(30, 52, 18, 3, C["butter"], s))
    for a, b, w, h in [(36, 48, 6, 4), (35, 47, 1, 2), (41, 47, 1, 2), (42, 50, 3, 1)]:
        g.append(_r(a, b, w, h, C["sage"], s))
    g.append(_r(37, 49, 1, 1, C["ink"], s)); g.append(_r(40, 49, 1, 1, C["ink"], s))
    return "".join(g)


def room_svg(**kw) -> str:
    s = kw.get("s", 6)
    w, h = kw.get("width_px", 96) * s, kw.get("height_px", 60) * s
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'shape-rendering="crispEdges">{room(**kw)}</svg>')


def _wrap(text: str, n: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for wd in words:
        if len(cur) + len(wd) + 1 > n:
            lines.append(cur)
            cur = wd
        else:
            cur = f"{cur} {wd}".strip()
    if cur:
        lines.append(cur)
    return lines


def card_svg(headline: str, body: str, idx: int, total: int, fire: int = 3, seat_filled: bool = True,
             font_css: str = FONT_CSS) -> str:
    """1080x1350 carousel card: chunky ink border, hard shadow, square corners, pixel room."""
    W, H = 1080, 1350
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    head = "".join(f'<tspan x="96" dy="{0 if i == 0 else 72}">{esc(l)}</tspan>' for i, l in enumerate(_wrap(headline, 22)))
    bod = "".join(f'<tspan x="96" dy="{0 if i == 0 else 44}">{esc(l)}</tspan>' for i, l in enumerate(_wrap(body, 40)))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" shape-rendering="crispEdges">
<style>{font_css}</style>
<rect width="{W}" height="{H}" fill="{C['paper']}"/>
<rect x="76" y="76" width="944" height="590" fill="{C['ink']}"/>
<rect x="60" y="60" width="944" height="590" fill="{C['ink']}"/>
<g transform="translate(68,68) scale(0.965)">{room(fire_level=fire, seat_filled=seat_filled, s=10)}</g>
<text x="96" y="770" font-size="64" fill="{C['ink']}">{head}</text>
<text x="96" y="{770 + 72 * len(_wrap(headline, 22)) + 30}" font-size="36" fill="{C['cocoa']}">{bod}</text>
<rect x="60" y="1220" width="960" height="6" fill="{C['ink']}"/>
<text x="96" y="1290" font-size="32" fill="{C['ink']}">soultied.app</text>
<text x="984" y="1290" font-size="32" fill="{C['terracotta']}" text-anchor="end">{idx}/{total}</text>
</svg>"""
