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

W, H = 960, 480
HORIZON = 206              # where the lake meets the mountains
# The lotus bed: one column per week, one row per weekday (a gentle diagonal band).
OX, OY = 84, 232
CX, CY = 15.8, 2.2         # step for one week
RX, RY = -8.5, 8.2         # step for one weekday
FONT = "Segoe UI,Verdana,sans-serif"
INK = "#1d4a50"
SPLINES = ";".join([".45 0 .55 1"] * 5)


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


def text(x, y, content, size=11, fill=INK, extra=""):
    return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" {extra}>{content}</text>'


def smooth_loop(pts):
    """A smooth closed curve through the points (Catmull-Rom as cubic beziers)."""
    n = len(pts)
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f"C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}"
    return d + "Z"


def ellipse_loop(cx, cy, rx, ry, rng, wobble=0.1, n=8, phase=0.0):
    pts = []
    for k in range(n):
        a = phase + 2 * math.pi * k / n
        pts.append((
            cx + rx * math.cos(a) * (1 + rng.uniform(-wobble, wobble)),
            cy + ry * math.sin(a) * (1 + rng.uniform(-wobble, wobble)),
        ))
    return smooth_loop(pts)


# ------------------------------------------------------------ mountains

def peak(x, h, w, b):
    """A steep, rounded karst tower. Returns (silhouette, rim-light edge, shadow crease)."""
    top = b - h
    lt, rt = x - w, x + w
    left = (f"C{lt + w * .35:.1f} {b - h * .08:.1f} {x - w * .34:.1f} {top + h * .28:.1f} "
            f"{x - w * .07:.1f} {top + h * .04:.1f}")
    cap = f"Q{x:.1f} {top - h * .015:.1f} {x + w * .07:.1f} {top + h * .04:.1f}"
    right = (f"C{x + w * .30:.1f} {top + h * .28:.1f} {rt - w * .3:.1f} {b - h * .1:.1f} "
             f"{rt:.1f} {b:.1f}")
    shape = f"M{lt:.1f} {b + 10:.1f}L{lt:.1f} {b:.1f}{left}{cap}{right}L{rt:.1f} {b + 10:.1f}Z"
    rim = f"M{x + w * .07:.1f} {top + h * .04:.1f}{right}"
    crease = (f"M{x - w * .05:.1f} {top + h * .1:.1f}C{x - w * .2:.1f} {top + h * .35:.1f} "
              f"{x - w * .28:.1f} {top + h * .6:.1f} {x - w * .33:.1f} {b - h * .05:.1f}")
    return shape, rim, crease


# base line, colour at the top, colour at the misty foot, peaks as (x, height, half-width)
LAYERS = [
    (200, "#bccfe0", "#eef2f7",
     [(70, 52, 75), (185, 86, 90), (305, 60, 85), (430, 94, 100), (560, 58, 85), (655, 76, 80), (925, 68, 90)]),
    (205, "#9db8cd", "#e6eef3",
     [(30, 62, 70), (150, 60, 75), (250, 88, 72), (380, 54, 80), (510, 72, 75), (610, 46, 70),
      (790, 30, 95), (900, 54, 80)]),
    (207, "#5f8ba1", "#d9e9ec",
     [(40, 102, 64), (130, 62, 55), (330, 38, 75), (860, 68, 62), (940, 92, 52)]),
]


def pagoda(x, y, s, fill):
    parts = []
    for i in range(3):
        w = 5.2 - i * 1.0
        yy = -i * 7.0
        parts.append(f'<rect x="{-w * .55:.1f}" y="{yy - 6.2:.1f}" width="{w * 1.1:.1f}" height="6.2"/>')
        parts.append(
            f'<path d="M{-w - 2.4:.1f} {yy - 6.2:.1f}Q{-w:.1f} {yy - 7.4:.1f} {-w * .55:.1f} {yy - 9:.1f}'
            f'L{w * .55:.1f} {yy - 9:.1f}Q{w:.1f} {yy - 7.4:.1f} {w + 2.4:.1f} {yy - 6.2:.1f}Z"/>'
        )
    parts.append('<path d="M0 -23V-29" stroke-width="1" stroke="' + fill + '"/>')
    return f'<g transform="translate({x} {y}) scale({s})" fill="{fill}" fill-opacity=".8">{"".join(parts)}</g>'


# ---------------------------------------------------------- lotus, leaf

