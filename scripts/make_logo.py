"""مولّد لوجو «ذكي» (SVG + PNG) بدون أي مكتبات خارجية.

    python3 scripts/make_logo.py

اللوجو: مربع دائري بتدرج بنفسجي → أزرق → سماوي، جواه بالون محادثة أبيض
وفيه 3 نجوم لامعة (Sparkles) — رمز الذكاء الاصطناعي + المحادثة.
"""

from __future__ import annotations

import math
import shutil
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIZE = 512
SS = 3  # supersampling

# ── ألوان الخط المتدرج ──
VIOLET = (0x6D, 0x3C, 0xFC)
BLUE = (0x3B, 0x6B, 0xFF)
CYAN = (0x12, 0xC8, 0xE8)
GLOW = (0xA9, 0x8C, 0xFF)
DEEP = (0x06, 0x0C, 0x24)
SHADOW = (4, 7, 24)
WHITE = (255, 255, 255)
WHITE_BOTTOM = (0xDF, 0xE9, 0xFF)

# ── هندسة الأشكال (إحداثيات 0..1) ──
SQ = (0.5, 0.5, 0.455, 0.455, 0.22)
BUBBLE = (0.5, 0.445, 0.295, 0.215, 0.115)
TAIL_A = (0.265, 0.595)
TAIL_B = (0.250, 0.845)
TAIL_C = (0.450, 0.655)
TAIL_ROUND = 0.018
STARS = [
    (0.500, 0.430, 0.165),
    (0.675, 0.315, 0.058),
    (0.290, 0.575, 0.026),
]


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return low if value < low else high if value > high else value


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def mix(c1, c2, t):
    return (
        c1[0] + (c2[0] - c1[0]) * t,
        c1[1] + (c2[1] - c1[1]) * t,
        c1[2] + (c2[2] - c1[2]) * t,
    )


