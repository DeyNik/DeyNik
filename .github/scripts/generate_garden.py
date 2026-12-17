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
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) %
