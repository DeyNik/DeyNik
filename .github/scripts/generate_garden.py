import os
import json
import urllib.request
from datetime import date, timedelta

TOKEN = os.environ["GITHUB_TOKEN"]
USERNAME = os.environ["GITHUB_USERNAME"]
OUTPUT = "metrics.garden.svg"

query = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

today = date.today()
start = today - timedelta(days=364)
variables = {
    "login": USERNAME,
    "from": start.isoformat() + "T00:00:00Z",
    "to": (today + timedelta(days=1)).isoformat() + "T00:00:00Z",
}
payload = json.dumps({"query": query, "variables": variables}).encode()

request = urllib.request.Request(
    "https://api.github.com/graphql",
    data=payload,
    headers={
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "User-Agent": "contribution-garden",
    },
)
with urllib.request.urlopen(request) as response:
    result = json.loads(response.read())

if result.get("errors"):
    raise RuntimeError("GitHub GraphQL error: " + json.dumps(result["errors"]))

calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
days = [
    day
    for week in calendar["weeks"]
    for day in week["contributionDays"]
    if start.isoformat() <= day["date"] <= today.isoformat()
]

# Calculate the current consecutive contribution streak.
streak = 0
for item in reversed(days):
    if item["contributionCount"] > 0:
        streak += 1
    elif item["date"] == today.isoformat():
        continue
    else:
        break

total = sum(item["contributionCount"] for item in days)
active_days = sum(1 for item in days if item["contributionCount"] > 0)

# Each contribution day becomes a small garden tile. More activity means
# richer vegetation; streaks and milestones add trees and flowers.
W, H = 960, 300
parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
    '<defs><linearGradient id="bg" x2="0" y2="1"><stop stop-color="#101b2d"/><stop offset="1" stop-color="#17283a"/></linearGradient>',
    '<linearGradient id="ground" x2="0" y2="1"><stop stop-color="#294d42"/><stop offset="1" stop-color="#1b352f"/></linearGradient></defs>',
    '<rect width="960" height="300" rx="18" fill="url(#bg)"/>',
    '<text x="34" y="39" fill="#e5f3e9" font-family="Verdana,sans-serif" font-size="20" font-weight="bold">MY CONTRIBUTION GARDEN</text>',
    f'<text x="35" y="62" fill="#9bb7ad" font-family="Verdana,sans-serif" font-size="11">{total:,} contributions  ·  {active_days} active days  ·  {streak}-day current streak</text>',
    '<path d="M45 222 L480 100 L915 222 L480 286 Z" fill="url(#ground)" stroke="#426b57" stroke-width="1.5"/>',
]

# Place the 365 days on a 53-column isometric grid.
for index, item in enumerate(days):
    col = index % 53
    row = index // 53
    x = 55 + col * 16.0 - row * 7.3
    y = 112 + col * 3.1 + row * 7.0
    count = item["contributionCount"]
    tile = ["#29483f", "#3c7655", "#58a66a", "#8acb78"][min(count, 3)]
    parts.append(
        f'<path d="M{x:.1f} {y:.1f} l7.2 -3.6 l7.2 3.6 l-7.2 3.6 Z" fill="{tile}" stroke="#355c49" stroke-width=".45"/>'
    )
    if count > 0:
        # A tiny sprout grows from every active contribution tile.
        parts.append(
            f'<path d="M{x+7.2:.1f} {y-3.5:.1f} v-5 m0 2 q-5 -5 -6 -1 q3 4 6 2 m0 -1 q5 -5 6 -1 q-3 4 -6 2" fill="none" stroke="#a6df8a" stroke-width="1.5" stroke-linecap="round"/>'
        )

# Trees mark longer current streaks; flower markers celebrate milestones.
tree_count = min(streak // 7, 5)
for i in range(tree_count):
    x = 760 + (i % 3) * 42
    y = 145 + (i // 3) * 30
    parts.append(f'<path d="M{x} {y} v-20" stroke="#9b7048" stroke-width="4"/>')
    parts.append(f'<circle cx="{x}" cy="{y-27}" r="12" fill="#4d9b62"/>')
    parts.append(f'<circle cx="{x-7}" cy="{y-22}" r="8" fill="#65b873"/>')

milestones = [50, 100, 250, 500, 1000]
flowers = sum(1 for milestone in milestones if total >= milestone)
for i in range(flowers):
    x = 130 + i * 32
    y = 248 - (i % 2) * 8
    parts.append(f'<circle cx="{x}" cy="{y}" r="3.2" fill="#f4a7c5"/>')
    parts.append(f'<circle cx="{x+4}" cy="{y-3}" r="3.2" fill="#f4a7c5"/>')
    parts.append(f'<circle cx="{x+7}" cy="{y}" r="3.2" fill="#f4a7c5"/>')
    parts.append(f'<circle cx="{x+4}" cy="{y+3}" r="3.2" fill="#f4a7c5"/>')
    parts.append(f'<circle cx="{x+4}" cy="{y}" r="2" fill="#f8df8b"/>')

parts.extend([
    '<text x="35" y="278" fill="#91afa2" font-family="Verdana,sans-serif" font-size="10">Last 365 days</text>',
    '<text x="925" y="278" text-anchor="end" fill="#91afa2" font-family="Verdana,sans-serif" font-size="10">Keep growing 🌱</text>',
    '</svg>',
])

with open(OUTPUT, "w", encoding="utf-8") as file:
    file.write("\n".join(parts))

print(f"Generated {OUTPUT}: {total} contributions across {active_days} active days.")
