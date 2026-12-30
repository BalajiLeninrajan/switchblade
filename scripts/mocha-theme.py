#!/usr/bin/env python3
"""Recolor the dark theme to Catppuccin Mocha with a mauve accent.

Rewrites the dark tables in src/ui/theme.blood, keeping each row's alpha. Safe to run again, so
after merging a new upstream release take their theme.blood and run this. Also checks the contrast
floors theme_tests.blood holds the theme to, to fail here rather than in CI.
"""
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRUST, MANTLE, BASE = "11111b", "181825", "1e1e2e"
SURFACE0, TEXT, SUBTEXT1, OVERLAY2 = "313244", "cdd6f4", "bac2de", "9399b2"
# Teal stands in for green, which red-blind eyes can't tell from Mocha's yellow.
MAUVE, BLUE, TEAL, YELLOW, RED = "cba6f7", "89b4fa", "94e2d5", "f9e2af", "f38ba8"
WHITE = "ffffff"


def rgb(h):
    return [int(h[i : i + 2], 16) for i in (0, 2, 4)]


def mix(a, b, t):
    return "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(rgb(a), rgb(b)))


def linear(h):
    return [c / 12.92 if (c := v / 255) <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for v in rgb(h)]


def p3(h):
    r, g, b = linear(h)
    return (
        0.8224620 * r + 0.1775380 * g,
        0.0331942 * r + 0.9668058 * g,
        0.0170826 * r + 0.0723974 * g + 0.9105199 * b,
    )


def oklab(lin):
    r, g, b = lin
    l = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def xterm(h):
    levels = [0, 95, 135, 175, 215, 255]
    cube = [(16 + 36 * r + 6 * g + b, (levels[r], levels[g], levels[b])) for r in range(6) for g in range(6) for b in range(6)]
    grays = [(232 + i, (8 + 10 * i,) * 3) for i in range(24)]
    return min(cube + grays, key=lambda e: sum((x - y) ** 2 for x, y in zip(e[1], rgb(h))))[0]


# Rows are State order: Rest, Hover, Press, Selected, Focus, Disabled.
STEPS = [0, 0.05, 0.10, 0.08, 0.06]


def states(h, toward=TEXT, disabled=BASE):
    return [mix(h, toward, t) for t in STEPS] + [mix(h, disabled, 0.4)]


TABLES = {
    # Sunken, Base, Raised, Overlay, Popover, Selected, Keycap, AccentSolid
    "DARK_SURFACE_TABLE": [CRUST, BASE, mix(BASE, SURFACE0, 0.3), mix(BASE, SURFACE0, 0.6), MANTLE, mix(BASE, SURFACE0, 0.9), TEXT, MAUVE],
    # Title, Text, Quiet, Faint, OnAccent, Accent, AccentSoft, Link, Ok, Warn, Danger
    "DARK_INK_TABLE": [TEXT, TEXT, SUBTEXT1, OVERLAY2, CRUST, MAUVE, mix(MAUVE, TEXT, 0.4), BLUE, TEAL, YELLOW, RED],
    # None, Hairline, Subtle, Strong, Focus, GlassRim
    "DARK_BORDER_TABLE": [None, TEXT, TEXT, TEXT, MAUVE, TEXT],
    # Subtle, Tint, TintRim, Solid, SolidRim, Caret
    "DARK_CONTROL_TABLE": [MAUVE, MAUVE, MAUVE, MAUVE, mix(MAUVE, WHITE, 0.2), MAUVE],
    # Ok, Warn, Danger, Live, Halo
    "DARK_SIGNAL_TABLE": [TEAL, YELLOW, RED, BLUE, CRUST],
}


def recolor(row, h):
    l, a, b = oklab(linear(h))
    fields = {"l": l, "c": math.hypot(a, b), "h": math.degrees(math.atan2(b, a)) % 360}
    fields |= dict(zip(("p3_r", "p3_g", "p3_b"), p3(h)))
    digits = {"l": 4, "c": 4, "h": 1}
    for k, v in fields.items():
        row = re.sub(rf"\b{k}: [\d.]+", f"{k}: {v:.{digits.get(k, 6)}f}", row, count=1)
    row = re.sub(r"srgb: 0x[0-9a-f]{6}", f"srgb: 0x{h}", row)
    return re.sub(r"c256: \d+", f"c256: {xterm(h)}", row)


def apply(text):
    for name, roles in TABLES.items():
        m = re.search(rf"(const {name}: \[ColorRow; (\d+)\] = \[\n)(.*?)(\n\])", text, re.S)
        rows = m[3].split("\n")
        if len(rows) != int(m[2]) or len(rows) != len(roles) * 6:
            sys.exit(f"{name}: upstream changed its shape, update TABLES")
        colors = [c for r in roles for c in (states(r) if r else [None] * 6)]
        rows = [recolor(row, c) if c else row for row, c in zip(rows, colors)]
        text = text[: m.start(3)] + "\n".join(rows) + text[m.end(3) :]
    return text


def check():
    lum = lambda h: sum(w * v for w, v in zip((0.2289746, 0.6917385, 0.0792869), p3(h)))
    ink, surf = TABLES["DARK_INK_TABLE"], TABLES["DARK_SURFACE_TABLE"]
    bad = []
    for i, wcag, phi in ((1, 7.0, 75.0), (2, 4.5, 55.0), (3, 3.0, 34.0)):
        for s in (0, 1, 2, 3, 5):
            f, b = lum(ink[i]), lum(surf[s])
            w, p = (f + 0.05) / (b + 0.05), 115 * ((f + 0.01) ** 0.62 - (b + 0.01) ** 0.62)
            if w < wcag or p < phi:
                bad.append(f"ink {i} on surface {s}: wcag {w:.2f}/{wcag}, phi {p:.1f}/{phi}")
    clamp = lambda v: min(max(v, 0), 1)
    cvd = {
        "deut": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
        "prot": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    }
    for kind, mat in cvd.items():
        see = lambda h: oklab([clamp(sum(k * v for k, v in zip(r, linear(h)))) for r in mat])
        for a, b in ((TEAL, YELLOW), (TEAL, RED), (YELLOW, RED)):
            if (d := math.dist(see(a), see(b))) < 0.045:
                bad.append(f"{kind} {a}/{b}: {d:.3f} < 0.045")
    return bad


if __name__ == "__main__":
    if bad := check():
        sys.exit("\n".join(bad))
    path = ROOT / "src/ui/theme.blood"
    path.write_text(apply(path.read_text()))