def petal(l, ang, grad, wf=.46):
    """One pointed lotus petal, base at (0, 0), tip up, rotated by ang."""
    w = l * wf
    d = (f"M0 0C{-w:.1f} {-.22 * l:.1f} {-1.02 * w:.1f} {-.68 * l:.1f} 0 {-l:.1f}"
         f"C{1.02 * w:.1f} {-.68 * l:.1f} {w:.1f} {-.22 * l:.1f} 0 0Z")
    veins = (f"M0 {-.06 * l:.1f}V{-.86 * l:.1f}"
             f"M0 {-.1 * l:.1f}Q{-.2 * l:.1f} {-.45 * l:.1f} {-.1 * l:.1f} {-.72 * l:.1f}"
             f"M0 {-.1 * l:.1f}Q{.2 * l:.1f} {-.45 * l:.1f} {.1 * l:.1f} {-.72 * l:.1f}")
    return (
        f'<g transform="rotate({ang})">'
        f'<path d="{d}" fill="url(#lotus{grad})" stroke="#d6537f" stroke-opacity=".32" stroke-width=".5"/>'
        f'<path d="{veins}" fill="none" stroke="#fff" stroke-opacity=".4" stroke-width=".4"/></g>'
    )


def pod(m):
    """Golden stamens around a pale seed pod."""
    y = -9 * m
    stamens = "".join(
        f'<path d="M{x * .9 * m:.1f} {y:.1f}L{x * 1.5 * m:.1f} {y - 4.2 * m:.1f}"/>' for x in (-3, -2, -1, 0, 1, 2, 3)
    )
    return (
        f'<g stroke="#ffc928" stroke-width="{.9 * m:.1f}" stroke-linecap="round" fill="none">{stamens}</g>'
        f'<path d="M{-2.6 * m:.1f} {y + 3 * m:.1f}L{-3.4 * m:.1f} {y:.1f}L{3.4 * m:.1f} {y:.1f}'
        f'L{2.6 * m:.1f} {y + 3 * m:.1f}Z" fill="#b5b83f"/>'
        f'<ellipse cx="0" cy="{y:.1f}" rx="{3.4 * m:.1f}" ry="{1.5 * m:.1f}" fill="#e6df6a"/>'
        f'<circle cx="{-1.2 * m:.1f}" cy="{y:.1f}" r=".4" fill="#8f8a2c"/>'
        f'<circle cx="{1.2 * m:.1f}" cy="{y:.1f}" r=".4" fill="#8f8a2c"/>'
        f'<circle cx="0" cy="{y + .5 * m:.1f}" r=".4" fill="#8f8a2c"/>'
    )


def lotus_def(level, grad):
    """Level 1 bud, 2 half-open, 3 open bloom, 4 radiant bloom. Base at (0, 0)."""
    m = 1.18 if level == 4 else 1.0
    stem = (11, 13, 14, 15)[level - 1]

    def P(l, a, wf=.46):
        return petal(l * m, a, grad, wf)

    glow = core = ""
    if level == 1:
        back = [P(9.5, -17, .42), P(9.5, 17, .42), P(11.5, -8, .42), P(11.5, 8, .42)]
        front = [P(13, 0, .42)]
    elif level == 2:
        back = [P(13, -44), P(13, 44), P(14.5, -26), P(14.5, 26)]
        front = [P(15, -12), P(15, 12), P(16.5, 0)]
    else:
        outer = [P(12, -92), P(12, 92), P(14, -74), P(14, 74)] if level == 4 else []
        back = outer + [
            P(13, -80), P(13, 80), P(15.5, -60), P(15.5, 60), P(17.5, -38), P(17.5, 38),
            P(19, -18), P(19, 18), P(20, 0),
        ]
        front = [P(10, -62), P(10, 62), P(11.5, -36), P(11.5, 36), P(9, 0)]
        core = pod(m)
    if level == 4:
        glow = f'<circle class="pulse" cy="{-9 * m:.1f}" r="30" fill="url(#glow)"/>'
    back_svg, front_svg = "".join(back), "".join(front)
    return (
        f'<g id="lotus{level}{grad}">'
        f'<path d="M0 0Q1.4 {-stem / 2:.1f} 0 {-stem}" stroke="#4e9a62" stroke-width="1.6" fill="none"/>'
        f'<g transform="translate(0 {-stem})">{glow}{back_svg}{core}{front_svg}</g></g>'
    )


