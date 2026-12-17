import json
import math
import os
import random
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

OUTPUT = "metrics.garden.svg"

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

W, H = 960, 450
HORIZON = 185              # where the lake meets the mountains
# Isometric lotus bed: one column per week, one row per weekday.
OX, OY = 116, 165
CX, CY = 15.2, 3.5         # step for one week
RX, RY = -11.0, 7.0        # step for one weekday
FONT = "Segoe UI,Verdana,sans-serif"


# ----------------------------------------------------------------- data

def fetch_days(start, today):
    variables = {
        "login": os.environ["GITHUB_USERNAME"],
        "from": start.isoformat() + "T00:00:00Z",
        "to": today.isoformat() + "T23:59:59Z",
    }
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Content-Type": "application/json",
            "User-Agent": "contribution-garden",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read())
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))
    weeks = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {
        date.fromisoformat(d["date"]): d["contributionCount"]
        for week in weeks
        for d in week["contributionDays"]
    }


def demo_days(start, today):
    rng = random.Random(7)
    days = {}
    for i in range((today - start).days + 1):
        days[start + timedelta(i)] = (
            rng.choice([1, 1, 2, 3, 4, 6, 9, 14]) if rng.random() < 0.55 else 0
        )
    for i in range(12):
        days[today - timedelta(i)] = rng.randint(1, 8)
    return days


def streaks(days, today):
    longest = run = 0
    for day in sorted(days):
        run = run + 1 if days[day] else 0
        longest = max(longest, run)
    current = 0
    # A quiet "today" does not break the streak: the day is not over yet.
    day = today if days.get(today) else today - timedelta(1)
    while days.get(day):
        current += 1
        day -= timedelta(1)
    return current, longest


# -------------------------------------------------------------- helpers

def point(col, row):
    return OX + col * CX + row * RX, OY + col * CY + row * RY


def polygon(points, fill, extra=""):
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polygon points="{path}" fill="{fill}" {extra}/>'


def text(x, y, content, size=11, fill="#245c5a", extra=""):
    return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" {extra}>{content}</text>'


def motion_path(fn, n=90):
    pts = [fn(2 * math.pi * i / n) for i in range(n)]
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + "Z"


# ------------------------------------------------------------- scenery

def mountain_path(rng, base, maxh, count):
    """Pointed, steep-sided karst peaks, a bit lower on the left so the title stays clear."""
    w = (W + 80) / count
    x = -40.0
    prev = base
    d = f"M-40 {base + 14:.0f}L-40 {base:.1f}"
    for _ in range(count):
        px = x + w * rng.uniform(0.35, 0.65)
        h = maxh * rng.uniform(0.45, 1.0) * (0.5 + 0.5 * min(1, (px + 40) / 520))
        py = base - h
        nx = x + w
        nv = base - rng.uniform(0, 0.12) * maxh
        d += f"Q{px - 0.1 * w:.1f} {prev - 0.12 * h:.1f} {px:.1f} {py:.1f}"
        d += f"Q{px + 0.1 * w:.1f} {nv - 0.12 * h:.1f} {nx:.1f} {nv:.1f}"
        x, prev = nx, nv
    return d + f"L{W + 40} {base + 14:.0f}Z"


def pad(rx, ry, rng):
    """A round green lily pad with the little notch, drawn at (0, 0)."""
    a = rng.uniform(0, 2 * math.pi)
    b = a + 0.38
    x1, y1 = rx * math.cos(a), ry * math.sin(a)
    x2, y2 = rx * math.cos(b), ry * math.sin(b)
    green = rng.choice(["#3f9d63", "#46a86b", "#389259", "#4fb072"])
    d = f"M0 0L{x1:.1f} {y1:.1f}A{rx:.1f} {ry:.1f} 0 1 0 {x2:.1f} {y2:.1f}Z"
    veins = "".join(
        f"M0 0L{rx * .8 * math.cos(t):.1f} {ry * .8 * math.sin(t):.1f}"
        for t in [a + 1.2 + k * 0.95 for k in range(6)]
    )
    return (
        f'<path d="{d}" fill="{green}" stroke="#2c7a4b" stroke-width=".6" stroke-opacity=".6"/>'
        f'<ellipse cx="{-rx * .2:.1f}" cy="{-ry * .25:.1f}" rx="{rx * .55:.1f}" ry="{ry * .45:.1f}" fill="#d4f7c5" fill-opacity=".22"/>'
        f'<path d="{veins}" stroke="#d9f5cf" stroke-opacity=".3" stroke-width=".5" fill="none"/>'
    )


