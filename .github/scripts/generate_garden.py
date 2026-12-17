import json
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
# Isometric grid: one column per week, one row per weekday.
OX, OY = 116, 122          # back-left corner of the garden
CX, CY = 15.2, 3.9         # step for one week
RX, RY = -11.0, 7.0        # step for one weekday
DEPTH = 16                 # thickness of the soil
FONT = "Segoe UI,Verdana,sans-serif"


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


def point(col, row):
    return OX + col * CX + row * RX, OY + col * CY + row * RY


def polygon(points, fill, extra=""):
    path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    return f'<polygon points="{path}" fill="{fill}" {extra}/>'


def text(x, y, content, size=11, fill="#24563a", extra=""):
    return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" {extra}>{content}</text>'


def plant(level, rng):
    """A plant drawn with its base at (0, 0). Level 1 to 4."""
    if level == 1:  # sprout
        return (
            '<path d="M0 0V-6" stroke="#2b8a3e" stroke-width="1.6" fill="none"/>'
            '<ellipse cx="-2.6" cy="-6.5" rx="3" ry="1.6" transform="rotate(28 -2.6 -6.5)" fill="#2f9e44"/>'
            '<ellipse cx="2.6" cy="-7" rx="3" ry="1.6" transform="rotate(-28 2.6 -7)" fill="#40c057"/>'
        )
    if level == 2:  # bush
        return (
            '<circle cx="-3.2" cy="-3.5" r="3.8" fill="#3f9860"/>'
            '<circle cx="3.2" cy="-3.5" r="3.8" fill="#55ae6a"/>'
            '<circle cx="0" cy="-7" r="4.2" fill="#72c777"/>'
        )
    if level == 3:  # flower
        colour = rng.choice(["#ff9ec4", "#ffd166", "#c7a6ff", "#8fd3ff", "#ff9f80"])
        petals = "".join(
            f'<circle cx="{x}" cy="{y}" r="2.8" fill="{colour}"/>'
            for x, y in [(0, -15), (3, -12.6), (1.9, -9), (-1.9, -9), (-3, -12.6)]
        )
        return (
            '<path d="M0 0V-11" stroke="#6fbf6a" stroke-width="1.5" fill="none"/>'
            '<ellipse cx="2.8" cy="-4" rx="3" ry="1.5" transform="rotate(-30 2.8 -4)" fill="#7ccc72"/>'
            + petals
            + '<circle cx="0" cy="-11.8" r="2" fill="#fff1a8"/>'
        )
    # tree
    blossom = "".join(
        f'<circle cx="{rng.uniform(-5, 5):.1f}" cy="{rng.uniform(-22, -13):.1f}" r="1.3" fill="#ffb3d1"/>'
        for _ in range(3)
    )
    return (
        '<path d="M0 0V-11" stroke="#9a6b47" stroke-width="3" fill="none"/>'
        '<circle cx="-4.5" cy="-14" r="6" fill="#2f8556"/>'
        '<circle cx="4.5" cy="-14" r="6" fill="#43a062"/>'
        '<circle cx="0" cy="-19" r="7" fill="#5cbc70"/>' + blossom
    )