def leaf_def(name, c0, c1, c2):
    """A round lotus leaf lying on the water, with radial veins."""
    veins = "".join(
        f"M0 0L{9.1 * math.cos(a):.1f} {4.7 * math.sin(a):.1f}"
        for a in (2 * math.pi * k / 11 for k in range(11))
    )
    return (
        f'<radialGradient id="{name}Grad" cx=".42" cy=".38" r=".75"><stop offset="0" stop-color="{c0}"/>'
        f'<stop offset=".6" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></radialGradient>'
        f'<g id="{name}">'
        '<ellipse cx="1.2" cy="2.2" rx="10" ry="5.2" fill="#0b5560" fill-opacity=".14"/>'
        f'<ellipse rx="10" ry="5.2" fill="url(#{name}Grad)" stroke="#2f7d52" stroke-opacity=".45" stroke-width=".6"/>'
        '<ellipse cx="-1.8" cy="-1.2" rx="6" ry="2.4" fill="#eaffd9" fill-opacity=".18"/>'
        f'<path d="{veins}" stroke="#eaffd9" stroke-opacity=".32" stroke-width=".45" fill="none"/>'
        '<circle r="1" fill="#eaffd9" fill-opacity=".55"/></g>'
    )


# ----------------------------------------------------- koi, dragonfly, boat

def koi(base, patch, fin, scale=1.0):
    """A koi seen from above, facing +x. The tail wiggles."""
    return (
        f'<g transform="scale({scale})">'
        f'<g fill="{fin}" fill-opacity=".8">'
        '<g><animateTransform attributeName="transform" type="rotate" '
        'values="-16 -12 0;16 -12 0;-16 -12 0" dur="1.3s" repeatCount="indefinite"/>'
        '<path d="M-12 0C-17 -3 -22 -4 -28 -9C-25 -3 -25 3 -28 9C-22 4 -17 3 -12 0Z"/></g>'
        '<ellipse cx="5" cy="-5" rx="5" ry="1.8" transform="rotate(-30 5 -5)"/>'
        '<ellipse cx="5" cy="5" rx="5" ry="1.8" transform="rotate(30 5 5)"/></g>'
        f'<path d="M15 0C11 -5 2 -6.5 -6 -4C-10 -3 -12 -1.5 -13 0C-12 1.5 -10 3 -6 4C2 6.5 11 5 15 0Z" fill="{base}"/>'
        f'<ellipse cx="3" cy="-1.5" rx="5" ry="2.8" fill="{patch}" fill-opacity=".92"/>'
        f'<ellipse cx="-6" cy="1.8" rx="3.2" ry="1.8" fill="{patch}" fill-opacity=".85"/>'
        '<circle cx="11" cy="-1.8" r=".9" fill="#222"/><circle cx="11" cy="1.8" r=".9" fill="#222"/></g>'
    )


def dragonfly(body, eye):
    """A dragonfly seen from above, head toward +x, four long wings spread wide."""
    wing = f'fill="#fff" fill-opacity=".5" stroke="{body}" stroke-opacity=".7" stroke-width=".45"'
    pair = (
        f'<path {wing} d="M2 1.4C3.2 5 2.6 10 .6 14C-.2 15.2 -1.8 15 -2.3 13.4C-3 9 -1.6 4.5 -.6 1.4Z"/>'
        f'<path {wing} d="M-.8 1.6C.6 5 .4 10 -2 13.2C-3 14.6 -5 14.2 -5.4 12.4C-5.8 8 -4.4 4 -3.4 1.6Z"/>'
        f'<path d="M1 1.8Q1.4 8 -.4 13M-1.6 2Q-1 8 -3 12.4" stroke="{body}" stroke-opacity=".45" '
        'stroke-width=".3" fill="none"/>'
        f'<path d="M1.1 10.6L.5 13" stroke="{body}" stroke-width="1"/>'
    )
    ticks = "".join(f"M{x} -1V1" for x in (-4, -6.5, -9, -11.5, -14))
    return (
        f'<path d="M-1 -1.15L-17 -.45L-17 .45L-1 1.15Z" fill="{body}"/>'
        f'<path d="{ticks}" stroke="#fff" stroke-opacity=".45" stroke-width=".5"/>'
        f'<g class="wing"><g>{pair}</g><g transform="scale(1 -1)">{pair}</g></g>'
        f'<ellipse cx="1.8" cy="0" rx="3.4" ry="2.4" fill="{body}"/>'
        f'<circle cx="5.6" cy="0" r="1.9" fill="{body}"/>'
        f'<circle cx="6" cy="-1.7" r="1.6" fill="{eye}"/><circle cx="6" cy="1.7" r="1.6" fill="{eye}"/>'
        '<circle cx="6.5" cy="-2.2" r=".5" fill="#fff"/><circle cx="6.5" cy="1.2" r=".5" fill="#fff"/>'
    )