def petal(length, width, angle, fill):
    l, w = length, width
    d = (
        f"M0 0C{-w:.1f} {-.3 * l:.1f} {-.75 * w:.1f} {-.85 * l:.1f} 0 {-l:.1f}"
        f"C{.75 * w:.1f} {-.85 * l:.1f} {w:.1f} {-.3 * l:.1f} 0 0Z"
    )
    return (
        f'<path d="{d}" fill="url(#{fill})" stroke="#e86a9a" stroke-opacity=".3" '
        f'stroke-width=".5" transform="rotate({angle:.1f})"/>'
    )


def lotus(level, rng):
    """A lotus rising from a pad at (0, 0). Level 1 bud, 2 half-open, 3 bloom, 4 radiant."""
    fill = rng.choice(["petalPink", "petalPink", "petalBlush", "petalLilac"])
    if level == 1:
        stem = 9
        petals = [(9, 3.2, -16), (9, 3.2, 16), (10.5, 3.6, 0)]
    elif level == 2:
        stem = 12
        petals = [(11, 4, -40), (11, 4, 40), (12, 4.4, -18), (12, 4.4, 18), (13.5, 4.8, 0)]
    elif level == 3:
        stem = 13
        petals = [(12, 4.4, -80), (12, 4.4, 80), (13, 4.6, -58), (13, 4.6, 58),
                  (14.5, 5, -34), (14.5, 5, 34), (15.5, 5.2, -12), (15.5, 5.2, 12),
                  (16.5, 5.4, 0)]
    else:
        stem = 14
        petals = [(13, 4.6, -100), (13, 4.6, 100), (14.5, 5, -78), (14.5, 5, 78),
                  (16, 5.2, -55), (16, 5.2, 55), (17.5, 5.6, -32), (17.5, 5.6, 32),
                  (18.5, 5.8, -12), (18.5, 5.8, 12), (19.5, 6, 0)]

    parts = []
    if level == 4:
        parts.append(f'<circle class="pulse" cx="0" cy="{-stem - 6}" r="26" fill="url(#glow)"/>')
    parts.append(
        f'<path d="M0 0Q{rng.uniform(-2, 2):.1f} {-stem / 2:.1f} 0 {-stem}" '
        'stroke="#4f9d63" stroke-width="1.6" fill="none"/>'
    )
    bloom = "".join(
        petal(l * rng.uniform(.94, 1.06), w, a + rng.uniform(-3, 3), fill) for l, w, a in petals
    )
    if level >= 3:
        bloom += '<circle cx="0" cy="-5" r="2.2" fill="#ffd43b"/><circle cx="0" cy="-5" r="1" fill="#fff3bf"/>'
    parts.append(f'<g transform="translate(0 {-stem})">{bloom}</g>')
    return "".join(parts)


def koi(base, patch, fin, scale=1.0):
    """A koi facing +x, seen from above. The tail wiggles."""
    return (
        f'<g transform="scale({scale})">'
        f'<g fill="{fin}" fill-opacity=".8">'
        '<g><animateTransform attributeName="transform" type="rotate" '
        'values="-16 -12 0;16 -12 0;-16 -12 0" dur="1.3s" repeatCount="indefinite"/>'
        '<path d="M-12 0C-17 -3 -22 -4 -28 -9C-25 -3 -25 3 -28 9C-22 4 -17 3 -12 0Z"/></g>'
        '<ellipse cx="5" cy="-5" rx="5" ry="1.8" transform="rotate(-30 5 -5)"/>'
        '<ellipse cx="5" cy="5" rx="5" ry="1.8" transform="rotate(30 5 5)"/></g>'
        f'<path d="M15 0C11 -5 2 -6.5 -6 -4C-10 -3 -12 -1.5 -13 0C-12 1.5 -10 3 -6 4C2 6.5 11 5 15 0Z" fill="{base}"/>'
        f'<ellipse cx="3" cy="-1.5" rx="5" ry="2.8" fill="{patch}" fill-opacity=".9"/>'
        f'<ellipse cx="-6" cy="1.8" rx="3.2" ry="1.8" fill="{patch}" fill-opacity=".85"/>'
        '<circle cx="11" cy="-1.8" r=".9" fill="#222"/><circle cx="11" cy="1.8" r=".9" fill="#222"/></g>'
    )