def render(days, start, today):
    total = sum(days.values())
    active = sum(1 for c in days.values() if c)
    current, longest = streaks(days, today)
    best = max(days.values(), default=0)

    # Levels follow your own activity, so a quiet year still grows trees.
    ranked = sorted(c for c in days.values() if c)
    cuts = [ranked[int(len(ranked) * q)] for q in (0.35, 0.65, 0.85)] if ranked else [1, 2, 3]

    def level(count):
        return 0 if not count else 1 + sum(count > cut for cut in cuts)

    first_sunday = start - timedelta((start.weekday() + 1) % 7)
    weeks = (today - first_sunday).days // 7 + 1

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Contribution garden: {total} contributions in the last year">',
        "<style>"
        ".sway{animation:sway 4s ease-in-out infinite alternate;transform-box:fill-box;transform-origin:50% 100%}"
        ".grow{animation:grow .8s cubic-bezier(.3,1.6,.5,1) both;transform-box:fill-box;transform-origin:50% 100%}"
        ".rays{animation:spin 20s linear infinite;transform-origin:0 0}"
        ".cloud{animation:drift linear infinite}"
        ".fly{animation:fly 7s ease-in-out infinite alternate}"
        ".wing{animation:flap .28s ease-in-out infinite alternate;transform-box:fill-box}"
        ".petal{animation:fall linear infinite}"
        "@keyframes sway{from{transform:rotate(-9deg)}to{transform:rotate(9deg)}}"
        "@keyframes grow{from{transform:scale(0)}to{transform:scale(1)}}"
        "@keyframes spin{to{transform:rotate(360deg)}}"
        "@keyframes drift{from{transform:translateX(-140px)}to{transform:translateX(1100px)}}"
        "@keyframes fly{0%{transform:translate(-30px,0)}33%{transform:translate(5px,-24px)}"
        "66%{transform:translate(25px,4px)}100%{transform:translate(50px,-16px)}}"
        "@keyframes flap{from{transform:scaleX(1)}to{transform:scaleX(.2)}}"
        "@keyframes fall{0%{transform:translate(0,0) rotate(0);opacity:0}10%,80%{opacity:1}"
        "100%{transform:translate(90px,330px) rotate(540deg);opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.sway,.grow,.rays,.cloud,.fly,.wing,.petal{animation:none}}"
        "</style>",
        '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#6fcdfb"/><stop offset=".6" stop-color="#c6efff"/>'
        '<stop offset="1" stop-color="#fff4c9"/></linearGradient>'
        f'<clipPath id="card"><rect width="{W}" height="{H}" rx="18"/></clipPath></defs>',
        '<g clip-path="url(#card)">',
        f'<rect width="{W}" height="{H}" fill="url(#sky)"/>',
    ]

    rng = random.Random(42)

    # Rainbow
    for i, colour in enumerate(["#ff6b6b", "#ffa94d", "#ffe066", "#69db7c", "#4dabf7", "#b197fc"]):
        out.append(
            f'<circle cx="730" cy="450" r="{340 - i * 9}" fill="none" stroke="{colour}" stroke-width="9" opacity=".45"/>'
        )

    # Sun with turning rays
    rays = "".join(
        f'<path d="M0 -30V-42" stroke="#ffc21a" stroke-width="4" stroke-linecap="round" transform="rotate({a})"/>'
        for a in range(0, 360, 30)
    )
    out.append(
        f'<g transform="translate(900 55)"><g class="rays">{rays}</g>'
        '<circle r="23" fill="#ffd93b"/></g>'
    )

    # Drifting clouds
    for y, scale, secs, delay in [(95, 1.0, 45, 5), (135, .7, 60, 30), (180, .55, 75, 55), (82, .5, 52, 40)]:
        out.append(
            f'<g class="cloud" style="animation-duration:{secs}s;animation-delay:-{delay}s">'
            f'<g transform="translate(0 {y}) scale({scale})" fill="#fff" opacity=".92">'
            '<circle cx="25" cy="10" r="15"/><circle cx="46" cy="2" r="21"/><circle cx="70" cy="11" r="14"/>'
            '<rect x="12" y="10" width="72" height="15" rx="7.5"/></g></g>'
        )

    # Header and stats
    out.append(text(32, 42, "MY CONTRIBUTION GARDEN", 21, "#14532d", 'font-weight="700" letter-spacing="1"'))
    out.append(text(33, 62, "Every day I code, something grows.", 12))
    stats = [
        (f"{total:,}", "contributions"),
        (active, "active days"),
        (current, "day streak"),
        (longest, "longest streak"),
        (best, "best day"),
    ]
    for i, (value, label) in enumerate(stats):
        x = 390 + i * 96
        out.append(text(x, 43, value, 20, "#d6336c", 'font-weight="700" text-anchor="middle"'))
        out.append(text(x, 60, label, 10, extra='text-anchor="middle"'))

    # Soil sides of the island
    a, b, c = point(0, 7), point(weeks, 7), point(weeks, 0)

    def down(p, d=DEPTH):
        return p[0], p[1] + d

    out.append(polygon([a, b, down(b), down(a)], "#b9774a"))
    out.append(polygon([b, c, down(c), down(b)], "#96593a"))
    out.append(polygon([a, b, down(b, 4), down(a, 4)], "#4fae3f"))
    out.append(polygon([b, c, down(c, 4), down(b, 4)], "#3f9636"))

    # Ground tiles, then plants drawn from back to front
    plants = []
    for col in range(weeks):
        for row in range(7):
            day = first_sunday + timedelta(col * 7 + row)
            count = days.get(day, 0)
            lvl = level(count)
            if day not in days:
                fill = "#a9d978"
            elif lvl:
                fill = ["#8fdb55", "#7ed04b", "#6cc443", "#5bb83c"][lvl - 1]
            else:
                fill = "#bde88a" if (col + row) % 2 else "#c8ee98"
            corners = [point(col, row), point(col + 1, row), point(col + 1, row + 1), point(col, row + 1)]
            out.append(polygon(corners, fill, 'stroke="#86bf5c" stroke-width=".7"'))
            if lvl:
                x, y = point(col + 0.5, row + 0.5)
                plants.append((y, x, lvl, day))

    for y, x, lvl, day in sorted(plants):
        seeded = random.Random(day.toordinal())
        out.append(
            f'<g transform="translate({x:.1f} {y:.1f})">'
            f'<g class="grow" style="animation-delay:{(day - start).days * .007:.2f}s">'
            f'<g class="sway" style="animation-delay:-{seeded.uniform(0, 8):.1f}s">'
            f'{plant(lvl, seeded)}</g></g></g>'
        )

    # Month labels along the front edge
    last_col = -4
    for col in range(weeks):
        week = [first_sunday + timedelta(col * 7 + r) for r in range(7)]
        firsts = [d for d in week if d.day == 1 and d in days]
        if firsts and col - last_col >= 3:
            x, y = point(col + 0.5, 7)
            out.append(text(f"{x:.0f}", f"{y + DEPTH + 15:.0f}", firsts[0].strftime("%b"), 10, extra='text-anchor="middle"'))
            last_col = col

    # Butterflies: one for each day of the current streak (up to 20)
    for i in range(min(current, 20)):
        x, y = point(rng.uniform(3, weeks - 4), rng.uniform(0, 7))
        colour = rng.choice(["#ff5d8f", "#ff922b", "#845ef7", "#228be6", "#f03e3e"])
        out.append(
            f'<g transform="translate({x:.0f} {y - rng.uniform(28, 65):.0f})">'
            f'<g class="fly" style="animation-delay:-{rng.uniform(0, 14):.1f}s">'
            f'<g class="wing" fill="{colour}">'
            '<ellipse cx="-3.6" cy="-1.5" rx="3.8" ry="3"/><ellipse cx="3.6" cy="-1.5" rx="3.8" ry="3"/>'
            '<ellipse cx="-2.6" cy="2.4" rx="2.6" ry="2"/><ellipse cx="2.6" cy="2.4" rx="2.6" ry="2"/></g>'
            '<path d="M0 -4V4" stroke="#3b2a20" stroke-width="1.4" stroke-linecap="round"/></g></g>'
        )

    # Falling petals
    for _ in range(18):
        secs = rng.uniform(8, 15)
        out.append(
            f'<g transform="translate({rng.uniform(0, W - 60):.0f} {rng.uniform(70, 130):.0f})">'
            f'<ellipse class="petal" rx="4" ry="2.4" fill="#ff8fb8" opacity="0" '
            f'style="animation-duration:{secs:.1f}s;animation-delay:-{rng.uniform(0, secs):.1f}s"/></g>'
        )

    # Legend
    for i, label in enumerate(["sprout", "bush", "flower", "tree"]):
        x = 48 + i * 68
        out.append(f'<g transform="translate({x} 400)">{plant(i + 1, random.Random(3))}</g>')
        out.append(text(x, 415, label, 10, extra='text-anchor="middle"'))
    out.append(text(32, 436, "Quiet day → busy day   ·   Butterflies = current streak", 10))
    out.append(text(928, 436, f"Last 365 days · updated {today:%d %b %Y}", 10, extra='text-anchor="end"'))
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