def boat():
    """A little wupeng sampan: arched canopy, boatman with a pole, red lantern at the bow."""
    return (
        '<g class="bob">'
        '<ellipse cx="0" cy="5" rx="38" ry="4" fill="#0a4b55" fill-opacity=".2"/>'
        '<ellipse class="ripple" cx="0" cy="5" rx="34" ry="4.5" fill="none" stroke="#fff" '
        'stroke-opacity=".7" stroke-width=".9"/>'
        '<ellipse class="ripple" cx="0" cy="5" rx="34" ry="4.5" fill="none" stroke="#fff" '
        'stroke-opacity=".7" stroke-width=".9" style="animation-delay:-2.5s"/>'
        '<path d="M-26 -10L-43 9" stroke="#7a5a3a" stroke-width="1.3" stroke-linecap="round"/>'
        '<path d="M-29 -3L-27.6 -14Q-25 -16 -22.4 -14L-21 -3Z" fill="#c0392b"/>'
        '<circle cx="-25" cy="-17.2" r="2.1" fill="#e8c9a0"/>'
        '<path d="M-30 -18.4L-25 -24.4L-20 -18.4Z" fill="#e9c46a"/>'
        '<path d="M-13 -4Q-13 -21 3 -21Q19 -21 19 -4Z" fill="#41525a"/>'
        '<path d="M-6 -4Q-6 -18 3 -20M3 -4V-21M12 -4Q12 -18 3 -20" stroke="#8fa5ab" '
        'stroke-opacity=".5" stroke-width=".6" fill="none"/>'
        '<path d="M31 -6V-17" stroke="#6b3a1f" stroke-width="1"/>'
        '<circle class="pulse" cx="31" cy="-12" r="13" fill="url(#lantern)"/>'
        '<ellipse cx="31" cy="-11" rx="2.6" ry="3.2" fill="#e8402f"/>'
        '<path d="M-36 -5Q-30 5 -6 5H6Q30 5 36 -5Q0 -1 -36 -5Z" fill="#5a3b2a"/>'
        '<path d="M-33 -4.2Q0 -.2 33 -4.2" stroke="#d9a35f" stroke-width="1" fill="none"/>'
        '</g>'
    )


# ------------------------------------------------------------- render

CSS = (
    ".grow{animation:grow .9s cubic-bezier(.3,1.4,.5,1) both;transform-box:fill-box;transform-origin:50% 100%}"
    ".sway{animation:sway 6s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 100%}"
    ".ripple{animation:ripple 5s ease-out infinite;transform-box:fill-box;transform-origin:50% 50%}"
    ".pulse{animation:pulse 3.5s ease-in-out infinite alternate}"
    ".shimmer{animation:shimmer 4s ease-in-out infinite alternate}"
    ".mist{animation:mist 40s ease-in-out infinite alternate}"
    ".cloud{animation:drift linear infinite}"
    ".wing{animation:flap .12s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 50%}"
    ".hover{animation:hover .8s ease-in-out infinite alternate}"
    ".petal{animation:fall linear infinite}"
    ".mote{animation:mote 4s ease-in-out infinite alternate}"
    ".bob{animation:bob 3.2s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 100%}"
    "@keyframes grow{from{transform:scale(0)}to{transform:scale(1)}}"
    "@keyframes sway{from{transform:rotate(-2.5deg)}to{transform:rotate(2.5deg)}}"
    "@keyframes ripple{0%{transform:scale(.7);opacity:0}20%{opacity:.8}100%{transform:scale(1.9);opacity:0}}"
    "@keyframes pulse{from{opacity:.55}to{opacity:1}}"
    "@keyframes shimmer{from{opacity:.05}to{opacity:.55}}"
    "@keyframes mist{from{transform:translateX(-50px)}to{transform:translateX(50px)}}"
    "@keyframes drift{from{transform:translateX(-140px)}to{transform:translateX(1100px)}}"
    "@keyframes flap{from{transform:scaleY(1)}to{transform:scaleY(.6)}}"
    "@keyframes hover{from{transform:translateY(-1.2px)}to{transform:translateY(1.2px)}}"
    "@keyframes fall{0%{transform:translate(0,0) rotate(0);opacity:0}15%,75%{opacity:1}"
    "100%{transform:translate(70px,170px) rotate(540deg);opacity:0}}"
    "@keyframes mote{from{opacity:.1;transform:translate(0,0)}to{opacity:.95;transform:translate(8px,-14px)}}"
    "@keyframes bob{from{transform:translateY(-1px) rotate(-1deg)}to{transform:translateY(1.2px) rotate(1deg)}}"
    "@media (prefers-reduced-motion:reduce){.grow,.sway,.ripple,.pulse,.shimmer,.mist,.cloud,.wing,"
    ".hover,.petal,.mote,.bob{animation:none}}"
)