def dragonfly(colour):
    return (
        f'<g class="wing" fill="#fff" fill-opacity=".55" stroke="{colour}" stroke-width=".5" stroke-opacity=".8">'
        '<ellipse cx="-7" cy="-3.2" rx="7" ry="2" transform="rotate(-8 -7 -3.2)"/>'
        '<ellipse cx="7" cy="-3.2" rx="7" ry="2" transform="rotate(8 7 -3.2)"/>'
        '<ellipse cx="-6.5" cy="0" rx="6.5" ry="2" transform="rotate(8 -6.5 0)"/>'
        '<ellipse cx="6.5" cy="0" rx="6.5" ry="2" transform="rotate(-8 6.5 0)"/></g>'
        f'<path d="M0 -4V13" stroke="{colour}" stroke-width="1.7" stroke-linecap="round"/>'
        f'<circle cy="-5.5" r="2" fill="{colour}"/>'
        '<circle cx="-1.1" cy="-6.2" r=".7" fill="#fff"/><circle cx="1.1" cy="-6.2" r=".7" fill="#fff"/>'
    )


def boat():
    """A little sampan with a bamboo canopy, a boatman and a glowing lantern."""
    return (
        '<g transform="rotate(10)"><g class="bob">'
        '<ellipse cx="0" cy="3" rx="34" ry="5" fill="#0a4f5a" fill-opacity=".22"/>'
        '<ellipse class="ripple" cx="0" cy="3" rx="30" ry="5" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width=".9"/>'
        '<ellipse class="ripple" cx="0" cy="3" rx="30" ry="5" fill="none" stroke="#fff" stroke-opacity=".7" '
        'stroke-width=".9" style="animation-delay:-2.5s"/>'
        '<path d="M-23 -6V-17" stroke="#2f3e46" stroke-width="3.2" stroke-linecap="round"/>'
        '<path d="M-29 -17L-23 -25L-17 -17Z" fill="#e9c46a"/>'
        '<path d="M-23 -14L-37 8" stroke="#7a5230" stroke-width="1.3" stroke-linecap="round"/>'
        '<path d="M-13 -6Q0 -26 13 -6Z" fill="#e3c27a" stroke="#a9843b" stroke-width=".8"/>'
        '<path d="M-6 -7Q-3 -18 0 -20M6 -7Q3 -18 0 -20" stroke="#a9843b" stroke-width=".6" fill="none"/>'
        '<path d="M-32 -8Q-26 4 0 4Q26 4 32 -8Q0 -3 -32 -8Z" fill="#a0613a" stroke="#6b3a1f" stroke-width=".8"/>'
        '<path d="M-28 -5Q0 0 28 -5" stroke="#d9a066" stroke-width="1" fill="none" stroke-opacity=".8"/>'
        '<path d="M28 -6V-17" stroke="#6b3a1f" stroke-width=".9"/>'
        '<circle class="pulse" cx="28" cy="-15" r="16" fill="url(#lantern)"/>'
        '<circle cx="28" cy="-15" r="3" fill="#ff5a4f"/></g></g>'
    )


# ------------------------------------------------------------- render