def sd_round_box(px, py, cx, cy, hw, hh, r):
    qx = abs(px - cx) - hw + r
    qy = abs(py - cy) - hh + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def sd_segment(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    t = clamp((wx * vx + wy * vy) / (vx * vx + vy * vy))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _cross(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def sd_triangle(px, py):
    d = min(
        sd_segment(px, py, *TAIL_A, *TAIL_B),
        sd_segment(px, py, *TAIL_B, *TAIL_C),
        sd_segment(px, py, *TAIL_C, *TAIL_A),
    )
    d1 = _cross(*TAIL_A, *TAIL_B, px, py)
    d2 = _cross(*TAIL_B, *TAIL_C, px, py)
    d3 = _cross(*TAIL_C, *TAIL_A, px, py)
    inside = (d1 >= 0 and d2 >= 0 and d3 >= 0) or (d1 <= 0 and d2 <= 0 and d3 <= 0)
    return -d if inside else d


def bubble_sdf(px, py):
    bubble = sd_round_box(px, py, *BUBBLE)
    tail = sd_triangle(px, py) - TAIL_ROUND
    return min(bubble, tail)


def in_star(px, py, cx, cy, radius):
    return math.sqrt(abs(px - cx) / radius) + math.sqrt(abs(py - cy) / radius) <= 1.0


def bg_color(x, y):
    t = clamp((x + y) * 0.5)
    if t < 0.55:
        c = mix(VIOLET, BLUE, t / 0.55)
    else:
        c = mix(BLUE, CYAN, (t - 0.55) / 0.45)
    d = math.hypot(x - 0.22, y - 0.16)
    c = mix(c, GLOW, 0.30 * (1.0 - smoothstep(0.0, 0.62, d)))
    d2 = math.hypot(x - 0.88, y - 0.92)
    c = mix(c, DEEP, 0.24 * (1.0 - smoothstep(0.0, 0.70, d2)))
    return c


def sample(x, y):
    """يرجع (r, g, b, a) لقطة واحدة (قيم 0..1)."""
    sd_bg = sd_round_box(x, y, *SQ)
    if sd_bg >= 0.0015:
        return (0.0, 0.0, 0.0, 0.0)
    col = bg_color(x, y)

    # لمعة خفيفة على حرف المربع
    if sd_bg > -0.02:
        edge = 1.0 - smoothstep(0.0, 0.02, -sd_bg)
        col = mix(col, WHITE, 0.16 * edge)

    shape = bubble_sdf(x, y)
    shadow = bubble_sdf(x, y - 0.032)
    shadow_alpha = 0.36 * (1.0 - smoothstep(-0.01, 0.055, shadow))
    if shadow_alpha > 0.0:
        col = mix(col, SHADOW, shadow_alpha)

    if shape < 0.004:
        fill = mix(WHITE, WHITE_BOTTOM, clamp((y - 0.23) / 0.43))
        for cx, cy, radius in STARS:
            if in_star(x, y, cx, cy, radius):
                fill = bg_color(x, y)
                break
        alpha = 1.0 - smoothstep(-0.0015, 0.0025, shape)
        col = mix(col, fill, alpha)

    bg_alpha = 1.0 - smoothstep(-0.002, 0.001, sd_bg)
    return (col[0] / 255.0, col[1] / 255.0, col[2] / 255.0, bg_alpha)


def render_png(size: int = SIZE, ss: int = SS) -> bytes:
    rows = bytearray()
    inv = 1.0 / (size * ss)
    total = ss * ss
    for py in range(size):
        rows.append(0)  # PNG filter: none
        for px in range(size):
            r = g = b = a = 0.0
            for sy in range(ss):
                y = (py * ss + sy + 0.5) * inv
                for sx in range(ss):
                    x = (px * ss + sx + 0.5) * inv
                    sr, sg, sb, sa = sample(x, y)
                    r += sr * sa
                    g += sg * sa
                    b += sb * sa
                    a += sa
            if a > 0.0:
                rows.extend(
                    (
                        int(clamp(r / a) * 255 + 0.5),
                        int(clamp(g / a) * 255 + 0.5),
                        int(clamp(b / a) * 255 + 0.5),
                        int(clamp(a / total) * 255 + 0.5),
                    )
                )
            else:
                rows.extend((0, 0, 0, 0))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


def _star_path(cx: float, cy: float, radius: float) -> str:
    return (
        f"M {cx:.1f} {cy - radius:.1f} "
        f"Q {cx:.1f} {cy:.1f} {cx + radius:.1f} {cy:.1f} "
        f"Q {cx:.1f} {cy:.1f} {cx:.1f} {cy + radius:.1f} "
        f"Q {cx:.1f} {cy:.1f} {cx - radius:.1f} {cy:.1f} "
        f"Q {cx:.1f} {cy:.1f} {cx:.1f} {cy - radius:.1f} Z"
    )


def render_svg(size: int = SIZE) -> str:
    s = float(size)
    sq_x, sq_y, sq_hw, _, sq_r = SQ
    bx, by, bhw, bhh, br = BUBBLE
    bubble_rect = (
        f'<rect x="{(bx - bhw) * s:.2f}" y="{(by - bhh) * s:.2f}" '
        f'width="{2 * bhw * s:.2f}" height="{2 * bhh * s:.2f}" rx="{br * s:.2f}" fill="#fff"/>'
    )
    tail_pts = " ".join(
        f"{x * s:.2f},{y * s:.2f}" for x, y in (TAIL_A, TAIL_B, TAIL_C)
    )
    tail = (
        f'<polygon points="{tail_pts}" fill="#fff" stroke="#fff" '
        f'stroke-width="{TAIL_ROUND * 2 * s:.2f}" stroke-linejoin="round"/>'
    )
    stars = "\n      ".join(
        f'<path d="{_star_path(cx * s, cy * s, r * s)}" fill="#000"/>'
        for cx, cy, r in STARS
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" aria-label="ذكي">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#{VIOLET[0]:02x}{VIOLET[1]:02x}{VIOLET[2]:02x}"/>
      <stop offset="0.55" stop-color="#{BLUE[0]:02x}{BLUE[1]:02x}{BLUE[2]:02x}"/>
      <stop offset="1" stop-color="#{CYAN[0]:02x}{CYAN[1]:02x}{CYAN[2]:02x}"/>
    </linearGradient>
    <radialGradient id="glow" cx="0.22" cy="0.16" r="0.62">
      <stop offset="0" stop-color="#{GLOW[0]:02x}{GLOW[1]:02x}{GLOW[2]:02x}" stop-opacity="0.45"/>
      <stop offset="1" stop-color="#{GLOW[0]:02x}{GLOW[1]:02x}{GLOW[2]:02x}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="depth" cx="0.88" cy="0.92" r="0.7">
      <stop offset="0" stop-color="#{DEEP[0]:02x}{DEEP[1]:02x}{DEEP[2]:02x}" stop-opacity="0.4"/>
      <stop offset="1" stop-color="#{DEEP[0]:02x}{DEEP[1]:02x}{DEEP[2]:02x}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="white" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffffff"/>
      <stop offset="1" stop-color="#dfe9ff"/>
    </linearGradient>
    <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.55"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <mask id="bubbleMask">
      <rect width="{size}" height="{size}" fill="#000"/>
      {bubble_rect}
      {tail}
      {stars}
    </mask>
    <filter id="shadow" x="-20%" y="-20%" width="140%" height="150%">
      <feDropShadow dx="0" dy="{0.032 * s:.1f}" stdDeviation="{0.022 * s:.1f}" flood-color="#040718" flood-opacity="0.42"/>
    </filter>
  </defs>
  <rect x="{(sq_x - sq_hw) * s:.2f}" y="{(sq_y - sq_hw) * s:.2f}" width="{2 * sq_hw * s:.2f}" height="{2 * sq_hw * s:.2f}" rx="{sq_r * s:.2f}" fill="url(#bg)"/>
  <rect x="{(sq_x - sq_hw) * s:.2f}" y="{(sq_y - sq_hw) * s:.2f}" width="{2 * sq_hw * s:.2f}" height="{2 * sq_hw * s:.2f}" rx="{sq_r * s:.2f}" fill="url(#glow)"/>
  <rect x="{(sq_x - sq_hw) * s:.2f}" y="{(sq_y - sq_hw) * s:.2f}" width="{2 * sq_hw * s:.2f}" height="{2 * sq_hw * s:.2f}" rx="{sq_r * s:.2f}" fill="url(#depth)"/>
  <rect x="{(sq_x - sq_hw) * s:.2f}" y="{(sq_y - sq_hw) * s:.2f}" width="{2 * sq_hw * s:.2f}" height="{2 * sq_hw * s:.2f}" rx="{sq_r * s:.2f}" fill="none" stroke="url(#edge)" stroke-width="{0.008 * s:.2f}"/>
  <rect width="{size}" height="{size}" fill="url(#white)" mask="url(#bubbleMask)" filter="url(#shadow)"/>
</svg>
"""


def main() -> None:
    mini = ROOT / "mini"
    admin = ROOT / "admin_ui"
    mini.mkdir(parents=True, exist_ok=True)
    admin.mkdir(parents=True, exist_ok=True)

    svg = render_svg(SIZE)
    png = render_png(SIZE, SS)
    for folder in (mini, admin):
        (folder / "logo.svg").write_text(svg, encoding="utf-8")
        (folder / "logo.png").write_bytes(png)
    print(f"تم توليد اللوجو: {SIZE}x{SIZE} PNG + SVG في mini/ و admin_ui/ ({len(png)} بايت)")


if __name__ == "__main__":
    main()