GRADIENTS = (
    '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#b9d6ec"/><stop offset=".5" stop-color="#f3e4e3"/>'
    '<stop offset=".85" stop-color="#ffd8b8"/><stop offset="1" stop-color="#ffe4c4"/></linearGradient>'
    '<linearGradient id="lake" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#e4f2ee"/><stop offset=".4" stop-color="#aedbd2"/>'
    '<stop offset="1" stop-color="#6fb8b4"/></linearGradient>'
    '<linearGradient id="mist" x1="0" y1="0" x2="0" y2="1">'
    '<stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".7"/>'
    '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    '<linearGradient id="lotusA" x1="0" y1="1" x2="0" y2="0">'
    '<stop offset="0" stop-color="#fff"/><stop offset=".38" stop-color="#fff2f6"/>'
    '<stop offset=".72" stop-color="#ffc4d9"/><stop offset="1" stop-color="#ec5b94"/></linearGradient>'
    '<linearGradient id="lotusB" x1="0" y1="1" x2="0" y2="0">'
    '<stop offset="0" stop-color="#fff"/><stop offset=".6" stop-color="#fff6f9"/>'
    '<stop offset="1" stop-color="#ffb7d0"/></linearGradient>'
    '<linearGradient id="lotusC" x1="0" y1="1" x2="0" y2="0">'
    '<stop offset="0" stop-color="#fffdf4"/><stop offset=".55" stop-color="#fff"/>'
    '<stop offset=".85" stop-color="#ffe0ea"/><stop offset="1" stop-color="#f7a8c4"/></linearGradient>'
    '<radialGradient id="glow"><stop offset="0" stop-color="#fff" stop-opacity=".85"/>'
    '<stop offset=".45" stop-color="#ffc2dc" stop-opacity=".35"/><stop offset="1" stop-color="#ffc2dc" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="mote"><stop offset="0" stop-color="#fffbe0" stop-opacity="1"/>'
    '<stop offset="1" stop-color="#fffbe0" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="lantern"><stop offset="0" stop-color="#ffd27a" stop-opacity=".9"/>'
    '<stop offset="1" stop-color="#ff8a3d" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="sunGlow"><stop offset="0" stop-color="#ffb35c" stop-opacity=".75"/>'
    '<stop offset=".35" stop-color="#ffc58a" stop-opacity=".35"/><stop offset="1" stop-color="#ffd9b0" stop-opacity="0"/></radialGradient>'
    '<radialGradient id="sunDisc" cx=".4" cy=".35" r=".75"><stop offset="0" stop-color="#ffc260"/>'
    '<stop offset=".6" stop-color="#ff8a1f"/><stop offset="1" stop-color="#f26a0c"/></radialGradient>'
)