CSS = (
    ".grow{animation:grow .9s cubic-bezier(.3,1.4,.5,1) both;transform-box:fill-box;transform-origin:50% 100%}"
    ".sway{animation:sway 5s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 100%}"
    ".ripple{animation:ripple 5s ease-out infinite;transform-box:fill-box;transform-origin:50% 50%}"
    ".pulse{animation:pulse 3.5s ease-in-out infinite alternate}"
    ".shimmer{animation:shimmer 4s ease-in-out infinite alternate}"
    ".mist{animation:mist 40s ease-in-out infinite alternate}"
    ".cloud{animation:drift linear infinite}"
    ".fly{animation:fly 7s ease-in-out infinite alternate}"
    ".wing{animation:flap .09s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 50%}"
    ".petal{animation:fall linear infinite}"
    ".mote{animation:mote 4s ease-in-out infinite alternate}"
    ".bob{animation:bob 3.2s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 100%}"
    "@keyframes grow{from{transform:scale(0)}to{transform:scale(1)}}"
    "@keyframes sway{from{transform:rotate(-3deg)}to{transform:rotate(3deg)}}"
    "@keyframes ripple{0%{transform:scale(.7);opacity:0}20%{opacity:.8}100%{transform:scale(1.9);opacity:0}}"
    "@keyframes pulse{from{opacity:.55}to{opacity:1}}"
    "@keyframes shimmer{from{opacity:.05}to{opacity:.5}}"
    "@keyframes mist{from{transform:translateX(-50px)}to{transform:translateX(50px)}}"
    "@keyframes drift{from{transform:translateX(-140px)}to{transform:translateX(1100px)}}"
    "@keyframes fly{0%{transform:translate(-30px,0)}33%{transform:translate(5px,-24px)}"
    "66%{transform:translate(25px,4px)}100%{transform:translate(50px,-16px)}}"
    "@keyframes flap{from{transform:scaleX(1)}to{transform:scaleX(.25)}}"
    "@keyframes fall{0%{transform:translate(0,0) rotate(0);opacity:0}15%,75%{opacity:1}"
    "100%{transform:translate(70px,160px) rotate(540deg);opacity:0}}"
    "@keyframes mote{from{opacity:.1;transform:translate(0,0)}to{opacity:.95;transform:translate(8px,-14px)}}"
    "@keyframes bob{from{transform:translateY(-1px) rotate(-1.2deg)}to{transform:translateY(1.2px) rotate(1.2deg)}}"
    "@media (prefers-reduced-motion:reduce){.grow,.sway,.ripple,.pulse,.shimmer,.mist,.cloud,.fly,.wing,.petal,.mote,.bob{animation:none}}"
)

DEFS = (
    '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#a8d0ec"/><stop offset=".45" stop-color="#dfe3f6"/>'
    '<stop offset=".8" stop-color="#fbe6dc"/><stop offset="1" stop-color="#fff1d6"/></linearGradient>'
    '<linearGradient id="lake" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#d9f1f2"/><stop offset=".35" stop-color="#9fdad9"/>'
    '<stop offset="1" stop-color="#73bfc6"/></linearGradient>'
    '<linearGradient id="mist" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".75"/>'
    '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    '<linearGradient id="petalPink" x1="0" y1="1" x2="0" y2="0">'
    '<stop offset="0" stop-color="#fff"/><stop offset=".45" stop-color="#ffd3e3"/><stop offset="1" stop-color="#f06292"/></linearGradient>'
    '<linearGradient id="petalBlush" x1="0" y1="1" x2="0" y2="0">'
    '<stop offset="0" stop-color="#fff"/><stop offset=".6" stop-color="#fff3f8"/><stop offset="1" stop-color="#ffbfd6"/></linearGradient>'
    '<linearGradient id="petalLilac" x1="0" y1="1" x2="0" y2="0">'
    '<stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#f0e4ff"/><stop offset="1" stop-color="#b794f6"/></linearGradient>'
    '<radialGradient id="glow"><stop offset="0" stop-color="#fff" stop-opacity=".85"/>'
    '<stop offset=".45" stop-color="#ffc2dc" stop-opacity=".35"/><stop offset="1" stop-color="#ffc2dc" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="mote"><stop offset="0" stop-color="#fffbe0" stop-opacity="1"/>'
    '<stop offset="1" stop-color="#fffbe0" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="lantern"><stop offset="0" stop-color="#ffd27a" stop-opacity=".9"/>'
    '<stop offset="1" stop-color="#ff8a3d" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="moon"><stop offset="0" stop-color="#fffdf0"/><stop offset="1" stop-color="#ffe9a8"/></radialGradient>'
    '<radialGradient id="moonGlow"><stop offset="0" stop-color="#fff6cf" stop-opacity=".7"/>'
    '<stop offset="1" stop-color="#fff6cf" stop-opacity="0"/></radialGradient>'
    f'<clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
    f'<clipPath id="lakeclip"><rect y="{HORIZON}" width="{W}" height="{H - HORIZON}"/></clipPath>'
)


def render(days, start, today):
    total = sum(days.values())
    active = sum(1 for c in days.values() if c)
    current, longest = streaks(days, today)
    best = max(days.values(), default=0)

    # Levels follow your own activity, so a quiet year still grows lotuses.
    ranked = sorted(c for c in days.values() if c)
    cuts = [ranked[int(len(ranked) * q)] for q in (0.35, 0.65, 0.85)] if ranked else [1, 2, 3]

    def level(count):
        return 0 if not count else 1 + sum(count > cut for cut in cuts)

    first_sunday = start - timedelta((start.weekday() + 1) % 7)
    weeks = (today - first_sunday).days // 7 + 1

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="Lotus pond: {total} contributions in the last year">',
        f"<style>{CSS}</style>",
        f"<defs>{DEFS}</defs>",
        '<g clip-path="url(#card)">',
        f'<rect width="{W}" height="{HORIZON + 30}" fill="url(#sky)"/>',
    ]

    rng = random.Random(42)

    # Pearl moon with a breathing halo
    out.append(
        '<circle class="pulse" cx="868" cy="64" r="110" fill="url(#moonGlow)"/>'
        '<circle cx="868" cy="64" r="21" fill="url(#moon)"/>'
        '<circle cx="868" cy="64" r="34" fill="none" stroke="#fff" stroke-opacity=".5"/>'
    )

    # Slow, soft clouds
    for y, scale, secs, delay in [(78, 1.0, 55, 5), (112, .7, 70, 30), (148, .55, 85, 55), (68, .5, 62, 40)]:
        out.append(
            f'<g class="cloud" style="animation-duration:{secs}s;animation-delay:-{delay}s">'
            f'<g transform="translate(0 {y}) scale({scale})" fill="#fff" opacity=".6">'
            '<circle cx="25" cy="10" r="15"/><circle cx="46" cy="2" r="21"/><circle cx="70" cy="11" r="14"/>'
            '<rect x="12" y="10" width="72" height="15" rx="7.5"/></g></g>'
        )

    # Layered blue mountains with drifting mist between them
    mrng = random.Random(11)
    layers = [
        ("#d3e3f0", .85, HORIZON - 6, 100, 6),
        ("#b7d0e4", .90, HORIZON - 3, 82, 8),
        ("#97b9d3", .92, HORIZON, 60, 9),
        ("#7aa3c2", .95, HORIZON + 3, 38, 11),
    ]
    mountain_paths = []
    for i, (colour, opacity, base, maxh, count) in enumerate(layers):
        p = f'<path d="{mountain_path(mrng, base, maxh, count)}" fill="{colour}" fill-opacity="{opacity}"/>'
        mountain_paths.append(p)
        out.append(p)
        out.append(
            f'<rect class="mist" x="-120" y="{base - 12}" width="{W + 240}" height="40" fill="url(#mist)" '
            f'style="animation-duration:{34 + i * 9}s;animation-delay:-{i * 7}s"/>'
        )

    # The lake, with the mountains faintly reflected in it
    out.append(f'<rect y="{HORIZON}" width="{W}" height="{H - HORIZON}" fill="url(#lake)"/>')
    out.append(
        '<g clip-path="url(#lakeclip)"><g opacity=".13" '
        f'transform="translate(0 {2 * HORIZON}) scale(1 -1)">{"".join(mountain_paths)}</g></g>'
    )
    out.append(f'<rect x="0" y="{HORIZON - 14}" width="{W}" height="30" fill="url(#mist)"/>')

    for _ in range(16):
        out.append(
            f'<ellipse class="shimmer" cx="{rng.uniform(20, 940):.0f}" cy="{rng.uniform(CY + HORIZON + 8, 415):.0f}" '
            f'rx="{rng.uniform(18, 60):.0f}" ry="1.2" fill="#fff" opacity=".3" '
            f'style="animation-duration:{rng.uniform(3, 6):.1f}s;animation-delay:-{rng.uniform(0, 6):.1f}s"/>'
        )

    # A soft luminous bed under the lotuses
    bed = [point(0, 0), point(weeks, 0), point(weeks, 7), point(0, 7)]
    out.append(
        polygon(bed, "#e0fff6", 'fill-opacity=".16" stroke="#e0fff6" stroke-opacity=".10" '
                                'stroke-width="30" stroke-linejoin="round"')
    )

    # Koi swimming underwater (a veil of water is laid over them afterwards)
    def grid_fn(c0, ac, r0, ar, k, ph):
        return lambda t: point(weeks * (c0 + ac * math.cos(t) + .03 * math.cos(3 * t + ph)),
                               r0 + ar * math.sin(k * t + ph))

    def lake_fn(cx, cy, rx, ry, k, ph):
        return lambda t: (cx + rx * math.cos(t) + 10 * math.cos(3 * t + ph), cy + ry * math.sin(k * t + ph))

    ORANGE = ("#fff1e0", "#ff6b2c", "#ffd9b0")
    GOLD = ("#ffd166", "#f4a100", "#ffe7a3")
    RED = ("#ffffff", "#e03131", "#ffe3e3")
    SUMI = ("#f8f9fa", "#343a40", "#e9ecef")
    fish = [
        (grid_fn(.50, .42, 3.5, 2.8, 1, 0.0), 70, 0, .95, ORANGE),
        (grid_fn(.45, .38, 3.5, 2.6, 2, 1.5), 85, 20, .85, GOLD),
        (grid_fn(.55, .30, 3.5, 2.7, 1, 3.1), 60, 35, .90, RED),
        (lake_fn(300, 350, 150, 28, 1, 0.5), 75, 10, 1.25, ORANGE),
        (lake_fn(700, 372, 120, 9, 1, 2.0), 90, 45, 1.05, SUMI),
        (lake_fn(640, 228, 95, 14, 1, 4.0), 80, 25, .70, GOLD),
    ]
    for fn, dur, offset, scale, (base, patch, fin) in fish:
        out.append(
            f'<g><animateMotion dur="{dur}s" begin="-{offset}s" repeatCount="indefinite" rotate="auto" '
            f'path="{motion_path(fn)}"/>{koi(base, patch, fin, scale)}</g>'
        )
    out.append(f'<rect y="{HORIZON}" width="{W}" height="{H - HORIZON}" fill="#4db6c4" fill-opacity=".16"/>')

    # Lily pads on every day, lotuses on the active ones, drawn back to front
    items = []
    for col in range(weeks):
        for row in range(7):
            day = first_sunday + timedelta(col * 7 + row)
            if day not in days:
                continue
            seeded = random.Random(day.toordinal())
            x, y = point(col + 0.5, row + 0.5)
            items.append((y, x + seeded.uniform(-2.5, 2.5), level(days[day]), day))

    for y, x, lvl, day in sorted(items):
        seeded = random.Random(day.toordinal())
        rx = (7.6 if lvl == 0 else 9.6) + seeded.uniform(-.8, 1.0)
        ry = rx * .52
        ripple = ""
        if lvl == 4:
            ripple = (
                f'<ellipse class="ripple" rx="{rx + 2:.1f}" ry="{ry + 1:.1f}" fill="none" stroke="#fff" '
                f'stroke-opacity=".6" stroke-width=".8" style="animation-delay:-{seeded.uniform(0, 5):.1f}s"/>'
            )
        plant = ""
        if lvl:
            plant = (
                f'<g class="sway" style="animation-delay:-{seeded.uniform(0, 5):.1f}s">'
                f'{lotus(lvl, seeded)}</g>'
            )
        out.append(
            f'<g transform="translate({x:.1f} {y:.1f})">'
            f'<g class="grow" style="animation-delay:{(day - start).days * .007:.2f}s">'
            f'{ripple}{pad(rx, ry, seeded)}{plant}</g></g>'
        )

    # A little boat drifting slowly back and forth across the open water
    out.append(
        '<g><animateMotion dur="80s" repeatCount="indefinite" path="M110 283L480 372" '
        'calcMode="spline" keyPoints="0;1;0" keyTimes="0;.5;1" keySplines=".45 0 .55 1;.45 0 .55 1"/>'
        f'{boat()}</g>'
    )

    # Month labels along the front edge
    last_col = -4
    for col in range(weeks):
        week = [first_sunday + timedelta(col * 7 + r) for r in range(7)]
        firsts = [d for d in week if d.day == 1 and d in days]
        if firsts and col - last_col >= 3:
            x, y = point(col + 0.5, 7)
            out.append(text(f"{x:.0f}", f"{y + 20:.0f}", firsts[0].strftime("%b"), 10,
                            "#1f5558", 'text-anchor="middle"'))
            last_col = col

    # Dragonflies: one for each day of the current streak (up to 20)
    for i in range(min(current, 20)):
        x, y = point(rng.uniform(3, weeks - 4), rng.uniform(0, 7))
        colour = rng.choice(["#22b8cf", "#7048e8", "#f06595", "#fab005", "#20c997"])
        out.append(
            f'<g transform="translate({x:.0f} {y - rng.uniform(26, 62):.0f})">'
            f'<g class="fly" style="animation-delay:-{rng.uniform(0, 14):.1f}s;'
            f'animation-duration:{rng.uniform(5, 9):.1f}s">'
            f'{dragonfly(colour)}</g></g>'
        )

    # Drifting petals and floating lights
    for _ in range(14):
        secs = rng.uniform(9, 16)
        out.append(
            f'<g transform="translate({rng.uniform(0, W - 100):.0f} {rng.uniform(80, 230):.0f})">'
            f'<ellipse class="petal" rx="4" ry="2.4" fill="#ffb7d1" opacity="0" '
            f'style="animation-duration:{secs:.1f}s;animation-delay:-{rng.uniform(0, secs):.1f}s"/></g>'
        )
    for _ in range(24):
        out.append(
            f'<circle class="mote" cx="{rng.uniform(30, 930):.0f}" cy="{rng.uniform(190, 400):.0f}" r="5" '
            f'fill="url(#mote)" style="animation-duration:{rng.uniform(3, 6):.1f}s;'
            f'animation-delay:-{rng.uniform(0, 6):.1f}s"/>'
        )

    # Header and stats
    out.append(text(32, 42, "MY LOTUS POND", 21, "#14485a", 'font-weight="700" letter-spacing="1"'))
    out.append(text(33, 62, "Every commit, a lotus in bloom.", 12))
    stats = [
        (f"{total:,}", "contributions"),
        (active, "active days"),
        (current, "day streak"),
        (longest, "longest streak"),
        (best, "best day"),
    ]
    for i, (value, label) in enumerate(stats):
        x = 390 + i * 96
        out.append(text(x, 43, value, 20, "#c2255c", 'font-weight="700" text-anchor="middle"'))
        out.append(text(x, 60, label, 10, extra='text-anchor="middle"'))

    # Legend
    for i, label in enumerate(["bud", "half-open", "bloom", "radiant"]):
        x = 48 + i * 76
        lrng = random.Random(3)
        out.append(f'<g transform="translate({x} 398)">{pad(8, 4.2, lrng)}{lotus(i + 1, lrng)}</g>')
        out.append(text(x, 416, label, 10, "#1f4d4f", 'text-anchor="middle"'))
    out.append(text(32, 438, "Quiet day → busy day   ·   Dragonflies = current streak", 10, "#1f4d4f"))
    out.append(text(928, 438, f"Last 365 days · updated {today:%d %b %Y}", 10, "#1f4d4f", 'text-anchor="end"'))
    out.append("</g></svg>")
    return "\n".join(out)


def main():
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=364)
    demo = "--demo" in sys.argv
    source = (demo_days if demo else fetch_days)(start, today)
    days = {d: c for d, c in source.items() if start <= d <= today}
    with open(OUTPUT, "w", encoding="utf-8") as file:
        file.write(render(days, start, today))
    print(f"Generated {OUTPUT}: {sum(days.values())} contributions.")


if __name__ == "__main__":
    main()