def render(days, start, today):
    total = sum(days.values())
    active = sum(1 for c in days.values() if c)
    current, longest = streaks(days, today)
    best = max(days.values(), default=0)

    # Levels follow your own activity, so a quiet year still grows blooms.
    ranked = sorted(c for c in days.values() if c)
    cuts = [ranked[int(len(ranked) * q)] for q in (0.35, 0.65, 0.85)] if ranked else [1, 2, 3]

    def level(count):
        return 0 if not count else 1 + sum(count > cut for cut in cuts)

    first_sunday = start - timedelta((start.weekday() + 1) % 7)
    weeks = (today - first_sunday).days // 7 + 1

    # ---- mountains (built first so their gradients can go into the defs)
    mdefs, mtn = [], []
    for i, (base, top_c, bot_c, peaks) in enumerate(LAYERS):
        maxh = max(h for _, h, _ in peaks)
        mdefs.append(
            f'<linearGradient id="mt{i}" gradientUnits="userSpaceOnUse" x1="0" y1="{base - maxh}" x2="0" y2="{base + 6}">'
            f'<stop offset="0" stop-color="{top_c}"/><stop offset="1" stop-color="{bot_c}" stop-opacity=".25"/></linearGradient>'
        )
        shapes, rims, creases = [], [], []
        for x, h, w in peaks:
            s, r, c = peak(x, h, w, base)
            shapes.append(s)
            rims.append(r)
            creases.append(c)
        layer = f'<path d="{"".join(shapes)}" fill="url(#mt{i})"/>'
        if i:
            layer += (
                f'<path d="{"".join(creases)}" fill="none" stroke="#2f5568" '
                f'stroke-opacity="{.10 + .08 * i:.2f}" stroke-width="1.1" stroke-linecap="round"/>'
                f'<path d="{"".join(rims)}" fill="none" stroke="#ffd2a1" stroke-opacity=".38" stroke-width="1"/>'
            )
        mtn.append(layer)
    mtn_all = "".join(mtn)

    lotus_defs = "".join(lotus_def(l, g) for l in (1, 2, 3, 4) for g in "ABC")
    leaf_defs = (leaf_def("leafA", "#a6dba0", "#5eb37a", "#3a8f63")
                 + leaf_def("leafB", "#9fd6b4", "#4aa57a", "#2f8159"))
    clips = (f'<clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath>'
             f'<clipPath id="lakeclip"><rect y="{HORIZON}" width="{W}" height="{H - HORIZON}"/></clipPath>')
    defs = GRADIENTS + lotus_defs + leaf_defs + "".join(mdefs) + clips

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="Lotus pond: {total} contributions in the last year">',
        f"<style>{CSS}</style>",
        f"<defs>{defs}</defs>",
        '<g clip-path="url(#card)">',
        f'<rect width="{W}" height="{HORIZON + 40}" fill="url(#sky)"/>',
    ]

    rng = random.Random(42)

    # ---- orange sun, setting behind the low hill
    SX, SY = 775, 152
    out.append(
        f'<circle class="pulse" cx="{SX}" cy="{SY}" r="150" fill="url(#sunGlow)"/>'
        f'<circle cx="{SX}" cy="{SY}" r="46" fill="none" stroke="#ffb066" stroke-opacity=".35"/>'
        f'<circle cx="{SX}" cy="{SY}" r="32" fill="url(#sunDisc)"/>'
    )

    # a few distant birds
    for bx, by, bs in [(668, 112, 1.0), (694, 98, .8), (648, 128, .7)]:
        out.append(
            f'<path d="M{bx} {by}q{4 * bs:.1f} {-4 * bs:.1f} {8 * bs:.1f} 0q{4 * bs:.1f} {-4 * bs:.1f} {8 * bs:.1f} 0" '
            'fill="none" stroke="#4a6a78" stroke-opacity=".55" stroke-width="1.1" stroke-linecap="round"/>'
        )

    # slow, soft clouds
    for y, scale, secs, delay in [(96, .9, 60, 5), (128, .62, 78, 30), (152, .5, 92, 55)]:
        out.append(
            f'<g class="cloud" style="animation-duration:{secs}s;animation-delay:-{delay}s">'
            f'<g transform="translate(0 {y}) scale({scale})" fill="#fff" opacity=".55">'
            '<circle cx="25" cy="10" r="15"/><circle cx="46" cy="2" r="21"/><circle cx="70" cy="11" r="14"/>'
            '<rect x="12" y="10" width="72" height="15" rx="7.5"/></g></g>'
        )

    # ---- layered ink-wash mountains with mist drifting between them
    for i, (base, _, _, _) in enumerate(LAYERS):
        out.append(mtn[i])
        if i == 1:
            out.append(pagoda(250, 205 - 88 + 2, .8, "#6f93a9"))
        out.append(
            f'<rect class="mist" x="-120" y="{base - 26}" width="{W + 240}" height="44" fill="url(#mist)" '
            f'style="animation-duration:{34 + i * 9}s;animation-delay:-{i * 7}s"/>'
        )

    # ---- the lake, with the mountains softly reflected
    out.append(f'<rect y="{HORIZON}" width="{W}" height="{H - HORIZON}" fill="url(#lake)"/>')
    out.append(
        f'<g clip-path="url(#lakeclip)"><g opacity=".16" '
        f'transform="translate(0 {2 * HORIZON}) scale(1 -1)">{mtn_all}</g></g>'
    )

    # sun reflection: a glittering orange column
    for i in range(9):
        out.append(
            f'<ellipse class="shimmer" cx="{SX}" cy="{HORIZON + 8 + i * 14}" rx="{30 - i * 2.6:.1f}" ry="1.8" '
            f'fill="#ff9d3a" fill-opacity="{.6 - i * .05:.2f}" '
            f'style="animation-duration:{rng.uniform(2.5, 5):.1f}s;animation-delay:-{rng.uniform(0, 5):.1f}s"/>'
        )

    # Monet-style soft brush strokes of reflected sky
    wrng = random.Random(5)
    tints = ["#b9a7e0", "#f7b8c8", "#86b6e6", "#7cc7a0", "#ffd7a0"]
    for _ in range(22):
        out.append(
            f'<ellipse class="shimmer" cx="{wrng.uniform(0, W):.0f}" cy="{wrng.uniform(HORIZON + 10, H - 60):.0f}" '
            f'rx="{wrng.uniform(30, 110):.0f}" ry="{wrng.uniform(1.4, 2.6):.1f}" fill="{wrng.choice(tints)}" '
            f'fill-opacity="{wrng.uniform(.18, .32):.2f}" '
            f'style="animation-duration:{wrng.uniform(4, 8):.1f}s;animation-delay:-{wrng.uniform(0, 8):.1f}s"/>'
        )

    # a few lonely ripples on the open water
    for _ in range(6):
        out.append(
            f'<ellipse class="ripple" cx="{rng.uniform(40, 920):.0f}" cy="{rng.uniform(HORIZON + 20, 430):.0f}" '
            f'rx="15" ry="4" fill="none" stroke="#fff" stroke-opacity=".6" stroke-width=".8" '
            f'style="animation-delay:-{rng.uniform(0, 5):.1f}s"/>'
        )

    out.append(f'<rect y="{HORIZON - 16}" width="{W}" height="34" fill="url(#mist)"/>')

    # ---- two koi swimming underwater (a veil of water goes over them)
    kohaku = ("#fffaf0", "#ee4b2b", "#ffffff")
    gold = ("#ffb02e", "#ff7a1a", "#ffd27a")
    fish = [
        (ellipse_loop(262, 384, 172, 16, rng, .06, 8), 72, 0, 1.35, kohaku),
        (ellipse_loop(640, 384, 195, 20, rng, .06, 8, math.pi / 3), 88, 30, 1.15, gold),
    ]
    for path, dur, offset, scale, (base, patch, fin) in fish:
        out.append(
            f'<g><animateMotion dur="{dur}s" begin="-{offset}s" repeatCount="indefinite" rotate="auto" '
            f'path="{path}"/>{koi(base, patch, fin, scale)}</g>'
        )
    out.append(f'<rect y="{HORIZON}" width="{W}" height="{H - HORIZON}" fill="#58b7c2" fill-opacity=".18"/>')

    # ---- the little boat, turning around at each end of its slow trip
    out.append(
        '<g><animateMotion dur="90s" repeatCount="indefinite" path="M520 252L880 240" calcMode="spline" '
        'keyPoints="0;1;0" keyTimes="0;.5;1" keySplines=".45 0 .55 1;.45 0 .55 1"/>'
        '<g><animateTransform attributeName="transform" type="scale" values="1 1;-1 1;1 1" '
        'keyTimes="0;.5;1" calcMode="discrete" dur="90s" repeatCount="indefinite"/>'
        f'{boat()}</g></g>'
    )

    # ---- leaves and lotuses: only on days with contributions, drawn back to front
    items = []
    for col in range(weeks):
        for row in range(7):
            day = first_sunday + timedelta(col * 7 + row)
            lvl = level(days.get(day, 0))
            if not lvl:
                continue
            sd = random.Random(day.toordinal())
            x, y = point(col + 0.5, row + 0.5)
            items.append((y + sd.uniform(-1.5, 1.5), x + sd.uniform(-3, 3), lvl, day))

    for y, x, lvl, day in sorted(items):
        sd = random.Random(day.toordinal())
        s = min(1.22, max(.8, .8 + .4 * (y - 230) / 175))      # nearer plants are bigger
        rxl = (5.2 + 1.7 * lvl) * s * sd.uniform(.92, 1.08)     # leaf radius
        k = rxl / 10
        leaf = sd.choice("AB")
        parts = []
        if lvl == 4:
            parts.append(
                f'<ellipse class="ripple" rx="{rxl + 3:.1f}" ry="{rxl * .52 + 1.5:.1f}" fill="none" stroke="#fff" '
                f'stroke-opacity=".6" stroke-width=".8" style="animation-delay:-{sd.uniform(0, 5):.1f}s"/>'
            )
        parts.append(f'<use xlink:href="#leaf{leaf}" transform="scale({k:.2f})"/>')
        if sd.random() < .3:  # a dew pearl on the leaf
            parts.append(
                f'<circle cx="{sd.uniform(-3, 3) * k:.1f}" cy="{sd.uniform(-1.5, 1.5) * k:.1f}" '
                f'r="{1.1 * k + .3:.1f}" fill="#fff" fill-opacity=".85"/>'
            )
        variant = sd.choices("ABC", [5, 3, 2])[0]
        flip = sd.choice((-1, 1))
        ox = sd.choice((-1, 1)) * rxl * .4
        ls = s * sd.uniform(.92, 1.06)
        parts.append(
            f'<g class="sway" style="animation-delay:-{sd.uniform(0, 5):.1f}s">'
            f'<use xlink:href="#lotus{lvl}{variant}" transform="translate({ox:.1f} {-rxl * .04:.1f}) '
            f'rotate({sd.uniform(-4, 4):.1f}) scale({flip * ls:.2f} {ls:.2f})"/></g>'
        )
        inner = "".join(parts)
        out.append(
            f'<g transform="translate({x:.1f} {y:.1f})">'
            f'<g class="grow" style="animation-delay:{(day - start).days * .007:.2f}s">{inner}</g></g>'
        )

    # month labels along the front edge of the bed
    last_col = -4
    for col in range(weeks):
        week = [first_sunday + timedelta(col * 7 + r) for r in range(7)]
        firsts = [d for d in week if d.day == 1 and d in days]
        if firsts and col - last_col >= 3:
            x, y = point(col + 0.5, 7)
            out.append(text(f"{x:.0f}", f"{y + 22:.0f}", firsts[0].strftime("%b"), 10,
                            INK, 'text-anchor="middle" fill-opacity=".75"'))
            last_col = col

    # ---- dragonflies: one per day of the current streak (up to 12)
    palette = [("#1aa7a0", "#6fe0e6"), ("#e8590c", "#ffa94d"), ("#4263eb", "#a5b4fc"),
               ("#2f9e44", "#b2f2bb"), ("#e8a317", "#ffe066")]
    for i in range(min(current, 12)):
        drng = random.Random(1000 + i)
        body, eye = drng.choice(palette)
        path = ellipse_loop(drng.uniform(130, 830), drng.uniform(245, 350),
                            drng.uniform(50, 100), drng.uniform(16, 34),
                            drng, .35, 5, drng.uniform(0, 6.28))
        dur = drng.uniform(11, 18)
        out.append(
            f'<g><animateMotion dur="{dur:.1f}s" begin="-{drng.uniform(0, dur):.1f}s" repeatCount="indefinite" '
            f'rotate="auto" path="{path}" calcMode="spline" keyTimes="0;.2;.4;.6;.8;1" '
            f'keyPoints="0;.2;.4;.6;.8;1" keySplines="{SPLINES}"/>'
            f'<g transform="scale({drng.uniform(.95, 1.2):.2f})"><g class="hover">{dragonfly(body, eye)}</g></g></g>'
        )

    # ---- drifting petals and floating lights
    for _ in range(8):
        secs = rng.uniform(10, 17)
        out.append(
            f'<g transform="translate({rng.uniform(0, W - 100):.0f} {rng.uniform(70, 150):.0f})">'
            f'<ellipse class="petal" rx="4" ry="2.4" fill="#ffb7d1" opacity="0" '
            f'style="animation-duration:{secs:.1f}s;animation-delay:-{rng.uniform(0, secs):.1f}s"/></g>'
        )
    for _ in range(14):
        out.append(
            f'<circle class="mote" cx="{rng.uniform(30, 930):.0f}" cy="{rng.uniform(215, 420):.0f}" r="5" '
            f'fill="url(#mote)" style="animation-duration:{rng.uniform(3, 6):.1f}s;'
            f'animation-delay:-{rng.uniform(0, 6):.1f}s"/>'
        )

    # ---- header and stats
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
        out.append(text(x, 43, value, 20, "#d9480f", 'font-weight="700" text-anchor="middle"'))
        out.append(text(x, 60, label, 10, extra='text-anchor="middle"'))

    # ---- legend and footer
    out.append(f'<rect y="{H - 38}" width="{W}" height="38" fill="#fff" fill-opacity=".28"/>')
    for i, label in enumerate(["bud", "half-open", "bloom", "radiant"]):
        x = 58 + i * 84
        out.append(
            f'<g transform="translate({x} 432) scale(.8)"><use xlink:href="#leafA" transform="scale(1.1)"/>'
            f'<use xlink:href="#lotus{i + 1}A"/></g>'
        )
        out.append(text(x, 454, label, 10, extra='text-anchor="middle"'))
    out.append(text(32, 473, "Bigger bloom = busier day   ·   Dragonflies = current streak", 10))
    out.append(text(928, 473, f"Last 365 days · updated {today:%d %b %Y}", 10, extra='text-anchor="end"'))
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
